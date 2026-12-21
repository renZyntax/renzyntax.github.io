"""Pruebas de build_card.py, que arma la tarjeta de los enlaces.

La tarjeta es la imagen que LinkedIn y WhatsApp muestran al pegar un enlace del sitio.
build_card.py arma templates/card.html con los datos de content/profile.toml, la abre en
un navegador sin ventana y guarda la captura en static/tarjeta.png, que va en git porque
GitHub Actions no la arma. Por eso el PNG lleva adentro el texto con que se hizo: si el
perfil cambia y nadie rearma la tarjeta, la última prueba de este archivo falla.

Ninguna prueba abre un navegador. Lo reemplaza una función que pide la página y sus
archivos por http, como haría él, y escribe un PNG de prueba.

Las medidas, leídas el 2026-12-21: LinkedIn pide 1200 × 627 como mínimo, y WhatsApp,
menos de 600 KB.
https://www.linkedin.com/help/linkedin/answer/a521928
https://developers.facebook.com/documentation/business-messaging/whatsapp/link-previews/
"""

import struct
import zlib
from urllib.request import urlopen

import pytest

from build_card import (
    CARD_FILE,
    CardError,
    add_png_text,
    build_card,
    capture_page,
    find_browser,
    main,
    read_png_size,
    read_png_text,
)
from build_site import (
    CONTENT_DIR,
    STATIC_DIR,
    TEMPLATES_DIR,
    describe_card,
    load_profile,
)

TEST_PROFILE = """\
name = "Nombre <b>de prueba</b>"
role = "Rol de prueba"
location = "Ciudad de prueba"
links = []
"""
TEST_CARD_TEXT = "Nombre <b>de prueba</b> · Rol de prueba · Ciudad de prueba"

SIGNATURE = b"\x89PNG\r\n\x1a\n"


def make_chunk(kind, data):
    """Devuelve un bloque de PNG: largo, tipo, datos y suma de comprobación."""
    checksum = zlib.crc32(kind + data)
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", checksum)


def make_png(width, height):
    """Devuelve un PNG gris y liso de esas medidas."""
    header = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)
    pixels = zlib.compress((b"\x00" + b"\x80" * width) * height)
    return (
        SIGNATURE
        + make_chunk(b"IHDR", header)
        + make_chunk(b"IDAT", pixels)
        + make_chunk(b"IEND", b"")
    )


def read_chunks(png):
    """Devuelve el tipo y los datos de cada bloque, y revisa que no esté dañado."""
    assert png.startswith(SIGNATURE)
    chunks = []
    offset = len(SIGNATURE)
    while offset < len(png):
        [length] = struct.unpack_from(">I", png, offset)
        kind = png[offset + 4 : offset + 8]
        data = png[offset + 8 : offset + 8 + length]
        [checksum] = struct.unpack_from(">I", png, offset + 8 + length)
        assert checksum == zlib.crc32(kind + data), f"{kind} está dañado"
        chunks.append((kind, data))
        offset += 12 + length
    return chunks


@pytest.fixture
def content_dir(tmp_path):
    """Crea un content/ de prueba que solo tiene el perfil."""
    path = tmp_path / "content"
    path.mkdir()
    (path / "profile.toml").write_text(TEST_PROFILE, encoding="utf-8")
    return path


# El texto que lleva la tarjeta.


def test_card_text_joins_the_profile():
    """Junta nombre, rol y ciudad: es también el texto alternativo de la imagen."""
    profile = {"name": "Ana", "role": "Backend · Python", "location": "Lima, Perú"}

    assert describe_card(profile) == "Ana · Backend · Python · Lima, Perú"


def test_png_carries_its_text():
    """El texto va en un bloque iTXt después del primero; lo demás no cambia."""
    png = make_png(4, 2)

    marked = add_png_text(png, "Perú · «Python» 🐍")

    assert read_png_text(png) is None
    assert read_png_text(marked) == "Perú · «Python» 🐍"
    chunks = read_chunks(marked)
    assert [kind for kind, _ in chunks] == [b"IHDR", b"iTXt", b"IDAT", b"IEND"]
    assert [chunk for chunk in chunks if chunk[0] != b"iTXt"] == read_chunks(png)
    assert read_png_size(marked) == read_png_size(png) == (4, 2)


@pytest.mark.parametrize("data", [b"", b"no es un PNG", SIGNATURE])
def test_other_files_are_rejected(data):
    """Lo que no es un PNG completo se rechaza con un mensaje claro."""
    with pytest.raises(CardError, match="la captura no es un PNG"):
        read_png_size(data)


# Armar la tarjeta.


def test_card_is_opened_like_the_site(tmp_path, content_dir):
    """El navegador recibe los datos del perfil, los estilos y las letras."""
    responses = {}

    def capture(url, output_path):
        for path in ("", "css/site.css", "fonts/gabarito-latin.woff2"):
            with urlopen(f"{url}{path}", timeout=5) as response:
                responses[path] = response.read()
        output_path.write_bytes(make_png(1200, 630))

    output_path = tmp_path / "salida" / "tarjeta.png"
    build_card(content_dir, TEMPLATES_DIR, STATIC_DIR, output_path, capture)

    html = responses[""].decode("utf-8")
    for text in ("Nombre &lt;b&gt;", "Rol de prueba", "Ciudad de prueba"):
        assert text in html
    assert "<b>" not in html
    for path in ("css/site.css", "fonts/gabarito-latin.woff2"):
        assert responses[path] == (STATIC_DIR / path).read_bytes()
    png = output_path.read_bytes()
    assert read_png_size(png) == (1200, 630)
    assert read_png_text(png) == TEST_CARD_TEXT


def test_wrong_size_keeps_the_previous_card(tmp_path, content_dir):
    """Una captura con otras medidas se rechaza y la tarjeta anterior sigue."""
    output_path = tmp_path / "tarjeta.png"
    output_path.write_bytes(b"la de antes")

    def capture(_url, capture_path):
        capture_path.write_bytes(make_png(800, 600))

    message = "la captura mide 800 × 600 y debe medir 1200 × 630"
    with pytest.raises(CardError, match=message):
        build_card(content_dir, TEMPLATES_DIR, STATIC_DIR, output_path, capture)

    assert output_path.read_bytes() == b"la de antes"


def test_missing_capture_is_reported(tmp_path, content_dir):
    """Si el navegador no deja la captura, se dice y no se escribe nada."""
    output_path = tmp_path / "tarjeta.png"

    with pytest.raises(CardError, match="el navegador no dejó la captura"):
        build_card(
            content_dir,
            TEMPLATES_DIR,
            STATIC_DIR,
            output_path,
            lambda _url, _path: None,
        )

    assert not output_path.exists()


# El navegador.


def test_first_installed_browser_is_used(tmp_path, monkeypatch):
    """Sin BROWSER_PATH se usa el primero de la lista que está instalado."""
    browser = tmp_path / "navegador"
    browser.touch()
    monkeypatch.delenv("BROWSER_PATH", raising=False)
    monkeypatch.setattr("build_card.BROWSER_CANDIDATES", (tmp_path / "no-hay", browser))

    assert find_browser() == browser


def test_browser_path_is_not_replaced(tmp_path, monkeypatch):
    """BROWSER_PATH manda; si apunta a algo que no existe, no se usa otro."""
    installed = tmp_path / "instalado"
    chosen = tmp_path / "elegido"
    installed.touch()
    chosen.touch()
    monkeypatch.setattr("build_card.BROWSER_CANDIDATES", (installed,))

    monkeypatch.setenv("BROWSER_PATH", str(chosen))
    assert find_browser() == chosen

    monkeypatch.setenv("BROWSER_PATH", str(tmp_path / "no-hay"))
    with pytest.raises(CardError, match="BROWSER_PATH"):
        find_browser()


def test_failed_browser_is_reported(tmp_path):
    """Si el navegador termina con error, se avisa sin mostrar un traceback."""
    browser = tmp_path / "navegador"
    browser.write_text("#!/bin/sh\nexit 3\n", encoding="utf-8")
    browser.chmod(0o755)

    with pytest.raises(CardError, match="el navegador falló"):
        capture_page(browser, "http://127.0.0.1:9/", tmp_path / "captura.png")


def test_main_reports_a_missing_browser(tmp_path, monkeypatch, capsys):
    """main() devuelve 1, escribe el problema y no deja ningún archivo."""
    monkeypatch.setenv("BROWSER_PATH", str(tmp_path / "no-hay"))
    output_path = tmp_path / "tarjeta.png"

    assert main(["--out", str(output_path)]) == 1

    assert "BROWSER_PATH" in capsys.readouterr().err
    assert not output_path.exists()


# La tarjeta que se publica.


def test_real_card_matches_the_profile():
    """static/tarjeta.png mide y pesa lo que piden, y dice lo mismo que el perfil."""
    png = CARD_FILE.read_bytes()

    assert read_png_size(png) == (1200, 630)
    assert len(png) < 600_000
    assert read_png_text(png) == describe_card(load_profile(CONTENT_DIR)), (
        "la tarjeta quedó vieja: rearma con .venv/bin/python build_card.py"
    )
