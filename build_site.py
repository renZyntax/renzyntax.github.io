"""Genera el sitio estático en dist/ a partir de content/, templates/ y static/.

Antes de escribir nada, revisa que no quede ningún dato por completar: si encuentra
un marcador [DATO: …], se detiene y dice en qué archivo y en qué línea está.
También revisa que cada certificado de content/certificates/ tenga su nombre, quién
lo emite, la fecha y el enlace https, y se salta los archivos que empiezan con «_»,
como la plantilla.
Lo de static/ (letras, estilos y, más adelante, el modelo y el CV) se copia tal cual
a la raíz del sitio: static/fonts/ queda en /fonts/.
Además de la portada (index.html), escribe 404.html, que GitHub Pages muestra en
cualquier dirección del sitio que no existe, y cuarto/index.html, la página del cuarto
en 3D, que todavía no enlaza ninguna otra.
"""

import shutil
import sys
import tomllib
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlsplit

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

ROOT_DIR = Path(__file__).resolve().parent
CONTENT_DIR = ROOT_DIR / "content"
TEMPLATES_DIR = ROOT_DIR / "templates"
STATIC_DIR = ROOT_DIR / "static"
OUTPUT_DIR = ROOT_DIR / "dist"

PLACEHOLDER_MARK = "[DATO:"
TEXT_SUFFIXES = {".html", ".md", ".toml"}
# Lo que macOS deja en las carpetas y no debe publicarse.
STATIC_IGNORED = shutil.ignore_patterns(".DS_Store")


class MissingDataError(Exception):
    """Queda un dato marcado con [DATO: …] en el contenido o en las plantillas."""


class InvalidCertificateError(Exception):
    """Un certificado de content/certificates/ está incompleto o mal escrito."""


def find_placeholders(directories: list[Path]) -> list[str]:
    """Devuelve «archivo:línea: texto» por cada marcador [DATO: …] encontrado."""
    findings = []
    for directory in directories:
        for path in sorted(directory.rglob("*")):
            if not path.is_file() or path.suffix not in TEXT_SUFFIXES:
                continue
            lines = path.read_text(encoding="utf-8").splitlines()
            for line_number, line in enumerate(lines, start=1):
                if PLACEHOLDER_MARK in line:
                    relative_path = path.relative_to(directory.parent)
                    findings.append(f"{relative_path}:{line_number}: {line.strip()}")
    return findings


def find_certificate_problems(content_dir: Path) -> list[str]:
    """Devuelve «archivo: problema» por cada certificado incompleto o mal escrito."""
    certificates_dir = content_dir / "certificates"
    if not certificates_dir.is_dir():
        return []

    missing_text_fields = (
        ("name", "falta name (el nombre del certificado)"),
        ("issuer", "falta issuer (quién lo emite)"),
    )
    missing_date = "falta date (la fecha, sin comillas: AAAA-MM-DD)"
    missing_url = "falta url (el enlace para comprobarlo, con https://)"
    wrong_date = "date debe ser una fecha sin comillas: AAAA-MM-DD"
    wrong_url = "url debe ser un enlace completo que empiece con https://"

    problems = []
    for path in sorted(certificates_dir.glob("*.toml")):
        if not path.is_file() or path.name.startswith("_"):
            continue
        relative_path = path.relative_to(content_dir.parent)
        try:
            with path.open("rb") as certificate_file:
                data = tomllib.load(certificate_file)
        except tomllib.TOMLDecodeError as error:
            problems.append(f"{relative_path}: no se pudo leer: {error}")
            continue

        for field, missing_message in missing_text_fields:
            value = data.get(field)
            if field not in data or (isinstance(value, str) and not value.strip()):
                problems.append(f"{relative_path}: {missing_message}")
            elif not isinstance(value, str):
                message = f"{field} debe ser texto entre comillas"
                problems.append(f"{relative_path}: {message}")

        value = data.get("date")
        if "date" not in data or (isinstance(value, str) and not value.strip()):
            problems.append(f"{relative_path}: {missing_date}")
        elif not isinstance(value, date) or isinstance(value, datetime):
            # En Python, datetime hereda de date; aquí solo vale una fecha sin hora.
            problems.append(f"{relative_path}: {wrong_date}")

        value = data.get("url")
        if "url" not in data or (isinstance(value, str) and not value.strip()):
            problems.append(f"{relative_path}: {missing_url}")
        else:
            try:
                parts = urlsplit(value) if isinstance(value, str) else None
            except ValueError:
                parts = None
            if parts is None or parts.scheme != "https" or not parts.netloc:
                problems.append(f"{relative_path}: {wrong_url}")

    return problems


def load_profile(content_dir: Path) -> dict:
    """Lee los datos de la portada desde content/profile.toml."""
    with (content_dir / "profile.toml").open("rb") as profile_file:
        return tomllib.load(profile_file)


def build_site(
    content_dir: Path, templates_dir: Path, static_dir: Path, output_dir: Path
) -> None:
    """Revisa el contenido, arma las páginas y las escribe en output_dir con static/."""
    placeholders = find_placeholders([content_dir, templates_dir])
    if placeholders:
        raise MissingDataError(
            "El sitio no se generó: quedan datos por completar.\n"
            + "\n".join(placeholders)
        )

    certificate_problems = find_certificate_problems(content_dir)
    if certificate_problems:
        raise InvalidCertificateError(
            "El sitio no se generó: hay certificados incompletos o mal escritos.\n"
            + "\n".join(certificate_problems)
        )

    # autoescape: un «<» o un «&» en los datos se muestra como texto, no como HTML.
    # StrictUndefined: si la plantilla pide un dato que no existe, falla en vez de
    # dejar el espacio en blanco.
    environment = Environment(
        loader=FileSystemLoader(templates_dir),
        autoescape=select_autoescape(),
        undefined=StrictUndefined,
    )
    profile = load_profile(content_dir)
    home_page = environment.get_template("index.html").render(profile=profile)
    not_found_page = environment.get_template("404.html").render(profile=profile)
    room_page = environment.get_template("cuarto.html").render(profile=profile)

    # Se borra lo generado antes para que no se publique una página que ya no existe.
    if output_dir.exists():
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True)
    # Primero static/ y después las páginas: si un archivo de static/ se llamara igual
    # que una página, queda la página.
    shutil.copytree(static_dir, output_dir, ignore=STATIC_IGNORED, dirs_exist_ok=True)
    (output_dir / "index.html").write_text(home_page, encoding="utf-8")
    (output_dir / "404.html").write_text(not_found_page, encoding="utf-8")
    room_dir = output_dir / "cuarto"
    room_dir.mkdir(parents=True, exist_ok=True)
    (room_dir / "index.html").write_text(room_page, encoding="utf-8")


def main() -> int:
    """Genera el sitio; devuelve 1 si falta un dato o hay un certificado mal escrito."""
    try:
        build_site(CONTENT_DIR, TEMPLATES_DIR, STATIC_DIR, OUTPUT_DIR)
    except (MissingDataError, InvalidCertificateError) as error:
        print(error, file=sys.stderr)
        return 1
    print(f"Sitio generado en {OUTPUT_DIR.relative_to(ROOT_DIR)}/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
