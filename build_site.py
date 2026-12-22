"""Genera el sitio estático en dist/ a partir de content/, templates/ y static/.

Antes de escribir nada, revisa que no quede ningún dato por completar: si encuentra
un marcador [DATO: …], se detiene y dice en qué archivo y en qué línea está.
También lee cada certificado de content/certificates/ como Certificate, una dataclass
que dice qué datos lleva (nombre, quién lo emite, fecha y enlace https) y cómo se
revisan, y las páginas en Markdown de content/pages/ como Page, en el orden de
PAGE_SLUGS. En las dos carpetas se salta los archivos que empiezan con «_».
Lo de static/ (letras, estilos, modelos) se copia tal cual a la raíz del sitio:
static/fonts/ queda en /fonts/.
Todas las páginas heredan de templates/base.html. Además de la portada (index.html)
y cada página del portafolio (<slug>/index.html), escribe 404.html, que GitHub Pages
muestra en cualquier dirección del sitio que no existe, y workspace/index.html, la
página del cuarto en 3D, a la que lleva una tecla de la portada. Esa página pide sus
módulos y sus modelos con la huella de su contenido en la dirección (fingerprint_files).
Las direcciones que cambiaron (REDIRECTS) llevan a la nueva: /cuarto/ a /workspace/.
Una página puede llevar imágenes, como la captura de un proyecto: van en el Markdown,
cada una sola en su párrafo, y salen como una ventana chica, con su ancho y su alto. Si
una imagen no está en static/ o no trae su descripción, el sitio no se genera.
La portada y cada página llevan en el <head> la vista previa que muestran Google,
LinkedIn y WhatsApp: la descripción sale de content/descriptions.toml (read_descriptions
la revisa y, si falta una o está mal, el sitio no se genera) y la imagen es la tarjeta
de static/tarjeta.png, que arma build_card.py. No la llevan la 404, /workspace/ ni las
direcciones viejas.
"""

import datetime
import hashlib
import shutil
import sys
import tomllib
from collections.abc import Sequence
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import TYPE_CHECKING, Any, NewType
from urllib.parse import urlsplit

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape
from markdown_it import MarkdownIt
from markdown_it.common.utils import escapeHtml
from markdown_it.renderer import RendererHTML
from markdown_it.token import Token
from markdown_it.utils import EnvType, OptionsDict
from markupsafe import Markup

if TYPE_CHECKING:
    from _typeshed import DataclassInstance

ROOT_DIR = Path(__file__).resolve().parent
CONTENT_DIR = ROOT_DIR / "content"
TEMPLATES_DIR = ROOT_DIR / "templates"
STATIC_DIR = ROOT_DIR / "static"
OUTPUT_DIR = ROOT_DIR / "dist"

# La dirección del sitio, sin «/» al final. Se cambia aquí cuando el sitio tenga su
# propio dominio.
SITE_URL = "https://renzyntax.github.io"

PLACEHOLDER_MARK = "[DATO:"
TEXT_SUFFIXES = {".html", ".md", ".toml"}
# Lo que macOS deja en las carpetas y no debe publicarse.
STATIC_IGNORED = shutil.ignore_patterns(".DS_Store")

# De dónde salen los «import» de Three.js en static/js/room.js, y el módulo que lo abre.
THREE_IMPORTS = {
    "three": "/vendor/three/build/three.module.js",
    "three/addons/": "/vendor/three/addons/",
}
ROOM_SCRIPT = "/js/room.js"
FINGERPRINT_LENGTH = 10
# Lo que se lee de un WebP: ahí termina el tamaño en los tres tipos que existen.
WEBP_HEADER_SIZE = 30

# El orden del menú y de la portada.
PAGE_SLUGS = (
    "sobre-mi",
    "proyectos",
    "certificados",
    "habilidades",
    "eventos",
)
# Las direcciones que cambiaron: la vieja lleva a la nueva.
REDIRECTS = {"cuarto": "/workspace/"}
MONTH_NAMES = (
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)
# Con html=False, el HTML suelto en un Markdown se muestra como texto.
MARKDOWN = MarkdownIt("commonmark", {"html": False})


class MissingDataError(Exception):
    """Queda un dato marcado con [DATO: …] en el contenido o en las plantillas."""


class InvalidCertificateError(Exception):
    """Un certificado de content/certificates/ está incompleto o mal escrito."""


class InvalidPageError(Exception):
    """Una página de content/pages/ está mal escrita."""


class InvalidDescriptionError(Exception):
    """Una descripción de content/descriptions.toml falta o está mal escrita."""


# Un enlace completo que empieza con https:// y lleva el sitio después.
HttpsUrl = NewType("HttpsUrl", str)


@dataclass(frozen=True)
class Certificate:
    """Un certificado de content/certificates/: un archivo TOML por certificado."""

    name: str = field(metadata={"hint": "el nombre del certificado"})
    issuer: str = field(metadata={"hint": "quién lo emite"})
    date: datetime.date = field(metadata={"hint": "la fecha, sin comillas: AAAA-MM-DD"})
    url: HttpsUrl = field(metadata={"hint": "el enlace para comprobarlo, con https://"})


@dataclass(frozen=True)
class Section:
    """Una sección de una página (un «## » del Markdown o un certificado)."""

    title: str
    body: Markup
    certificate: Certificate | None = None


@dataclass(frozen=True)
class Page:
    """Una página del portafolio leída desde content/pages/."""

    slug: str
    title: str
    lead: Markup
    intro: Markup
    sections: tuple[Section, ...]


@dataclass(frozen=True)
class Preview:
    """Lo que muestran Google, LinkedIn y WhatsApp de una página."""

    url: str
    image_url: str
    image_alt: str
    description: str | None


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


def find_field_problems[T: DataclassInstance](
    model: type[T],
    data: dict[str, object],
) -> list[str]:
    """Devuelve un problema por cada campo de model que falta o está mal en data."""
    model_fields = fields(model)
    for model_field in model_fields:
        if model_field.type not in (str, datetime.date, HttpsUrl):
            raise TypeError(
                f"{model.__name__}.{model_field.name}: "
                f"no hay revisión para el tipo {model_field.type!r}"
            )

    problems = []
    for model_field in model_fields:
        name = model_field.name
        hint = model_field.metadata["hint"]
        value = data.get(name)
        if name not in data or (isinstance(value, str) and not value.strip()):
            problems.append(f"falta {name} ({hint})")
        elif model_field.type is str:
            if not isinstance(value, str):
                problems.append(f"{name} debe ser texto entre comillas")
        elif model_field.type is datetime.date:
            # En Python, datetime hereda de date; aquí solo vale una fecha sin hora.
            is_date = isinstance(value, datetime.date)
            is_datetime = isinstance(value, datetime.datetime)
            if not is_date or is_datetime:
                problems.append(f"{name} debe ser una fecha sin comillas: AAAA-MM-DD")
        else:
            try:
                parts = urlsplit(value) if isinstance(value, str) else None
            except ValueError:
                parts = None
            if parts is None or parts.scheme != "https" or not parts.netloc:
                problems.append(
                    f"{name} debe ser un enlace completo que empiece con https://"
                )

    return problems


def read_collection[T: DataclassInstance](
    content_dir: Path,
    folder: str,
    model: type[T],
) -> tuple[list[T], list[str]]:
    """Lee los archivos TOML de content/<folder>/ como model y revisa sus datos."""
    collection_dir = content_dir / folder
    if not collection_dir.is_dir():
        return [], []

    field_names = [model_field.name for model_field in fields(model)]
    items: list[T] = []
    problems: list[str] = []
    for path in sorted(collection_dir.glob("*.toml")):
        if not path.is_file() or path.name.startswith("_"):
            continue
        relative_path = path.relative_to(content_dir.parent)
        try:
            with path.open("rb") as item_file:
                data = tomllib.load(item_file)
        except tomllib.TOMLDecodeError as error:
            problems.append(f"{relative_path}: no se pudo leer: {error}")
            continue

        file_problems = find_field_problems(model, data)
        if file_problems:
            problems.extend(f"{relative_path}: {problem}" for problem in file_problems)
            continue

        values = {name: data[name] for name in field_names}
        items.append(model(**values))

    return items, problems


def _plain_text(token: Token) -> str:
    """Devuelve el texto de un token inline sin formato."""
    if not token.children:
        return ""
    return "".join(child.content for child in token.children)


def _is_heading(token: Token, tag: str) -> bool:
    """Indica si el token abre un título del nivel dado (h1, h2, h3...)."""
    return token.type == "heading_open" and token.tag == tag


def _render_text(
    _renderer: RendererHTML,
    tokens: Sequence[Token],
    index: int,
    _options: OptionsDict,
    _env: EnvType,
) -> str:
    """Escapa un texto; el de un enlace puede partirse después de cada «/»."""
    text = escapeHtml(tokens[index].content)
    if index > 0 and tokens[index - 1].type == "link_open":
        return text.replace("/", "/<wbr/>")
    return text


def _render_image(
    _renderer: RendererHTML,
    tokens: Sequence[Token],
    index: int,
    _options: OptionsDict,
    _env: EnvType,
) -> str:
    """Escribe una imagen debajo de una barra con su rótulo, como las ventanas."""
    image = tokens[index]
    label = escapeHtml(_plain_text(image))
    source = escapeHtml(str(image.attrs["src"]))
    description = escapeHtml(str(image.attrs["title"]))
    size = f'width="{image.attrs["width"]}" height="{image.attrs["height"]}"'
    return (
        '<figcaption class="bar">'
        '<span class="dots" aria-hidden="true"><i></i><i></i><i></i></span>'
        f"<span>{label}</span></figcaption>"
        f'<img src="{source}" alt="{description}" {size}/>'
    )


MARKDOWN.add_render_rule("text", _render_text)
MARKDOWN.add_render_rule("image", _render_image)


def _render_tokens(tokens: list[Token]) -> Markup:
    """Convierte tokens de Markdown en HTML listo para las plantillas."""
    return Markup(MARKDOWN.renderer.render(tokens, MARKDOWN.options, {}))


def _is_after_heading(tokens: list[Token], index: int) -> bool:
    """Indica si el bloque en index va justo después del ## o de un ###."""
    if index == 0:
        return True
    previous = tokens[index - 1]
    return previous.type == "heading_close" and previous.tag == "h3"


def _classify_section_paragraphs(tokens: list[Token]) -> None:
    """Marca con clase meta o tags los párrafos con « · » de una sección."""
    for index, token in enumerate(tokens):
        if token.type != "paragraph_open" or token.level != 0:
            continue
        inline = tokens[index + 1]
        if " · " not in inline.content:
            continue
        if _is_after_heading(tokens, index):
            token.attrSet("class", "meta")
        elif index + 3 == len(tokens):
            token.attrSet("class", "tags")


def read_webp_size(path: Path) -> tuple[int, int] | None:
    """Devuelve el ancho y el alto de un WebP, o None si el archivo no lo es.

    Los lee de la cabecera, que los guarda distinto en cada tipo de WebP.
    """
    with path.open("rb") as image_file:
        header = image_file.read(WEBP_HEADER_SIZE)
    if len(header) < WEBP_HEADER_SIZE:
        return None
    if header[:4] != b"RIFF" or header[8:12] != b"WEBP":
        return None

    kind = header[12:16]
    if kind == b"VP8L":
        # Sin pérdida: dos números de 14 bits seguidos, cada uno menos 1.
        size = int.from_bytes(header[21:25], "little")
        return (size & 0x3FFF) + 1, (size >> 14 & 0x3FFF) + 1
    if kind == b"VP8 ":
        # Con pérdida: dos de 2 bytes; los 2 bits de arriba son de la escala.
        width = int.from_bytes(header[26:28], "little")
        height = int.from_bytes(header[28:30], "little")
        return width & 0x3FFF, height & 0x3FFF
    if kind == b"VP8X":
        # Con transparencia o datos extra: dos de 3 bytes, cada uno menos 1.
        width = int.from_bytes(header[24:27], "little")
        height = int.from_bytes(header[27:30], "little")
        return width + 1, height + 1
    return None


def _read_image_size(image: Token, static_dir: Path) -> tuple[int, int]:
    """Revisa los textos y el archivo de una imagen, y devuelve su ancho y su alto."""
    source = str(image.attrs["src"])
    description = str(image.attrs.get("title", ""))
    if not _plain_text(image).strip() or not description.strip():
        raise InvalidPageError(
            f"la imagen «{source}» necesita un rótulo y una descripción: "
            f'![rótulo]({source} "descripción")'
        )
    if not source.startswith("/"):
        raise InvalidPageError(f"la ruta de la imagen «{source}» debe empezar con «/»")
    path = static_dir / source.lstrip("/")
    if not path.is_file():
        raise InvalidPageError(f"la imagen «{source}» no está en static/")
    size = read_webp_size(path)
    if size is None:
        raise InvalidPageError(f"la imagen «{source}» no es un WebP")
    return size


def _frame_images(tokens: list[Token], static_dir: Path) -> None:
    """Revisa cada imagen, le pone su tamaño y cambia su párrafo por un <figure>."""
    for index, token in enumerate(tokens):
        children = token.children or []
        images = [child for child in children if child.type == "image"]
        if not images:
            continue
        image = images[0]
        opening = tokens[index - 1]
        is_alone = (
            len(children) == 1
            and opening.type == "paragraph_open"
            and opening.level == 0
        )
        if not is_alone:
            raise InvalidPageError(
                f"la imagen «{image.attrs['src']}» debe ir sola en su párrafo"
            )
        image.attrs["width"], image.attrs["height"] = _read_image_size(
            image, static_dir
        )
        closing = tokens[index + 1]
        opening.type, closing.type = "figure_open", "figure_close"
        opening.tag = closing.tag = "figure"
        opening.attrSet("class", "shot")


def parse_page(slug: str, text: str, static_dir: Path = STATIC_DIR) -> Page:
    """Lee una página en Markdown y separa título, lead, introducción y secciones.

    Las imágenes que nombra se buscan en static_dir.
    """
    tokens = MARKDOWN.parse(text)
    if not tokens or not _is_heading(tokens[0], "h1"):
        raise InvalidPageError("la primera línea debe ser el título: «# Título»")

    title = _plain_text(tokens[1])
    if not title.strip():
        raise InvalidPageError("la primera línea debe ser el título: «# Título»")

    _frame_images(tokens, static_dir)
    body_tokens = tokens[3:]
    if any(_is_heading(token, "h1") for token in body_tokens):
        raise InvalidPageError(
            "lleva más de un «# Título»; las secciones van con «## »"
        )
    if not body_tokens:
        raise InvalidPageError("no tiene contenido debajo del título")

    section_starts = [
        index
        for index, token in enumerate(body_tokens)
        if _is_heading(token, "h2") and token.level == 0
    ]
    preamble_end = section_starts[0] if section_starts else len(body_tokens)
    preamble = body_tokens[:preamble_end]

    if preamble and preamble[0].type == "paragraph_open":
        preamble[0].attrSet("class", "lead")
        lead = _render_tokens(preamble[:3])
        intro = _render_tokens(preamble[3:])
    else:
        lead = Markup("")
        intro = _render_tokens(preamble)

    boundaries = [*section_starts, len(body_tokens)]
    sections: list[Section] = []
    for start, end in zip(section_starts, boundaries[1:], strict=True):
        section_title = _plain_text(body_tokens[start + 1])
        section_tokens = body_tokens[start + 3 : end]
        _classify_section_paragraphs(section_tokens)
        sections.append(Section(section_title, _render_tokens(section_tokens)))

    return Page(
        slug=slug,
        title=title,
        lead=lead,
        intro=intro,
        sections=tuple(sections),
    )


def _check_certificates_page(
    relative_path: Path,
    page: Page,
    certificates: list[Certificate],
) -> list[str]:
    """Revisa que certificados.md tenga certificados y cada sección exista en ellos."""
    if not certificates:
        return [f"{relative_path}: no hay ningún certificado en content/certificates/"]
    names = {certificate.name for certificate in certificates}
    suffix = "no tiene su certificado en content/certificates/"
    return [
        f"{relative_path}: «{section.title}» {suffix}"
        for section in page.sections
        if section.title not in names
    ]


def _build_certificates_page(
    certificates: list[Certificate],
    existing: Page | None,
) -> Page:
    """Arma la página de Certificados, del más nuevo al más antiguo."""
    source_sections = existing.sections if existing is not None else ()
    bodies = {section.title: section.body for section in source_sections}
    ordered = sorted(
        certificates,
        key=lambda certificate: certificate.date,
        reverse=True,
    )
    sections = tuple(
        Section(
            title=certificate.name,
            body=bodies.get(certificate.name, Markup("")),
            certificate=certificate,
        )
        for certificate in ordered
    )
    return Page(
        slug="certificados",
        title=existing.title if existing is not None else "Certificados",
        lead=existing.lead if existing is not None else Markup(""),
        intro=existing.intro if existing is not None else Markup(""),
        sections=sections,
    )


def read_pages(
    content_dir: Path,
    certificates: list[Certificate],
    static_dir: Path = STATIC_DIR,
) -> tuple[list[Page], list[str]]:
    """Lee content/pages/*.md en el orden de PAGE_SLUGS y revisa cada página."""
    pages_dir = content_dir / "pages"
    paths: list[Path] = sorted(pages_dir.glob("*.md")) if pages_dir.is_dir() else []

    pages_by_slug: dict[str, Page] = {}
    problems: list[str] = []
    certificates_failed = False

    for path in paths:
        if not path.is_file() or path.name.startswith("_"):
            continue
        relative_path = path.relative_to(content_dir.parent)
        slug = path.stem
        if slug not in PAGE_SLUGS:
            allowed = ", ".join(PAGE_SLUGS)
            problems.append(f"{relative_path}: no es una página del sitio ({allowed})")
            continue

        try:
            page = parse_page(slug, path.read_text(encoding="utf-8"), static_dir)
        except InvalidPageError as error:
            problems.append(f"{relative_path}: {error}")
            if slug == "certificados":
                certificates_failed = True
            continue

        if slug == "certificados":
            certificate_problems = _check_certificates_page(
                relative_path,
                page,
                certificates,
            )
            if certificate_problems:
                problems.extend(certificate_problems)
                certificates_failed = True
                continue

        pages_by_slug[slug] = page

    if certificates and not certificates_failed:
        pages_by_slug["certificados"] = _build_certificates_page(
            certificates,
            pages_by_slug.get("certificados"),
        )

    pages = [pages_by_slug[slug] for slug in PAGE_SLUGS if slug in pages_by_slug]
    return pages, problems


def format_long_date(date: datetime.date) -> str:
    """Devuelve la fecha en español, sin ceros: «12 de julio de 2026»."""
    return f"{date.day} de {MONTH_NAMES[date.month - 1]} de {date.year}"


def load_profile(content_dir: Path) -> dict[str, Any]:
    """Lee los datos de la portada desde content/profile.toml."""
    with (content_dir / "profile.toml").open("rb") as profile_file:
        return tomllib.load(profile_file)


def describe_card(profile: dict[str, Any]) -> str:
    """Devuelve el texto de la tarjeta: «nombre · rol · ciudad»."""
    return f"{profile['name']} · {profile['role']} · {profile['location']}"


def make_environment(templates_dir: Path) -> Environment:
    """Crea el entorno de Jinja2 con el que se arman las plantillas."""
    # autoescape: un «<» o un «&» en los datos se muestra como texto, no como HTML.
    # StrictUndefined: si la plantilla pide un dato que no existe, falla en vez de
    # dejar el espacio en blanco.
    environment = Environment(
        loader=FileSystemLoader(templates_dir),
        autoescape=select_autoescape(),
        undefined=StrictUndefined,
    )
    environment.filters["long_date"] = format_long_date
    return environment


def read_descriptions(
    content_dir: Path, slugs: Sequence[str]
) -> tuple[dict[str, str], list[str]]:
    """Lee content/descriptions.toml y devuelve las descripciones de slugs.

    Devuelve también un problema por cada nombre que no es una página del sitio y
    por cada página de slugs cuya descripción falta o no es texto.
    """
    path = content_dir / "descriptions.toml"
    if not path.is_file():
        return {}, []

    relative_path = path.relative_to(content_dir.parent)
    try:
        with path.open("rb") as descriptions_file:
            data = tomllib.load(descriptions_file)
    except tomllib.TOMLDecodeError as error:
        return {}, [f"{relative_path}: no se pudo leer: {error}"]

    known = ("inicio", *PAGE_SLUGS)
    allowed = ", ".join(known)
    problems = [
        f"{relative_path}: «{name}» no es una página del sitio ({allowed})"
        for name in data
        if name not in known
    ]
    descriptions: dict[str, str] = {}
    for slug in slugs:
        value = data.get(slug)
        if slug not in data or (isinstance(value, str) and not value.strip()):
            problems.append(f"{relative_path}: falta la descripción de «{slug}»")
        elif not isinstance(value, str):
            problems.append(
                f"{relative_path}: la descripción de «{slug}» "
                "debe ser texto entre comillas"
            )
        else:
            descriptions[slug] = value.strip()
    return descriptions, problems


def fingerprint_files(static_dir: Path) -> dict[str, str]:
    """Devuelve cada módulo y cada modelo con la dirección que lleva su huella.

    Por ejemplo, {"/js/room.js": "/js/room.js?v=1a2b3c4d5e"}. La huella sale del
    contenido: si el archivo cambia, su dirección también, y el navegador no puede
    juntar uno viejo de su caché con los nuevos.
    """
    paths = [*static_dir.glob("js/*.js"), *static_dir.glob("models/*.glb")]
    addresses = {}
    for path in sorted(paths):
        address = f"/{path.relative_to(static_dir).as_posix()}"
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        addresses[address] = f"{address}?v={digest[:FINGERPRINT_LENGTH]}"
    return addresses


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

    certificates, certificate_problems = read_collection(
        content_dir, "certificates", Certificate
    )
    if certificate_problems:
        raise InvalidCertificateError(
            "El sitio no se generó: hay certificados incompletos o mal escritos.\n"
            + "\n".join(certificate_problems)
        )

    pages, page_problems = read_pages(content_dir, certificates, static_dir)
    if page_problems:
        raise InvalidPageError(
            "El sitio no se generó: hay páginas mal escritas.\n"
            + "\n".join(page_problems)
        )

    descriptions, description_problems = read_descriptions(
        content_dir, ["inicio", *(page.slug for page in pages)]
    )
    if description_problems:
        raise InvalidDescriptionError(
            "El sitio no se generó: hay descripciones que faltan o están mal "
            "escritas.\n" + "\n".join(description_problems)
        )

    environment = make_environment(templates_dir)
    profile = load_profile(content_dir)
    image_url = f"{SITE_URL}/tarjeta.png"
    image_alt = describe_card(profile)
    home_preview = Preview(
        url=f"{SITE_URL}/",
        image_url=image_url,
        image_alt=image_alt,
        description=descriptions.get("inicio"),
    )
    home_page = environment.get_template("index.html").render(
        profile=profile, pages=pages, preview=home_preview
    )
    not_found_page = environment.get_template("404.html").render(profile=profile)
    room_files = fingerprint_files(static_dir)
    room_page = environment.get_template("workspace.html").render(
        profile=profile,
        import_map={"imports": THREE_IMPORTS | room_files},
        room_script=room_files.get(ROOM_SCRIPT, ROOM_SCRIPT),
    )
    redirect_template = environment.get_template("redirect.html")
    redirect_pages = {
        slug: redirect_template.render(profile=profile, target=target)
        for slug, target in REDIRECTS.items()
    }
    rendered_pages: dict[str, str] = {}
    for page in pages:
        template = environment.select_template([f"{page.slug}.html", "page.html"])
        page_preview = Preview(
            url=f"{SITE_URL}/{page.slug}/",
            image_url=image_url,
            image_alt=image_alt,
            description=descriptions.get(page.slug),
        )
        rendered_pages[page.slug] = template.render(
            profile=profile, pages=pages, page=page, preview=page_preview
        )

    # Se borra lo generado antes para que no se publique una página que ya no existe.
    if output_dir.exists():
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True)
    # Primero static/ y después las páginas: si un archivo de static/ se llamara igual
    # que una página, queda la página.
    shutil.copytree(static_dir, output_dir, ignore=STATIC_IGNORED, dirs_exist_ok=True)
    (output_dir / "index.html").write_text(home_page, encoding="utf-8")
    (output_dir / "404.html").write_text(not_found_page, encoding="utf-8")
    room_dir = output_dir / "workspace"
    room_dir.mkdir(parents=True, exist_ok=True)
    (room_dir / "index.html").write_text(room_page, encoding="utf-8")
    for slug, html in (rendered_pages | redirect_pages).items():
        page_dir = output_dir / slug
        page_dir.mkdir(parents=True, exist_ok=True)
        (page_dir / "index.html").write_text(html, encoding="utf-8")


def main() -> int:
    """Genera el sitio; devuelve 1 si faltan datos o hay algo mal escrito.

    Lo mal escrito puede ser un certificado, una página o una descripción.
    """
    try:
        build_site(CONTENT_DIR, TEMPLATES_DIR, STATIC_DIR, OUTPUT_DIR)
    except (
        MissingDataError,
        InvalidCertificateError,
        InvalidPageError,
        InvalidDescriptionError,
    ) as error:
        print(error, file=sys.stderr)
        return 1
    print(f"Sitio generado en {OUTPUT_DIR.relative_to(ROOT_DIR)}/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
