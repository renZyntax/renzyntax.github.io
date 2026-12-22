"""Pruebas de las cinco páginas: Sobre mí, Proyectos, Certificados, Habilidades, etc.

Cada página se escribe en un Markdown, content/pages/<slug>.md, y sale en
dist/<slug>/index.html. Sin archivo no hay página ni enlace. Certificados sale solo si
hay algún certificado en content/certificates/, con una sección por cada uno. Si una
página está mal escrita, el sitio no se genera y el error dice qué archivo revisar.

El HTML esperado sale de correr markdown-it-py 4.4.0 con los mismos textos. El <main>
de cada página se lee como XML: así se comprueba también que cierra sus etiquetas.
"""

import datetime
import re
from html import escape
from xml.etree import ElementTree

import pytest
from markdown_it import MarkdownIt
from markupsafe import Markup

from build_site import (
    CONTENT_DIR,
    STATIC_DIR,
    TEMPLATES_DIR,
    Certificate,
    HttpsUrl,
    InvalidPageError,
    Page,
    Section,
    build_site,
    format_long_date,
    main,
    parse_page,
    read_pages,
)

# El orden del plan: es el del menú y el de la portada.
SLUGS = ["sobre-mi", "proyectos", "certificados", "habilidades", "eventos"]

NO_TITLE = "la primera línea debe ser el título: «# Título»"
TWO_TITLES = "lleva más de un «# Título»; las secciones van con «## »"
NO_CONTENT = "no tiene contenido debajo del título"
UNKNOWN_PAGE = f"no es una página del sitio ({', '.join(SLUGS)})"
NO_CERTIFICATES = "no hay ningún certificado en content/certificates/"

TEST_PROFILE = """\
name = "Nombre de prueba"
role = "Rol de prueba"
location = "Ciudad de prueba"

[[links]]
label = "LinkedIn"
url = "https://www.linkedin.com/in/ejemplo"

[[links]]
label = "GitHub"
url = "https://github.com/ejemplo"
"""
# La tecla del cuarto, que va primero en la portada.
ROOM_LINK = ("/workspace/", "Diorama 3D de mi workspace")
PROFILE_LINKS = [
    ("https://www.linkedin.com/in/ejemplo", "LinkedIn"),
    ("https://github.com/ejemplo", "GitHub"),
]

# Certificados completos e inventados: solo existen en estas pruebas.
CERTIFICATE_TEXT = """\
name = "Curso de prueba"
issuer = "Emisor de prueba"
date = 2026-07-02
url = "https://example.com/certificado/123"
"""
OLD_CERTIFICATE = Certificate(
    name="Curso antiguo",
    issuer="Emisor de prueba",
    date=datetime.date(2025, 3, 14),
    url=HttpsUrl("https://example.com/certificado/1"),
)
NEW_CERTIFICATE = Certificate(
    name="Curso nuevo",
    issuer="Otro emisor",
    date=datetime.date(2026, 7, 2),
    url=HttpsUrl("https://example.com/certificado/2"),
)
CERTIFICATES_PAGE = """\
# Mis certificados

Todos con su enlace.

## Curso antiguo

Lo que vi en el curso.
"""

SAMPLE_TEXT = """\
# Proyectos & más

Primer párrafo con [un enlace](https://example.com/a?b=1&c=2) y <b>HTML</b> suelto.

Segundo párrafo · con puntos.

- Uno · dos
- Tres

## Primera **sección** #2

En uso · [example.com](https://example.com)

Un párrafo · en el medio.

### Un puesto

Lima · 2026

1. Uno · dos
2. Tres

Python · pytest

## Segunda sección

Solo datos · al cierre

## Tercera sección

Un párrafo sin puntos.

- Una lista · al cierre
"""
SAMPLE_PAGE = Page(
    slug="proyectos",
    title="Proyectos & más",
    lead=Markup(
        '<p class="lead">Primer párrafo con '
        '<a href="https://example.com/a?b=1&amp;c=2">un enlace</a> '
        "y &lt;b&gt;HTML&lt;/b&gt; suelto.</p>\n"
    ),
    intro=Markup(
        "<p>Segundo párrafo · con puntos.</p>\n"
        "<ul>\n<li>Uno · dos</li>\n<li>Tres</li>\n</ul>\n"
    ),
    sections=(
        Section(
            title="Primera sección #2",
            body=Markup(
                '<p class="meta">En uso · '
                '<a href="https://example.com">example.com</a></p>\n'
                "<p>Un párrafo · en el medio.</p>\n"
                "<h3>Un puesto</h3>\n"
                '<p class="meta">Lima · 2026</p>\n'
                "<ol>\n<li>Uno · dos</li>\n<li>Tres</li>\n</ol>\n"
                '<p class="tags">Python · pytest</p>\n'
            ),
        ),
        Section(
            title="Segunda sección",
            body=Markup('<p class="meta">Solo datos · al cierre</p>\n'),
        ),
        Section(
            title="Tercera sección",
            body=Markup(
                "<p>Un párrafo sin puntos.</p>\n"
                "<ul>\n<li>Una lista · al cierre</li>\n</ul>\n"
            ),
        ),
    ),
)

# El sitio de prueba: cuatro de las cinco páginas.
SITE_PAGES = {
    "sobre-mi.md": (
        "# Sobre mí\n\nHola, soy yo.\n\nOtro párrafo.\n\n"
        "## Experiencia\n\n### Un puesto\n\nLima · 2026\n\n- Una tarea.\n"
    ),
    "proyectos.md": SAMPLE_TEXT,
    "certificados.md": "# Certificados\n\n## Curso de prueba\n\nLo que vi ahí.\n",
    "habilidades.md": "# Habilidades\n\nLo que uso.\n\n## Lenguajes\n\n- Python.\n",
}
SITE_LINKS = [
    ("/sobre-mi/", "Sobre mí"),
    ("/proyectos/", "Proyectos & más"),
    ("/certificados/", "Certificados"),
    ("/habilidades/", "Habilidades"),
]

# Los Markdown reales: pueden faltar, y entonces sus pruebas se saltan.
REAL_PAGES = sorted((CONTENT_DIR / "pages").glob("[!_]*.md"))

MAIN_BLOCK = re.compile(r"<main\b.*?</main>", re.DOTALL)
SCRIPT_BLOCK = re.compile(r"<script\b.*?</script>", re.DOTALL)
STELLA_SCRIPT = '<script type="module" src="/js/stella.js"></script>'


def make_content_dir(tmp_path, pages, certificates=None):
    """Crea content/ con el perfil, las páginas y los certificados dados."""
    content_dir = tmp_path / "content"
    for folder, files in (("pages", pages), ("certificates", certificates or {})):
        (content_dir / folder).mkdir(parents=True)
        for file_name, text in files.items():
            (content_dir / folder / file_name).write_text(text, encoding="utf-8")
    (content_dir / "profile.toml").write_text(TEST_PROFILE, encoding="utf-8")
    return content_dir


def read_html(output_dir, slug):
    """Devuelve el HTML de una página del sitio generado."""
    return (output_dir / slug / "index.html").read_text(encoding="utf-8")


def get_main(html):
    """Devuelve el <main> de la página como árbol."""
    [block] = MAIN_BLOCK.findall(html)
    return ElementTree.fromstring(block)


def get_text(element):
    """Devuelve el texto de un elemento, con un solo espacio entre palabras."""
    return " ".join("".join(element.itertext()).split())


def get_links(element):
    """Devuelve la dirección y el texto de cada enlace que hay en un elemento."""
    return [(link.get("href"), get_text(link)) for link in element.iter("a")]


def get_page_slugs(output_dir):
    """Devuelve las carpetas del sitio que llevan una página."""
    return {path.parent.name for path in output_dir.glob("*/index.html")}


@pytest.fixture(scope="module")
def site_dir(tmp_path_factory):
    """Genera una vez el sitio de prueba y devuelve su carpeta."""
    tmp_path = tmp_path_factory.mktemp("prueba")
    content_dir = make_content_dir(
        tmp_path, SITE_PAGES, {"curso.toml": CERTIFICATE_TEXT}
    )
    build_site(content_dir, TEMPLATES_DIR, STATIC_DIR, tmp_path / "dist")
    return tmp_path / "dist"


@pytest.fixture(scope="module")
def real_site_dir(tmp_path_factory):
    """Genera una vez el sitio con el contenido real y devuelve su carpeta."""
    output_dir = tmp_path_factory.mktemp("real") / "dist"
    build_site(CONTENT_DIR, TEMPLATES_DIR, STATIC_DIR, output_dir)
    return output_dir


# Leer un Markdown.


def test_page_is_read_by_parts():
    """El título, el primer párrafo, la introducción y las secciones van aparte."""
    assert parse_page("proyectos", SAMPLE_TEXT) == SAMPLE_PAGE


def test_page_may_start_with_a_section():
    """Sin texto antes de la primera sección, lead e intro van vacíos."""
    page = parse_page("eventos", "# Eventos\n\n## PyDay\n\nTexto.\n")

    assert (page.lead, page.intro) == ("", "")
    assert page.sections == (Section("PyDay", Markup("<p>Texto.</p>\n")),)


def test_lead_is_only_a_paragraph():
    """Si debajo del título va una lista, no hay lead: todo es introducción."""
    page = parse_page("habilidades", "# Habilidades\n\n- Una lista\n\nUn párrafo.\n")

    assert page.lead == ""
    assert page.intro == "<ul>\n<li>Una lista</li>\n</ul>\n<p>Un párrafo.</p>\n"


# Leer content/pages/.


def test_link_text_can_break_after_each_slash():
    """Una dirección larga se parte después de un «/», no a mitad de palabra."""
    text = "# Habilidades\n\n[example.com/a/b](https://example.com/a/b) y c/d.\n"

    page = parse_page("habilidades", text)

    assert page.lead == Markup(
        '<p class="lead"><a href="https://example.com/a/b">'
        "example.com/<wbr/>a/<wbr/>b</a> y c/d.</p>\n"
    )


def test_pages_follow_the_plan_order(tmp_path):
    """Las páginas salen en el orden del plan, no por el nombre del archivo."""
    files = {f"{slug}.md": f"# Título de {slug}\n\nTexto.\n" for slug in SLUGS}
    content_dir = make_content_dir(tmp_path, files)

    pages, problems = read_pages(content_dir, [NEW_CERTIFICATE])

    assert [page.slug for page in pages] == SLUGS
    assert [page.title for page in pages] == [f"Título de {slug}" for slug in SLUGS]
    assert problems == []


def test_missing_folder_gives_no_pages(tmp_path):
    """Sin content/pages/ ni certificados no hay páginas ni problemas."""
    assert read_pages(tmp_path / "content", []) == ([], [])


def test_every_page_problem_is_listed(tmp_path):
    """Se listan todos los problemas, por archivo, y se saltan los que llevan «_»."""
    content_dir = make_content_dir(
        tmp_path,
        {
            "habilidades.md": "# Habilidades\n",
            "contacto.md": "# Contacto\n\nTexto.\n",
            "eventos.md": "Texto.\n",
            "proyectos.md": SAMPLE_TEXT,
            "_borrador.md": "",
        },
    )

    assert read_pages(content_dir, []) == (
        [SAMPLE_PAGE],
        [
            f"content/pages/contacto.md: {UNKNOWN_PAGE}",
            f"content/pages/eventos.md: {NO_TITLE}",
            f"content/pages/habilidades.md: {NO_CONTENT}",
        ],
    )


def test_certificates_page_needs_no_file(tmp_path):
    """Con un certificado basta: hay una sección por cada uno, del más nuevo atrás."""
    content_dir = make_content_dir(tmp_path, {})

    assert read_pages(content_dir, [OLD_CERTIFICATE, NEW_CERTIFICATE]) == (
        [
            Page(
                slug="certificados",
                title="Certificados",
                lead=Markup(""),
                intro=Markup(""),
                sections=(
                    Section("Curso nuevo", Markup(""), NEW_CERTIFICATE),
                    Section("Curso antiguo", Markup(""), OLD_CERTIFICATE),
                ),
            )
        ],
        [],
    )


def test_certificate_takes_its_text_from_the_page(tmp_path):
    """La sección que se llama como un certificado le da su texto."""
    content_dir = make_content_dir(tmp_path, {"certificados.md": CERTIFICATES_PAGE})

    [page], problems = read_pages(content_dir, [OLD_CERTIFICATE, NEW_CERTIFICATE])

    assert problems == []
    assert page.title == "Mis certificados"
    assert page.lead == '<p class="lead">Todos con su enlace.</p>\n'
    assert page.sections == (
        Section("Curso nuevo", Markup(""), NEW_CERTIFICATE),
        Section(
            "Curso antiguo",
            Markup("<p>Lo que vi en el curso.</p>\n"),
            OLD_CERTIFICATE,
        ),
    )


def test_certificate_text_needs_its_certificate(tmp_path):
    """Una sección que no se llama como ningún certificado es un problema."""
    content_dir = make_content_dir(tmp_path, {"certificados.md": CERTIFICATES_PAGE})

    assert read_pages(content_dir, [NEW_CERTIFICATE]) == (
        [],
        [
            "content/pages/certificados.md: "
            "«Curso antiguo» no tiene su certificado en content/certificates/"
        ],
    )


# Lo que frena el sitio.


@pytest.mark.parametrize(
    ("file_name", "text", "problem"),
    [
        pytest.param("habilidades.md", "", NO_TITLE, id="vacía"),
        pytest.param(
            "habilidades.md", "Texto.\n\n# Habilidades\n", NO_TITLE, id="texto-antes"
        ),
        pytest.param(
            "habilidades.md", "## Equipo\n\nTexto.\n", NO_TITLE, id="sin-título"
        ),
        pytest.param("habilidades.md", "#\n\nTexto.\n", NO_TITLE, id="título-vacío"),
        pytest.param(
            "habilidades.md", "# A\n\nTexto.\n\n# B\n", TWO_TITLES, id="dos-títulos"
        ),
        pytest.param("habilidades.md", "# Habilidades\n", NO_CONTENT, id="solo-título"),
        pytest.param("contacto.md", "# A\n\nTexto.\n", UNKNOWN_PAGE, id="desconocida"),
        pytest.param(
            "certificados.md", CERTIFICATES_PAGE, NO_CERTIFICATES, id="sin-certificados"
        ),
    ],
)
def test_build_stops_on_wrong_page(tmp_path, file_name, text, problem):
    """Con una página mal escrita, el build falla, dice dónde y no escribe dist/."""
    content_dir = make_content_dir(tmp_path, {file_name: text})
    output_dir = tmp_path / "dist"

    with pytest.raises(InvalidPageError) as error:
        build_site(content_dir, TEMPLATES_DIR, STATIC_DIR, output_dir)

    assert str(error.value) == (
        "El sitio no se generó: hay páginas mal escritas.\n"
        f"content/pages/{file_name}: {problem}"
    )
    assert not output_dir.exists()


def test_main_reports_wrong_page(tmp_path, monkeypatch, capsys):
    """main() devuelve 1 y escribe el problema, sin mostrar un traceback."""
    content_dir = make_content_dir(tmp_path, {"habilidades.md": "# Habilidades\n"})
    monkeypatch.setattr("build_site.CONTENT_DIR", content_dir)
    monkeypatch.setattr("build_site.OUTPUT_DIR", tmp_path / "dist")

    assert main() == 1
    assert f"content/pages/habilidades.md: {NO_CONTENT}" in capsys.readouterr().err


# Las páginas generadas.


def test_only_existing_pages_are_written(site_dir):
    """Se escribe una carpeta por página que existe, además de las del cuarto."""
    assert get_page_slugs(site_dir) == {
        "workspace",
        "cuarto",
        "sobre-mi",
        "proyectos",
        "certificados",
        "habilidades",
    }


@pytest.mark.parametrize(("route", "title"), SITE_LINKS)
def test_page_has_its_bar_and_title(site_dir, route, title):
    """Cada página lleva su <title>, un solo <h1>, la barra y la X a la portada."""
    slug = route.strip("/")
    html = read_html(site_dir, slug)
    article = get_main(html).find(".//article")
    bar = article[0]
    [heading] = article.iter("h1")
    [close] = bar.iter("a")

    assert f"<title>{escape(title)} · Nombre de prueba</title>" in html
    assert article.get("aria-labelledby") == heading.get("id")
    assert (bar.get("class"), get_text(bar)) == ("bar", f"cat · {slug}")
    assert (close.get("class"), close.get("href")) == ("x", "/")
    assert close.get("aria-label") == "Cerrar y volver a la portada"


@pytest.mark.parametrize("route", [route for route, _ in SITE_LINKS])
def test_menu_links_the_pages_and_marks_this_one(site_dir, route):
    """El menú va bajo la barra, con las páginas que existen, y marca la actual."""
    article = get_main(read_html(site_dir, route.strip("/"))).find(".//article")
    menu = article[1]
    marks = {link.get("href"): link.get("aria-current") for link in menu.iter("a")}

    assert (menu.tag, menu.get("aria-label")) == ("nav", "Páginas")
    assert get_links(menu) == SITE_LINKS
    assert marks == {
        other: "page" if other == route else None for other, _ in SITE_LINKS
    }


def test_home_page_links_the_pages(site_dir):
    """La portada lleva al cuarto, a los enlaces del perfil y a cada página."""
    home = get_main((site_dir / "index.html").read_text(encoding="utf-8"))
    [menu] = home.iter("nav")

    assert menu.get("aria-label") == "Páginas"
    assert [link.get("class") for link in menu.iter("a")] == ["key"] * len(SITE_LINKS)
    assert get_links(menu) == SITE_LINKS
    assert get_links(home) == [ROOM_LINK, *PROFILE_LINKS, *SITE_LINKS]


def test_site_without_pages_has_no_menu(tmp_path):
    """Sin páginas ni certificados, la portada no lleva el menú."""
    content_dir = make_content_dir(tmp_path, {})
    output_dir = tmp_path / "dist"

    build_site(content_dir, TEMPLATES_DIR, STATIC_DIR, output_dir)

    assert get_page_slugs(output_dir) == {"workspace", "cuarto"}
    assert "<nav" not in (output_dir / "index.html").read_text(encoding="utf-8")


def test_one_certificate_brings_its_page(tmp_path):
    """Con un certificado y ningún Markdown aparece Certificados, con su enlace."""
    content_dir = make_content_dir(tmp_path, {}, {"curso.toml": CERTIFICATE_TEXT})
    output_dir = tmp_path / "dist"

    build_site(content_dir, TEMPLATES_DIR, STATIC_DIR, output_dir)

    home = get_main((output_dir / "index.html").read_text(encoding="utf-8"))
    assert get_page_slugs(output_dir) == {"workspace", "cuarto", "certificados"}
    assert get_links(home)[-1] == ("/certificados/", "Certificados")


def test_about_page_opens_with_the_profile(site_dir):
    """Sobre mí abre con el nombre, el rol, el dibujo y las teclas de la portada."""
    about = get_main(read_html(site_dir, "sobre-mi"))
    [role] = about.findall(".//p[@class='role']")
    [drawing] = about.findall(".//div[@class='art']")
    [keys] = about.findall(".//ul[@class='keys']")
    text = get_text(about)

    assert get_text(about.find(".//h1")) == "Nombre de prueba"
    assert get_text(role) == "Rol de prueba"
    assert drawing.get("aria-hidden") == "true"
    assert drawing.find("svg") is not None
    assert get_links(keys) == PROFILE_LINKS
    assert [link.get("class") for link in keys.iter("a")] == ["key main", "key"]
    # Las teclas van entre el primer párrafo y los demás.
    assert text.index("Hola, soy yo.") < text.index("LinkedIn GitHub")
    assert text.index("LinkedIn GitHub") < text.index("Otro párrafo.")


def test_other_pages_open_with_their_title(site_dir):
    """Las demás abren con su título, su primer párrafo y su introducción."""
    html = read_html(site_dir, "proyectos")
    page = get_main(html)

    assert get_text(page.find(".//h1")) == "Proyectos & más"
    assert str(SAMPLE_PAGE.lead) in html
    assert str(SAMPLE_PAGE.intro) in html
    assert page.find(".//div[@class='art']") is None
    assert page.find(".//ul[@class='keys']") is None


def test_sections_are_named_by_their_heading(site_dir):
    """Cada sección lleva su título en un <h2>, que la nombra, y su texto."""
    html = read_html(site_dir, "proyectos")
    sections = get_main(html).findall(".//section")
    headings = [section.find("h2") for section in sections]

    assert [get_text(heading) for heading in headings] == [
        section.title for section in SAMPLE_PAGE.sections
    ]
    assert len({heading.get("id") for heading in headings}) == len(headings)
    for section, heading in zip(sections, headings, strict=True):
        assert section.get("aria-labelledby") == heading.get("id")
    for section in SAMPLE_PAGE.sections:
        assert str(section.body) in html


@pytest.mark.parametrize("route", [route for route, _ in SITE_LINKS])
def test_stella_sleeps_above_the_sections(site_dir, route):
    """Stella duerme una vez por página, entre el encabezado y las secciones."""
    article = get_main(read_html(site_dir, route.strip("/"))).find(".//article")
    classes = [child.get("class") for child in article]
    line = classes.index("sep")

    assert classes.count("sep") == 1
    assert article[line].get("aria-hidden") == "true"
    assert article[line].find("svg") is not None
    assert "section" not in [child.tag for child in article[:line]]
    assert {child.tag for child in article[line + 1 :]} == {"section"}


@pytest.mark.parametrize(
    ("route", "scripts"),
    [
        ("/sobre-mi/", []),
        ("/proyectos/", [STELLA_SCRIPT]),
        ("/certificados/", []),
        ("/habilidades/", []),
    ],
)
def test_script_only_where_stella_can_leap(site_dir, route, scripts):
    """El script de Stella va solo si hay más de una línea: con dos secciones o más."""
    html = read_html(site_dir, route.strip("/"))

    assert SCRIPT_BLOCK.findall(html) == scripts
    assert (site_dir / "js" / "stella.js").is_file()


def test_certificate_says_who_when_and_where(site_dir):
    """Un certificado lleva quién lo emite, su fecha y el enlace, y luego su texto."""
    [section] = get_main(read_html(site_dir, "certificados")).findall(".//section")
    [line] = section.findall(".//p[@class='meta']")
    [date] = line.iter("time")
    [link] = line.iter("a")

    assert (
        get_text(line) == "Emisor de prueba · 2 de julio de 2026 · Ver el certificado"
    )
    assert (date.get("datetime"), get_text(date)) == (
        "2026-07-02",
        "2 de julio de 2026",
    )
    assert link.get("href") == "https://example.com/certificado/123"
    assert link.get("aria-label") == "Ver el certificado de Curso de prueba"
    assert get_text(section).endswith("Ver el certificado Lo que vi ahí.")


@pytest.mark.parametrize(
    ("date", "text"),
    [
        (datetime.date(2026, 7, 12), "12 de julio de 2026"),
        (datetime.date(2026, 1, 1), "1 de enero de 2026"),
        (datetime.date(2025, 9, 30), "30 de septiembre de 2025"),
        (datetime.date(2024, 12, 5), "5 de diciembre de 2024"),
    ],
)
def test_long_date_is_in_spanish(date, text):
    """La fecha se escribe en español y sin ceros, sea cual sea el equipo."""
    assert format_long_date(date) == text


def test_loose_html_is_shown_as_text(tmp_path):
    """El HTML suelto en un Markdown sale como texto, también en el título."""
    content_dir = make_content_dir(
        tmp_path,
        {"habilidades.md": "# <b>Habilidades</b>\n\n<script>alert(1)</script>\n"},
    )

    build_site(content_dir, TEMPLATES_DIR, STATIC_DIR, tmp_path / "dist")

    html = read_html(tmp_path / "dist", "habilidades")
    assert "<b>" not in html
    assert "<script" not in html
    assert "&lt;b&gt;Habilidades&lt;/b&gt;" in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html


def test_no_template_skips_the_escape():
    """Ninguna plantilla usa |safe: lo que ya es HTML llega como Markup."""
    for path in TEMPLATES_DIR.rglob("*.html"):
        template = path.read_text(encoding="utf-8")
        assert not re.search(r"\|\s*safe\b", template), f"{path.name} usa |safe"


# Los textos reales.


@pytest.mark.parametrize("path", REAL_PAGES, ids=lambda path: path.stem)
def test_real_page_keeps_every_text_and_link(real_site_dir, path):
    """Todo el texto y cada enlace de un Markdown real están en su página."""
    page = get_main(read_html(real_site_dir, path.stem))
    page_text = get_text(page)
    page_urls = {url for url, _ in get_links(page)}
    markdown = MarkdownIt("commonmark", {"html": False})

    for token in markdown.parse(path.read_text(encoding="utf-8")):
        parts = token.children or []
        text = "".join(
            " " if part.type in ("softbreak", "hardbreak") else part.content
            for part in parts
        )
        assert " ".join(text.split()) in page_text
        for part in parts:
            if part.type == "link_open":
                assert part.attrs["href"] in page_urls


def test_claude_code_is_named_once(real_site_dir):
    """Claude Code se nombra una sola vez en todo el sitio: en Sobre mí."""
    counts = {
        str(path.relative_to(real_site_dir)): count
        for path in real_site_dir.rglob("*.html")
        if (count := path.read_text(encoding="utf-8").count("Claude Code"))
    }

    assert counts == {"sobre-mi/index.html": 1}
