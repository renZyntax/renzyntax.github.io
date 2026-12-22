"""Pruebas de la vista previa: lo que Google, LinkedIn y WhatsApp muestran del sitio.

Al pegar un enlace, LinkedIn y WhatsApp leen del <head> el título, la descripción, la
dirección y la imagen (la tarjeta), y Google puede usar la descripción en sus
resultados. Esas etiquetas están una sola vez, en templates/base.html. Las llevan la
portada y las páginas; la 404, /workspace/ y /cuarto/, que lleva a ella, no, porque los
buscadores no las guardan.

Las descripciones se escriben en content/descriptions.toml: «inicio» es la portada y las
demás se llaman como su página. Si el archivo no existe, el sitio sale sin ellas; si
existe y falta una, o hay algo mal escrito, el sitio no se genera.

Lo que pide cada servicio, leído el 2026-12-21:

- LinkedIn: og:title, og:image, og:description y og:url
  (https://www.linkedin.com/help/linkedin/answer/a521928).
- WhatsApp: los mismos cuatro, con la dirección completa de la imagen:
  https://developers.facebook.com/documentation/business-messaging/whatsapp/link-previews/
- Google: una descripción distinta en cada página
  (https://developers.google.com/search/docs/appearance/snippet).
- Open Graph: además, og:type, y og:image:alt si hay imagen (https://ogp.me/).
"""

import re
from html.parser import HTMLParser

import pytest

from build_site import (
    CONTENT_DIR,
    SITE_URL,
    STATIC_DIR,
    TEMPLATES_DIR,
    InvalidDescriptionError,
    build_site,
    describe_card,
    load_profile,
    main,
    read_descriptions,
)

TEST_PROFILE = """\
name = "Nombre de prueba"
role = "Rol de prueba"
location = "Ciudad de prueba"

[[links]]
label = "GitHub"
url = "https://github.com/ejemplo"
"""

DESCRIPTIONS = """\
inicio = "Lo que dice la portada."
habilidades = "  Lo que uso.  "
eventos = "Todavía no tiene página."
"""

UNKNOWN_PAGE = (
    "no es una página del sitio (inicio, sobre-mi, proyectos, certificados, "
    "habilidades, eventos)"
)

# La dirección, el <title> y la descripción de cada página del sitio de prueba.
SITE_PAGES = [
    ("/", "Nombre de prueba · Rol de prueba", "Lo que dice la portada."),
    ("/habilidades/", "Habilidades · Nombre de prueba", "Lo que uso."),
]


class HeadReader(HTMLParser):
    """Junta el <title> y las etiquetas <meta> que tienen name o property."""

    def __init__(self):
        super().__init__()
        self.title = ""
        self.tags = []
        self._is_title = False

    def handle_starttag(self, tag, attrs):
        """Anota cada <meta> y avisa cuándo empieza el <title>."""
        values = dict(attrs)
        key = values.get("name") or values.get("property")
        if tag == "meta" and key:
            self.tags.append((key, values.get("content")))
        self._is_title = tag == "title"

    def handle_endtag(self, _tag):
        """Con cualquier cierre, ya no se está en el <title>."""
        self._is_title = False

    def handle_data(self, data):
        """Guarda el texto del <title>."""
        if self._is_title:
            self.title += data


def make_content_dir(tmp_path, descriptions, profile=TEST_PROFILE):
    """Crea content/ con el perfil, la página Habilidades y las descripciones dadas."""
    content_dir = tmp_path / "content"
    (content_dir / "pages").mkdir(parents=True)
    (content_dir / "profile.toml").write_text(profile, encoding="utf-8")
    page_path = content_dir / "pages" / "habilidades.md"
    page_path.write_text("# Habilidades\n\nLo que uso.\n", encoding="utf-8")
    if descriptions is not None:
        path = content_dir / "descriptions.toml"
        path.write_text(descriptions, encoding="utf-8")
    return content_dir


def read_head(output_dir, page):
    """Devuelve el <title> y las etiquetas de la vista previa de un archivo."""
    reader = HeadReader()
    reader.feed((output_dir / page).read_text(encoding="utf-8"))
    tags = [
        (key, content)
        for key, content in reader.tags
        if key == "description" or key.startswith(("og:", "twitter:"))
    ]
    return reader.title, tags


def get_file(route):
    """Devuelve el archivo de una dirección: «/eventos/» es eventos/index.html."""
    return f"{route}index.html".removeprefix("/")


def get_expected_tags(route, title, description):
    """Devuelve las etiquetas de una página del sitio de prueba."""
    tags = {
        "og:title": title,
        "og:type": "website",
        "og:url": f"{SITE_URL}{route}",
        "og:image": f"{SITE_URL}/tarjeta.png",
        "og:image:width": "1200",
        "og:image:height": "630",
        "og:image:alt": "Nombre de prueba · Rol de prueba · Ciudad de prueba",
        "og:site_name": "Nombre de prueba",
        "og:locale": "es_PE",
        "twitter:card": "summary_large_image",
    }
    if description is not None:
        tags |= {"description": description, "og:description": description}
    return sorted(tags.items())


# Lo que lleva cada página.


def test_site_url_is_complete():
    """La dirección del sitio lleva https:// y no termina en «/»."""
    assert re.fullmatch(r"https://[a-z0-9.-]+", SITE_URL)


@pytest.mark.parametrize(("route", "title", "description"), SITE_PAGES)
def test_page_has_its_preview(tmp_path, route, title, description):
    """La portada y cada página dicen lo suyo, y cada etiqueta va una vez."""
    content_dir = make_content_dir(tmp_path, DESCRIPTIONS)

    build_site(content_dir, TEMPLATES_DIR, STATIC_DIR, tmp_path / "dist")

    page_title, tags = read_head(tmp_path / "dist", get_file(route))
    assert page_title == title
    assert sorted(tags) == get_expected_tags(route, title, description)


@pytest.mark.parametrize(("route", "title", "_description"), SITE_PAGES)
def test_site_works_without_descriptions(tmp_path, route, title, _description):
    """Sin descriptions.toml, el sitio se genera y solo faltan las descripciones."""
    content_dir = make_content_dir(tmp_path, None)

    build_site(content_dir, TEMPLATES_DIR, STATIC_DIR, tmp_path / "dist")

    _, tags = read_head(tmp_path / "dist", get_file(route))
    assert sorted(tags) == get_expected_tags(route, title, None)


@pytest.mark.parametrize(
    "page", ["404.html", "workspace/index.html", "cuarto/index.html"]
)
def test_hidden_pages_have_no_preview(tmp_path, page):
    """La 404, /workspace/ y /cuarto/ no llevan descripción ni tarjeta."""
    content_dir = make_content_dir(tmp_path, DESCRIPTIONS)

    build_site(content_dir, TEMPLATES_DIR, STATIC_DIR, tmp_path / "dist")

    assert read_head(tmp_path / "dist", page)[1] == []


def test_description_does_not_bring_a_page(tmp_path):
    """Una descripción sin su página no es un error y no crea la página."""
    content_dir = make_content_dir(tmp_path, DESCRIPTIONS)

    build_site(content_dir, TEMPLATES_DIR, STATIC_DIR, tmp_path / "dist")

    assert not (tmp_path / "dist" / "eventos").exists()


def test_preview_escapes_html(tmp_path):
    """Unas comillas o un «<» no cortan la etiqueta: llegan como texto."""
    name = 'Ana "Nita" <b> & Cía'
    profile = TEST_PROFILE.replace('"Nombre de prueba"', f"'{name}'")
    text = "inicio = 'Uso \"comillas\", <b> y &.'\nhabilidades = 'Otra.'\n"
    content_dir = make_content_dir(tmp_path, text, profile)

    build_site(content_dir, TEMPLATES_DIR, STATIC_DIR, tmp_path / "dist")

    tags = dict(read_head(tmp_path / "dist", "index.html")[1])
    assert tags["og:title"] == f"{name} · Rol de prueba"
    assert tags["og:site_name"] == name
    assert tags["og:image:alt"] == f"{name} · Rol de prueba · Ciudad de prueba"
    assert tags["description"] == 'Uso "comillas", <b> y &.'
    assert tags["og:description"] == tags["description"]


def test_preview_is_only_in_base():
    """Las etiquetas se escriben una sola vez, en base.html."""
    for path in TEMPLATES_DIR.rglob("*.html"):
        template = path.read_text(encoding="utf-8")
        for part in ('property="og:', 'name="twitter:', 'name="description"'):
            assert (part in template) == (path.name == "base.html"), path.name


# Leer descriptions.toml.


def test_descriptions_are_read_for_the_given_pages(tmp_path):
    """Devuelve solo las de las páginas pedidas, sin espacios en los extremos."""
    content_dir = make_content_dir(tmp_path, DESCRIPTIONS)

    assert read_descriptions(content_dir, ["inicio", "habilidades"]) == (
        {"inicio": "Lo que dice la portada.", "habilidades": "Lo que uso."},
        [],
    )


def test_missing_file_gives_no_descriptions(tmp_path):
    """Sin el archivo no hay descripciones ni problemas."""
    content_dir = make_content_dir(tmp_path, None)

    assert read_descriptions(content_dir, ["inicio", "habilidades"]) == ({}, [])


def test_every_description_problem_is_listed(tmp_path):
    """Salen todos los problemas: los nombres de más y luego página por página."""
    text = (
        'inicio = "La portada."\nsobre-mi = "   "\neventos = 2026\nblog = "Nada."\n'
        '[otra]\ntexto = "Una tabla."\n'
    )
    content_dir = make_content_dir(tmp_path, text)

    descriptions, problems = read_descriptions(
        content_dir, ["inicio", "sobre-mi", "eventos", "habilidades"]
    )

    path = "content/descriptions.toml"
    assert descriptions == {"inicio": "La portada."}
    assert problems == [
        f"{path}: «blog» {UNKNOWN_PAGE}",
        f"{path}: «otra» {UNKNOWN_PAGE}",
        f"{path}: falta la descripción de «sobre-mi»",
        f"{path}: la descripción de «eventos» debe ser texto entre comillas",
        f"{path}: falta la descripción de «habilidades»",
    ]


def test_broken_file_is_reported(tmp_path):
    """Un archivo que no es TOML da un solo problema, con lo que dijo el lector."""
    content_dir = make_content_dir(tmp_path, 'inicio = "sin cerrar\n')

    descriptions, problems = read_descriptions(content_dir, ["inicio", "habilidades"])

    assert descriptions == {}
    [problem] = problems
    assert problem.startswith("content/descriptions.toml: no se pudo leer: ")


def test_build_stops_on_wrong_descriptions(tmp_path):
    """Si falta una descripción, el build falla, dice cuál y no toca dist/."""
    content_dir = make_content_dir(tmp_path, 'inicio = "La portada."\n')
    output_dir = tmp_path / "dist"
    output_dir.mkdir()
    (output_dir / "index.html").write_text("lo de antes", encoding="utf-8")

    with pytest.raises(InvalidDescriptionError) as error:
        build_site(content_dir, TEMPLATES_DIR, STATIC_DIR, output_dir)

    assert str(error.value) == (
        "El sitio no se generó: hay descripciones que faltan o están mal escritas.\n"
        "content/descriptions.toml: falta la descripción de «habilidades»"
    )
    assert (output_dir / "index.html").read_text(encoding="utf-8") == "lo de antes"


def test_main_reports_wrong_descriptions(tmp_path, monkeypatch, capsys):
    """main() devuelve 1 y escribe el problema, sin mostrar un traceback."""
    content_dir = make_content_dir(tmp_path, 'inicio = "La portada."\n')
    monkeypatch.setattr("build_site.CONTENT_DIR", content_dir)
    monkeypatch.setattr("build_site.OUTPUT_DIR", tmp_path / "dist")

    assert main() == 1
    assert "falta la descripción de «habilidades»" in capsys.readouterr().err


# El contenido real.


def test_real_previews_are_distinct(tmp_path):
    """Las páginas reales no repiten título ni descripción, y piden la tarjeta."""
    build_site(CONTENT_DIR, TEMPLATES_DIR, STATIC_DIR, tmp_path / "dist")
    card_text = describe_card(load_profile(CONTENT_DIR))

    previews = [
        dict(tags)
        for path in (tmp_path / "dist").rglob("*.html")
        if (tags := read_head(tmp_path / "dist", path)[1])
    ]

    assert previews
    for key in ("og:title", "og:url", "description"):
        values = [preview[key] for preview in previews if key in preview]
        assert len(values) == len(set(values)), f"se repite {key}"
    for preview in previews:
        card_path = preview["og:image"].removeprefix(f"{SITE_URL}/")
        assert (tmp_path / "dist" / card_path).is_file()
        assert preview["og:image:alt"] == card_text
