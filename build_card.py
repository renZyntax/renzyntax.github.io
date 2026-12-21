"""Arma la tarjeta de los enlaces: la imagen que sale en LinkedIn y WhatsApp.

Arma templates/card.html con los datos de content/profile.toml, la sirve por HTTP en
127.0.0.1, la abre en Edge o Chrome sin ventana y guarda la captura de 1200 × 630 en
static/tarjeta.png. Al PNG le suma un bloque iTXt con el texto de la tarjeta, para que
una prueba note si el perfil cambió y nadie la rearmó.

Uso: .venv/bin/python build_card.py [--out ARCHIVO]
"""

import argparse
import functools
import http.server
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import zlib
from collections.abc import Callable
from pathlib import Path
from typing import Any

from build_site import (
    CONTENT_DIR,
    ROOT_DIR,
    STATIC_DIR,
    STATIC_IGNORED,
    TEMPLATES_DIR,
    describe_card,
    load_profile,
    make_environment,
)

CARD_SIZE = (1200, 630)
CARD_FILE = STATIC_DIR / "tarjeta.png"
# Los mismos navegadores y en el mismo orden que tools/check-page.mjs.
BROWSER_CANDIDATES: tuple[Path, ...] = (
    Path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),
    Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
    Path("/usr/bin/google-chrome"),
    Path("/usr/bin/chromium"),
)
BROWSER_TIMEOUT_SECONDS = 60

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
# Firma (8) + largo (4) + tipo (4) + datos del IHDR (13) + CRC (4).
PNG_HEADER_END = len(PNG_SIGNATURE) + 4 + 4 + 13 + 4
TEXT_KEYWORD = b"Description"


class CardError(Exception):
    """La tarjeta no se pudo armar."""


def read_png_size(png: bytes) -> tuple[int, int]:
    """Devuelve el ancho y el alto que dice el bloque IHDR de un PNG."""
    signature_end = len(PNG_SIGNATURE)
    if (
        len(png) < PNG_HEADER_END
        or not png.startswith(PNG_SIGNATURE)
        or png[signature_end : signature_end + 4] != struct.pack(">I", 13)
        or png[signature_end + 4 : signature_end + 8] != b"IHDR"
    ):
        raise CardError("la captura no es un PNG")
    width, height = struct.unpack_from(">II", png, signature_end + 8)
    return width, height


def _make_chunk(kind: bytes, data: bytes) -> bytes:
    """Arma un bloque de PNG: largo, tipo, datos y CRC."""
    checksum = zlib.crc32(kind + data)
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", checksum)


def add_png_text(png: bytes, text: str) -> bytes:
    """Suma, justo después del IHDR, un bloque iTXt sin comprimir con el texto."""
    read_png_size(png)
    # Clave, sin compresión (0, 0), idioma vacío, clave traducida vacía y el texto.
    data = TEXT_KEYWORD + b"\x00\x00\x00\x00\x00" + text.encode("utf-8")
    return png[:PNG_HEADER_END] + _make_chunk(b"iTXt", data) + png[PNG_HEADER_END:]


def read_png_text(png: bytes) -> str | None:
    """Devuelve el texto del bloque iTXt de add_png_text, o None si no está."""
    if not png.startswith(PNG_SIGNATURE):
        return None
    offset = len(PNG_SIGNATURE)
    while offset + 12 <= len(png):
        [length] = struct.unpack_from(">I", png, offset)
        kind = png[offset + 4 : offset + 8]
        data = png[offset + 8 : offset + 8 + length]
        if kind == b"iTXt" and data.startswith(TEXT_KEYWORD + b"\x00\x00\x00"):
            # Después de la clave y de los dos indicadores de compresión vienen el
            # idioma y la clave traducida, vacíos, cada uno con su cierre.
            start = len(TEXT_KEYWORD) + 5
            return data[start:].decode("utf-8")
        offset += 12 + length
    return None


def find_browser() -> Path:
    """Devuelve el navegador: BROWSER_PATH si está definida; si no, el primero."""
    chosen = os.environ.get("BROWSER_PATH")
    candidates = (Path(chosen),) if chosen else BROWSER_CANDIDATES
    for candidate in candidates:
        if candidate.exists():
            return candidate
    raise CardError("No encontré Edge ni Chrome. Indica uno con BROWSER_PATH.")


def capture_page(browser: Path, url: str, output_path: Path) -> None:
    """Abre url en el navegador sin ventana y guarda la captura en output_path."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile_dir:
        command = [
            str(browser),
            "--headless=new",
            f"--user-data-dir={profile_dir}",
            "--no-first-run",
            "--hide-scrollbars",
            f"--window-size={CARD_SIZE[0]},{CARD_SIZE[1]}",
            "--virtual-time-budget=10000",
            f"--screenshot={output_path}",
            url,
        ]
        try:
            subprocess.run(
                command,
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=BROWSER_TIMEOUT_SECONDS,
            )
        except subprocess.CalledProcessError as error:
            raise CardError(
                f"el navegador falló: terminó con el código {error.returncode}"
            ) from error
        except subprocess.TimeoutExpired as error:
            raise CardError(
                f"el navegador falló: pasó de {BROWSER_TIMEOUT_SECONDS} segundos"
            ) from error
        except OSError as error:
            raise CardError(
                f"el navegador falló: no se pudo ejecutar: {error}"
            ) from error


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    """Sirve archivos sin escribir cada pedido en la terminal."""

    def log_message(self, format: str, *args: Any) -> None:
        """No escribe nada."""


def build_card(
    content_dir: Path,
    templates_dir: Path,
    static_dir: Path,
    output_path: Path,
    capture: Callable[[str, Path], None],
) -> None:
    """Arma la tarjeta, la captura con capture y la escribe en output_path."""
    profile = load_profile(content_dir)
    html = (
        make_environment(templates_dir)
        .get_template("card.html")
        .render(profile=profile)
    )

    with tempfile.TemporaryDirectory() as work_dir:
        site_dir = Path(work_dir) / "site"
        shutil.copytree(static_dir, site_dir, ignore=STATIC_IGNORED)
        (site_dir / "index.html").write_text(html, encoding="utf-8")
        capture_path = Path(work_dir) / "captura.png"

        handler = functools.partial(_QuietHandler, directory=str(site_dir))
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            capture(f"http://127.0.0.1:{server.server_port}/", capture_path)
        finally:
            server.shutdown()
            server.server_close()
            thread.join()

        if not capture_path.is_file():
            raise CardError("el navegador no dejó la captura")
        png = capture_path.read_bytes()

    width, height = read_png_size(png)
    if (width, height) != CARD_SIZE:
        raise CardError(
            f"la captura mide {width} × {height} y debe medir "
            f"{CARD_SIZE[0]} × {CARD_SIZE[1]}"
        )
    marked = add_png_text(png, describe_card(profile))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(marked)


def _show_path(path: Path) -> Path:
    """Devuelve path relativo a la raíz del repo si está dentro de ella."""
    try:
        return path.resolve().relative_to(ROOT_DIR)
    except ValueError:
        return path


def main(argv: list[str] | None = None) -> int:
    """Arma la tarjeta y escribe una línea con sus medidas; 1 si no se pudo."""
    parser = argparse.ArgumentParser(
        description="Arma la tarjeta de los enlaces con un navegador sin ventana."
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=CARD_FILE,
        help="archivo PNG donde se escribe la tarjeta (por defecto: %(default)s)",
    )
    args = parser.parse_args(argv)
    output_path: Path = args.out
    try:
        browser = find_browser()
        build_card(
            CONTENT_DIR,
            TEMPLATES_DIR,
            STATIC_DIR,
            output_path,
            functools.partial(capture_page, browser),
        )
    except CardError as error:
        print(error, file=sys.stderr)
        return 1
    png = output_path.read_bytes()
    width, height = read_png_size(png)
    print(f"{_show_path(output_path)}: {width} × {height} · {len(png) / 1024:.0f} KB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
