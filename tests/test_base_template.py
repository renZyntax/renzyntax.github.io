"""Pruebas de la plantilla base de templates/.

Las páginas heredan de templates/base.html con {% extends %}: el esqueleto del HTML y
lo que se repite en el <head> (la codificación, el viewport, el ícono de pestaña, las
dos letras que se piden primero y la hoja de estilos del sitio) se escriben una sola
vez, ahí. Que las páginas generadas digan lo mismo lo comprueban las demás pruebas.
"""

import pytest

from build_site import TEMPLATES_DIR

PAGES = ["index.html", "404.html", "workspace.html", "redirect.html", "page.html"]
# Hereda de page.html, que ya hereda de base.html: solo cambia el encabezado.
ABOUT_PAGE = "sobre-mi.html"

# Lo que solo puede estar en base.html, una vez.
SHARED_PARTS = [
    "<!DOCTYPE html>",
    '<html lang="es">',
    "<head>",
    "</head>",
    "<body",
    "</body>",
    "</html>",
    '<meta charset="utf-8">',
    '<meta name="viewport" content="width=device-width, initial-scale=1">',
    '<link rel="icon" href="/favicon.svg" type="image/svg+xml">',
    '<link rel="preload" href="/fonts/gabarito-latin.woff2"',
    '<link rel="preload" href="/fonts/figtree-latin.woff2"',
    '<link rel="stylesheet" href="/css/site.css">',
]


def read_template(name):
    """Devuelve el texto de una plantilla de templates/."""
    return (TEMPLATES_DIR / name).read_text(encoding="utf-8")


@pytest.mark.parametrize("page", PAGES)
def test_page_extends_base(page):
    """Cada página empieza heredando de base.html."""
    first_line = read_template(page).splitlines()[0]

    assert first_line == '{% extends "base.html" %}'


def test_about_page_extends_page():
    """Sobre mí hereda de page.html, la plantilla de las cinco páginas."""
    first_line = read_template(ABOUT_PAGE).splitlines()[0]

    assert first_line == '{% extends "page.html" %}'


@pytest.mark.parametrize("part", SHARED_PARTS)
def test_shared_part_is_only_in_base(part):
    """Lo común va una sola vez, en base.html, y en ninguna página."""
    assert read_template("base.html").count(part) == 1
    for page in [*PAGES, ABOUT_PAGE]:
        assert part not in read_template(page), f"{page} repite {part}"
