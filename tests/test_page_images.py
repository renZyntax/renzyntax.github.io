"""Pruebas de las imágenes de las páginas, como la captura de un proyecto.

Una imagen se escribe en el Markdown, sola en su párrafo:

    ![rótulo](/img/captura.webp "descripción")

En la página sale como una ventana chica: el rótulo se lee en la barra y la descripción
es el texto alternativo (alt). build_site.py saca el ancho y el alto de la cabecera del
WebP, para que la página le guarde su sitio y no salte cuando la imagen llega. Si una
imagen está mal escrita, el sitio no se genera.
"""

import re
from xml.etree import ElementTree

import pytest
from markupsafe import Markup

from build_site import (
    CONTENT_DIR,
    STATIC_DIR,
    TEMPLATES_DIR,
    InvalidPageError,
    build_site,
    parse_page,
    read_webp_size,
)

WIDTH, HEIGHT = 1360, 901
IMAGE = '![datos de prueba (demo)](/img/captura.webp "El menú & los «pendientes»")'
IMAGE_HTML = (
    '<figure class="shot"><figcaption class="bar">'
    '<span class="dots" aria-hidden="true"><i></i><i></i><i></i></span>'
    "<span>datos de prueba (demo)</span></figcaption>"
    '<img src="/img/captura.webp" alt="El menú &amp; los «pendientes»" '
    f'width="{WIDTH}" height="{HEIGHT}"/></figure>\n'
)
PNG_HEADER = b"\x89PNG\r\n\x1a\n" + bytes(40)

NOT_ALONE = "la imagen «/img/captura.webp» debe ir sola en su párrafo"
NO_TEXTS = (
    "la imagen «/img/captura.webp» necesita un rótulo y una descripción: "
    '![rótulo](/img/captura.webp "descripción")'
)

TEST_PROFILE = """\
name = "Nombre de prueba"
role = "Rol de prueba"
location = "Ciudad de prueba"
links = []
"""
MAIN_BLOCK = re.compile(r"<main\b.*?</main>", re.DOTALL)


def make_webp(kind, width, height):
    """Devuelve la cabecera de un WebP de ese tipo y tamaño, sin su imagen."""
    if kind == "VP8L":
        # Sin pérdida: una firma y dos números de 14 bits, cada uno menos 1.
        size = (width - 1) | (height - 1) << 14
        data = b"\x2f" + size.to_bytes(4, "little")
    elif kind == "VP8 ":
        # Con pérdida: 3 bytes del cuadro, el código de inicio y dos de 16 bits.
        data = bytes(3) + b"\x9d\x01\x2a"
        data += width.to_bytes(2, "little") + height.to_bytes(2, "little")
    else:
        # Con transparencia o datos extra: las opciones y dos de 24 bits, menos 1.
        data = bytes(4)
        data += (width - 1).to_bytes(3, "little") + (height - 1).to_bytes(3, "little")
    chunk = kind.encode() + len(data).to_bytes(4, "little") + data.ljust(16, b"\0")
    return b"RIFF" + (4 + len(chunk)).to_bytes(4, "little") + b"WEBP" + chunk


@pytest.fixture
def static_dir(tmp_path):
    """Crea static/ con una captura en WebP y una imagen que no lo es."""
    image_dir = tmp_path / "static" / "img"
    image_dir.mkdir(parents=True)
    (image_dir / "captura.webp").write_bytes(make_webp("VP8L", WIDTH, HEIGHT))
    (image_dir / "captura.png").write_bytes(PNG_HEADER)
    return tmp_path / "static"


def make_content_dir(tmp_path, text):
    """Crea content/ con el perfil y una página de Proyectos con ese texto."""
    pages_dir = tmp_path / "content" / "pages"
    pages_dir.mkdir(parents=True)
    (pages_dir / "proyectos.md").write_text(text, encoding="utf-8")
    (tmp_path / "content" / "profile.toml").write_text(TEST_PROFILE, encoding="utf-8")
    return tmp_path / "content"


# Leer el tamaño.


@pytest.mark.parametrize("size", [(WIDTH, HEIGHT), (1, 16383), (16383, 1)])
@pytest.mark.parametrize("kind", ["VP8L", "VP8 ", "VP8X"])
def test_webp_size_comes_from_its_header(tmp_path, kind, size):
    """El tamaño sale de la cabecera en los tres tipos de WebP que existen."""
    path = tmp_path / "imagen.webp"
    path.write_bytes(make_webp(kind, *size))

    assert read_webp_size(path) == size


@pytest.mark.parametrize(
    "data",
    [
        pytest.param(b"", id="vacío"),
        pytest.param(PNG_HEADER, id="png"),
        pytest.param(make_webp("VP8L", WIDTH, HEIGHT)[:20], id="cortado"),
        pytest.param(make_webp("OTRO", WIDTH, HEIGHT), id="tipo-desconocido"),
    ],
)
def test_other_files_have_no_size(tmp_path, data):
    """Lo que no es un WebP no tiene tamaño, aunque se llame .webp."""
    path = tmp_path / "imagen.webp"
    path.write_bytes(data)

    assert read_webp_size(path) is None


# Leer un Markdown con una imagen.


def test_image_becomes_a_small_window(static_dir):
    """Sale con su barra, su descripción y su tamaño, y no cambia a sus vecinos."""
    text = (
        "# Proyectos\n\n## FincaCore\n\nEn desarrollo · privado\n\n"
        f"{IMAGE}\n\nUn párrafo.\n\nPython · pytest\n"
    )

    [section] = parse_page("proyectos", text, static_dir).sections

    assert section.body == Markup(
        '<p class="meta">En desarrollo · privado</p>\n'
        f"{IMAGE_HTML}"
        "<p>Un párrafo.</p>\n"
        '<p class="tags">Python · pytest</p>\n'
    )


def test_image_under_the_title_is_not_the_lead(static_dir):
    """Una imagen justo debajo del título va en la introducción, no como entrada."""
    page = parse_page("proyectos", f"# Proyectos\n\n{IMAGE}\n\nTexto.\n", static_dir)

    assert page.lead == ""
    assert page.intro == Markup(f"{IMAGE_HTML}<p>Texto.</p>\n")


# Lo que frena el sitio.


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        pytest.param(f"Mira: {IMAGE}", NOT_ALONE, id="con-texto"),
        pytest.param(f"{IMAGE}\n{IMAGE}", NOT_ALONE, id="dos-juntas"),
        pytest.param(f"[{IMAGE}](https://example.com)", NOT_ALONE, id="en-un-enlace"),
        pytest.param(f"- {IMAGE}", NOT_ALONE, id="en-una-lista"),
        pytest.param(f"## {IMAGE}", NOT_ALONE, id="en-un-título"),
        pytest.param('![](/img/captura.webp "Algo")', NO_TEXTS, id="sin-rótulo"),
        pytest.param("![demo](/img/captura.webp)", NO_TEXTS, id="sin-descripción"),
        pytest.param(
            '![demo](/img/captura.webp " ")', NO_TEXTS, id="descripción-vacía"
        ),
        pytest.param(
            '![demo](/img/otra.webp "Algo")',
            "la imagen «/img/otra.webp» no está en static/",
            id="no-existe",
        ),
        pytest.param(
            '![demo](img/captura.webp "Algo")',
            "la ruta de la imagen «img/captura.webp» debe empezar con «/»",
            id="sin-la-raíz",
        ),
        pytest.param(
            '![demo](/img/captura.png "Algo")',
            "la imagen «/img/captura.png» no es un WebP",
            id="no-es-webp",
        ),
    ],
)
def test_wrong_image_is_a_problem(static_dir, text, problem):
    """Una imagen mal escrita detiene la lectura y el error dice qué revisar."""
    with pytest.raises(InvalidPageError) as error:
        parse_page("proyectos", f"# Proyectos\n\nEntrada.\n\n{text}\n", static_dir)

    assert str(error.value) == problem


def test_build_looks_for_images_in_its_static_dir(tmp_path, static_dir):
    """El sitio lleva la imagen y su archivo; sin el archivo, no se genera."""
    content_dir = make_content_dir(tmp_path, f"# Proyectos\n\n## Uno\n\n{IMAGE}\n")
    output_dir = tmp_path / "dist"

    build_site(content_dir, TEMPLATES_DIR, static_dir, output_dir)

    html = (output_dir / "proyectos" / "index.html").read_text(encoding="utf-8")
    assert IMAGE_HTML in html
    assert (output_dir / "img" / "captura.webp").is_file()

    (static_dir / "img" / "captura.webp").unlink()
    with pytest.raises(InvalidPageError) as error:
        build_site(content_dir, TEMPLATES_DIR, static_dir, output_dir)
    assert str(error.value) == (
        "El sitio no se generó: hay páginas mal escritas.\n"
        "content/pages/proyectos.md: la imagen «/img/captura.webp» no está en static/"
    )


# La captura real.


def test_fincacore_capture_says_it_is_a_demo(tmp_path):
    """La captura de FincaCore lleva datos inventados, y su barra lo dice."""
    build_site(CONTENT_DIR, TEMPLATES_DIR, STATIC_DIR, tmp_path / "dist")

    html = (tmp_path / "dist" / "proyectos" / "index.html").read_text(encoding="utf-8")
    [main_block] = MAIN_BLOCK.findall(html)
    [figure] = ElementTree.fromstring(main_block).iter("figure")
    [image] = figure.iter("img")

    assert "".join(figure.find("figcaption").itertext()) == "datos de prueba (demo)"
    assert image.get("src") == "/img/fincacore-inicio.webp"
    assert "FincaCore" in image.get("alt")
