"""Pruebas de build_site.py.

Comprueban que la portada se genera con los datos de content/profile.toml, que el
sitio no se genera si queda un marcador [DATO: …], que static/ llega tal cual al
sitio, que cada archivo propio que se pide existe, que la portada lleva su ícono de
pestaña, que dice qué hace y qué busca, que el CV y el correo están a un toque, que el
CV va sin teléfono y que cada letra va con su licencia.
"""

import re
import shutil
import subprocess
from xml.etree import ElementTree

import pytest

from build_site import (
    CONTENT_DIR,
    STATIC_DIR,
    TEMPLATES_DIR,
    MissingDataError,
    build_site,
)

TEST_PROFILE = """\
name = "Nombre de prueba"
role = "Rol de prueba"
location = "Ciudad de prueba"

[[links]]
label = "GitHub"
url = "https://github.com/ejemplo"

[[links]]
label = "LinkedIn"
url = "https://www.linkedin.com/in/ejemplo"
"""

# Rutas propias del sitio («/css/…», «/fonts/…»), en el HTML y en los url() del CSS.
# No toma los enlaces a otros sitios, las anclas («#…») ni las rutas «//…».
HTML_LOCAL_URL = re.compile(r'(?:href|src)="(/(?!/)[^"#?]*)')
CSS_LOCAL_URL = re.compile(r'url\("?(/(?!/)[^")#?]*)')

CV_URL = "/cv/cv-renzo-diaz-desarrollador.pdf"
# Un celular del Perú: nueve cifras que empiezan en 9, juntas o de tres en tres.
MOBILE_NUMBER = re.compile(r"9\d{2}[ .-]?\d{3}[ .-]?\d{3}")


def make_content_dir(tmp_path, profile_text):
    """Crea un content/ de prueba con su profile.toml y devuelve su ruta."""
    content_dir = tmp_path / "content"
    content_dir.mkdir()
    (content_dir / "profile.toml").write_text(profile_text, encoding="utf-8")
    return content_dir


def test_build_writes_home_page(tmp_path):
    """La portada lleva el nombre, el rol, la ciudad y los dos enlaces."""
    content_dir = make_content_dir(tmp_path, TEST_PROFILE)
    output_dir = tmp_path / "dist"

    build_site(content_dir, TEMPLATES_DIR, STATIC_DIR, output_dir)

    html = (output_dir / "index.html").read_text(encoding="utf-8")
    assert "Nombre de prueba" in html
    assert "Rol de prueba" in html
    assert "Ciudad de prueba" in html
    assert 'href="https://github.com/ejemplo"' in html
    assert 'href="https://www.linkedin.com/in/ejemplo"' in html


def test_first_link_is_main_key(tmp_path):
    """El primer enlace de profile.toml sale como la tecla azul; los demás, no."""
    content_dir = make_content_dir(tmp_path, TEST_PROFILE)
    output_dir = tmp_path / "dist"

    build_site(content_dir, TEMPLATES_DIR, STATIC_DIR, output_dir)

    html = (output_dir / "index.html").read_text(encoding="utf-8")
    assert 'class="key main" href="https://github.com/ejemplo"' in html
    assert 'class="key" href="https://www.linkedin.com/in/ejemplo"' in html


def test_build_stops_on_placeholder(tmp_path):
    """Con un [DATO: …], el build falla, dice dónde está y no escribe dist/."""
    profile_text = TEST_PROFILE.replace("Ciudad de prueba", "[DATO: ciudad]")
    content_dir = make_content_dir(tmp_path, profile_text)
    output_dir = tmp_path / "dist"

    with pytest.raises(MissingDataError, match=r"content/profile\.toml:3"):
        build_site(content_dir, TEMPLATES_DIR, STATIC_DIR, output_dir)

    assert not output_dir.exists()


def test_build_escapes_html(tmp_path):
    """Un dato con HTML se muestra como texto, no se ejecuta."""
    profile_text = TEST_PROFILE.replace("Nombre de prueba", "<script>alert(1)</script>")
    content_dir = make_content_dir(tmp_path, profile_text)
    output_dir = tmp_path / "dist"

    build_site(content_dir, TEMPLATES_DIR, STATIC_DIR, output_dir)

    html = (output_dir / "index.html").read_text(encoding="utf-8")
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


def test_build_copies_static_files(tmp_path):
    """static/ llega tal cual a la raíz del sitio, sin los .DS_Store de macOS."""
    content_dir = make_content_dir(tmp_path, TEST_PROFILE)
    static_dir = tmp_path / "static"
    (static_dir / "fonts").mkdir(parents=True)
    (static_dir / "fonts" / "letra-latin.woff2").write_bytes(b"letra de prueba")
    (static_dir / "fonts" / ".DS_Store").write_bytes(b"de macOS")
    output_dir = tmp_path / "dist"

    build_site(content_dir, TEMPLATES_DIR, static_dir, output_dir)

    copied_font = output_dir / "fonts" / "letra-latin.woff2"
    assert copied_font.read_bytes() == b"letra de prueba"
    assert not (output_dir / "fonts" / ".DS_Store").exists()
    assert (output_dir / "index.html").is_file()


def test_real_content_builds(tmp_path):
    """El contenido real se genera sin datos pendientes y con todo static/."""
    output_dir = tmp_path / "dist"

    build_site(CONTENT_DIR, TEMPLATES_DIR, STATIC_DIR, output_dir)

    assert (output_dir / "index.html").is_file()
    static_files = [
        path
        for path in STATIC_DIR.rglob("*")
        if path.is_file() and path.name != ".DS_Store"
    ]
    assert static_files
    for path in static_files:
        assert (output_dir / path.relative_to(STATIC_DIR)).is_file()


def test_local_files_exist(tmp_path):
    """Cada archivo propio que piden las páginas y los estilos existe en el sitio."""
    output_dir = tmp_path / "dist"
    build_site(CONTENT_DIR, TEMPLATES_DIR, STATIC_DIR, output_dir)

    local_urls = set()
    for path in output_dir.rglob("*.html"):
        local_urls.update(HTML_LOCAL_URL.findall(path.read_text(encoding="utf-8")))
    for path in output_dir.rglob("*.css"):
        local_urls.update(CSS_LOCAL_URL.findall(path.read_text(encoding="utf-8")))

    assert local_urls
    for url in sorted(local_urls):
        target = output_dir / url.lstrip("/")
        if url.endswith("/"):
            target = target / "index.html"
        assert target.is_file(), f"{url} no existe en el sitio"


def test_home_page_has_tab_icon(tmp_path):
    """La portada pide su ícono de pestaña: la ventana de su kitty, en SVG."""
    output_dir = tmp_path / "dist"
    build_site(CONTENT_DIR, TEMPLATES_DIR, STATIC_DIR, output_dir)

    html = (output_dir / "index.html").read_text(encoding="utf-8")
    assert '<link rel="icon" href="/favicon.svg" type="image/svg+xml">' in html
    icon_path = output_dir / "favicon.svg"
    icon = ElementTree.parse(icon_path).getroot()
    assert icon.tag == "{http://www.w3.org/2000/svg}svg"
    assert icon.get("viewBox") == "0 0 32 32"
    # El fondo y el cian de su kitty, y el amarillo de la barra del sitio.
    icon_text = icon_path.read_text(encoding="utf-8")
    for color in ("#011627", "#00ffff", "#f7be2c"):
        assert color in icon_text, f"falta el color {color} en el ícono"


def test_home_page_has_its_summary(tmp_path):
    """La frase de profile.toml sale en la portada, antes de las teclas."""
    content_dir = make_content_dir(tmp_path, 'summary = "Hago esto."\n' + TEST_PROFILE)
    output_dir = tmp_path / "dist"

    build_site(content_dir, TEMPLATES_DIR, STATIC_DIR, output_dir)

    html = (output_dir / "index.html").read_text(encoding="utf-8")
    assert '<p class="lead">Hago esto.</p>' in html
    assert html.index("Hago esto.") < html.index('<ul class="keys">')


def test_summary_is_optional(tmp_path):
    """Sin la frase, la portada se genera igual y no deja un párrafo vacío."""
    content_dir = make_content_dir(tmp_path, TEST_PROFILE)
    output_dir = tmp_path / "dist"

    build_site(content_dir, TEMPLATES_DIR, STATIC_DIR, output_dir)

    assert 'class="lead"' not in (output_dir / "index.html").read_text(encoding="utf-8")


@pytest.mark.parametrize("page", ["index.html", "sobre-mi/index.html", "404.html"])
def test_email_is_one_tap_away(tmp_path, page):
    """La portada, Sobre mí y la 404 llevan una tecla que abre un correo."""
    output_dir = tmp_path / "dist"
    build_site(CONTENT_DIR, TEMPLATES_DIR, STATIC_DIR, output_dir)

    html = (output_dir / page).read_text(encoding="utf-8")
    assert re.search(r'<a class="key" href="mailto:[^"@]+@[^"@]+">Correo</a>', html)


@pytest.mark.parametrize(
    ("page", "key_class"),
    [
        ("index.html", "key main"),
        ("sobre-mi/index.html", "key main"),
        ("404.html", "key"),
    ],
)
def test_cv_is_one_tap_away(tmp_path, page, key_class):
    """El CV es la tecla azul de la portada y Sobre mí; la 404 también lo lleva."""
    output_dir = tmp_path / "dist"
    build_site(CONTENT_DIR, TEMPLATES_DIR, STATIC_DIR, output_dir)

    html = (output_dir / page).read_text(encoding="utf-8")
    assert f'<a class="{key_class}" href="{CV_URL}">CV en PDF</a>' in html
    assert (output_dir / CV_URL.lstrip("/")).read_bytes().startswith(b"%PDF-")


@pytest.mark.skipif(
    shutil.which("pdftotext") is None, reason="falta pdftotext, de poppler"
)
def test_published_pdfs_have_no_mobile_number():
    """Ningún PDF del sitio lleva un celular: el CV se publica sin teléfono."""
    pdf_paths = sorted(STATIC_DIR.rglob("*.pdf"))

    assert pdf_paths
    for path in pdf_paths:
        result = subprocess.run(
            ["pdftotext", str(path), "-"], capture_output=True, text=True, check=True
        )
        assert result.stdout.strip(), f"{path.name}: no se pudo leer su texto"
        assert not MOBILE_NUMBER.search(result.stdout), f"{path.name} lleva un celular"


def test_each_font_has_its_license():
    """Cada letra de static/fonts/ va con su licencia OFL, como ella pide."""
    fonts_dir = STATIC_DIR / "fonts"
    licensed_families = [
        path.name.removesuffix("-ofl.txt") for path in fonts_dir.glob("*-ofl.txt")
    ]
    font_paths = sorted(fonts_dir.glob("*.woff2"))

    assert font_paths
    for font_path in font_paths:
        has_license = any(
            font_path.name.startswith(f"{family}-") for family in licensed_families
        )
        assert has_license, f"{font_path.name} no tiene su archivo -ofl.txt"
