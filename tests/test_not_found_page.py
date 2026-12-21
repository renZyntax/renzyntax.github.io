"""Pruebas de la página 404.

GitHub Pages muestra dist/404.html en cualquier dirección del sitio que no existe,
como /proyectos/algo-que-no-hay. Por eso lo propio que pide la página va con una
ruta que empieza en «/»: una ruta relativa se buscaría dentro de esa carpeta y no
cargaría.
"""

import re

from build_site import (
    CONTENT_DIR,
    STATIC_DIR,
    TEMPLATES_DIR,
    build_site,
    load_profile,
)

# Cada href o src de la página, propio o de otro sitio.
HTML_URL = re.compile(r'(?:href|src)="([^"]*)"')

TEST_PROFILE = """\
name = "Nombre <b>de prueba</b>"
role = "Rol de prueba"
location = "Ciudad de prueba"

[[links]]
label = "GitHub"
url = "https://github.com/ejemplo"
"""

NOT_FOUND_TEXT = (
    "Puede que el enlace tenga un error o que la página haya cambiado de dirección."
)


def build_real_site(tmp_path):
    """Genera el sitio con el contenido real y devuelve el HTML de la 404."""
    output_dir = tmp_path / "dist"
    build_site(CONTENT_DIR, TEMPLATES_DIR, STATIC_DIR, output_dir)
    return (output_dir / "404.html").read_text(encoding="utf-8")


def test_build_writes_not_found_page(tmp_path):
    """El build deja 404.html en la raíz del sitio, junto a la portada."""
    output_dir = tmp_path / "dist"

    build_site(CONTENT_DIR, TEMPLATES_DIR, STATIC_DIR, output_dir)

    assert (output_dir / "404.html").is_file()
    assert (output_dir / "index.html").is_file()


def test_not_found_page_says_what_happened(tmp_path):
    """La página dice, en español, que no existe, con la barra «cat · 404»."""
    html = build_real_site(tmp_path)
    name = load_profile(CONTENT_DIR)["name"]

    assert '<html lang="es">' in html
    assert f"<title>Página no encontrada · {name}</title>" in html
    assert "<span>cat · 404</span>" in html
    assert re.search(r"<h1[^>]*>Esta página no existe</h1>", html)
    assert NOT_FOUND_TEXT in html


def test_not_found_page_offers_ways_out(tmp_path):
    """La tecla azul lleva a la portada; después van los enlaces de la portada."""
    html = build_real_site(tmp_path)
    links = load_profile(CONTENT_DIR)["links"]

    home_key = '<a class="key main" href="/">Ir a la portada</a>'
    assert home_key in html
    assert html.count('class="key main"') == 1
    for link in links:
        key = f'<a class="key" href="{link["url"]}">{link["label"]}</a>'
        assert key in html, f"falta la tecla de {link['label']}"
        assert html.index(home_key) < html.index(key)


def test_not_found_page_asks_own_files_from_root(tmp_path):
    """Lo propio que pide la página empieza en «/» y carga desde cualquier carpeta."""
    html = build_real_site(tmp_path)

    urls = HTML_URL.findall(html)
    assert urls
    for url in urls:
        # Los enlaces a otros sitios y el correo no son archivos del sitio.
        if url.startswith(("https://", "mailto:")):
            continue
        assert url.startswith("/"), f"{url} no empieza en «/»"
        assert not url.startswith("//"), f"{url} apunta a otro sitio sin https"
    assert '<link rel="icon" href="/favicon.svg" type="image/svg+xml">' in html
    assert '<link rel="stylesheet" href="/css/site.css">' in html


def test_not_found_page_stays_out_of_search(tmp_path):
    """Los buscadores no la guardan, y la página no lleva JavaScript."""
    html = build_real_site(tmp_path)

    assert '<meta name="robots" content="noindex">' in html
    assert "<script" not in html


def test_not_found_page_escapes_html(tmp_path):
    """Un «<» en el nombre se muestra como texto también en la 404."""
    content_dir = tmp_path / "content"
    content_dir.mkdir()
    (content_dir / "profile.toml").write_text(TEST_PROFILE, encoding="utf-8")
    output_dir = tmp_path / "dist"

    build_site(content_dir, TEMPLATES_DIR, STATIC_DIR, output_dir)

    html = (output_dir / "404.html").read_text(encoding="utf-8")
    assert "Nombre &lt;b&gt;de prueba&lt;/b&gt;" in html
    assert "<b>de prueba</b>" not in html
