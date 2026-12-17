"""Genera el sitio estático en dist/ a partir de content/, templates/ y static/.

Antes de escribir nada, revisa que no quede ningún dato por completar: si encuentra
un marcador [DATO: …], se detiene y dice en qué archivo y en qué línea está.
Lo de static/ (letras, estilos y, más adelante, el modelo y el CV) se copia tal cual
a la raíz del sitio: static/fonts/ queda en /fonts/.
"""

import shutil
import sys
import tomllib
from pathlib import Path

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

    # Se borra lo generado antes para que no se publique una página que ya no existe.
    if output_dir.exists():
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True)
    # Primero static/ y después las páginas: si un archivo de static/ se llamara igual
    # que una página, queda la página.
    shutil.copytree(static_dir, output_dir, ignore=STATIC_IGNORED, dirs_exist_ok=True)
    (output_dir / "index.html").write_text(home_page, encoding="utf-8")


def main() -> int:
    """Genera el sitio; devuelve 1 si falta algún dato."""
    try:
        build_site(CONTENT_DIR, TEMPLATES_DIR, STATIC_DIR, OUTPUT_DIR)
    except MissingDataError as error:
        print(error, file=sys.stderr)
        return 1
    print(f"Sitio generado en {OUTPUT_DIR.relative_to(ROOT_DIR)}/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
