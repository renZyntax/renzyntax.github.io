"""Pruebas de la página /workspace/, que muestra el cuarto en 3D con Three.js.

Comprueban lo que pide la especificación del 2026-12-17: build_site.py escribe
dist/workspace/index.html con el mismo perfil que la portada; la portada lleva a
ella con una sola tecla, pero no entra en los buscadores; pide Three.js con un mapa
de importación que apunta a archivos publicados y, desde el 2026-12-21, cada módulo
y cada modelo con la huella de su contenido en la dirección, para que el navegador
no junte uno viejo de su caché con los nuevos; el botón del fondo empieza oculto, el
lienzo lleva su descripción y el estado de carga se anuncia; si un archivo no baja o
no hay JavaScript, la página lo dice; los modelos traen las piezas que la página
ilumina, y la luz de la lámpara apunta al mismo punto que en scene/room.py.

El script que elige el fondo y las funciones de static/js/room-view.js se prueban con
Node, en tests/room-page.test.mjs; lo que se mueve, en tests/room-motion.test.mjs. Que
ese script vaya en el <head> y antes de los estilos se revisa aquí, en la página
generada, porque el <head> lo arma templates/base.html.
"""

import hashlib
import json
import re
import shutil
from html.parser import HTMLParser
from pathlib import Path

import pygltflib
import pytest
from test_stella import JOINTS as STELLA_JOINTS

from build_site import (
    CONTENT_DIR,
    STATIC_DIR,
    TEMPLATES_DIR,
    build_site,
    load_profile,
)
from scene.room import LAMP_TARGET

ROOM_PAGE = Path("workspace") / "index.html"

# Three.js 0.187.0, copiado de npm a static/vendor/three/ y minificado con esbuild,
# archivo por archivo y con los mismos nombres.
THREE_IMPORTS = {
    "three": "/vendor/three/build/three.module.js",
    "three/addons/": "/vendor/three/addons/",
}
THREE_FILES = (
    "build/three.module.js",
    "build/three.core.js",
    "addons/loaders/GLTFLoader.js",
    "addons/utils/BufferGeometryUtils.js",
    "addons/utils/SkeletonUtils.js",
    "addons/environments/RoomEnvironment.js",
    "LICENSE",
)

# Las piezas de cuarto.glb que la página cambia (el foco, la pantalla y el vidrio) y la
# taza, de donde sale el vapor.
ROOM_PIECES = {"lamp_bulb", "monitor_screen", "window_glass", "mug"}
MODELS = ("cuarto", "avatar", "stella")
AVATAR_PARTS = {
    "body",
    "head",
    "left_arm",
    "left_forearm",
    "left_hand",
    "right_arm",
    "right_forearm",
    "right_hand",
}

CANVAS_LABEL = (
    "Mi workspace en cubitos: estoy de espaldas, programando en mi Mac, y mi gata "
    "Stella anda por ahí."
)
LOADING_TEXT = "Cargando mi workspace…"
FAILURE_TEXT = "No se pudo cargar mi workspace. Vuelve a intentarlo en un momento."
NO_SCRIPT_TEXT = "Para ver el diorama 3D de mi workspace, activa JavaScript."

# Cada href o src de la página.
HTML_URL = re.compile(r'(?:href|src)="([^"]*)"')
NOSCRIPT_BLOCK = re.compile(r"<noscript>(.*?)</noscript>", re.DOTALL)
# Un <script> sin atributos: el que elige el fondo antes de pintar.
PLAIN_SCRIPT = re.compile(r"<script>(.*?)</script>", re.DOTALL)
IMPORT_MAP_BLOCK = re.compile(r'<script type="importmap">(.*?)</script>', re.DOTALL)
HIDE_STATUS_STYLE = re.compile(
    r"\s*<style>\s*#room-status\s*\{\s*display:\s*none;?\s*\}\s*</style>\s*"
)
STATUS_TEXT = re.compile(r'<p\b[^>]*\bid="room-status"[^>]*>([^<]*)</p>')
# Lo que un módulo del sitio importa de otro: import … from "./room-arm.js".
LOCAL_IMPORT = re.compile(r'from "\./([\w-]+\.js)"')
LAMP_TARGET_LINE = re.compile(r"^const LAMP_TARGET = \[([^\]]*)\];", re.MULTILINE)

TEST_PROFILE = """\
name = "Nombre <b>de prueba</b>"
role = "Rol de prueba"
location = "Ciudad de prueba"

[[links]]
label = "GitHub"
url = "https://github.com/ejemplo"
"""


class StartTagCollector(HTMLParser):
    """Junta, en orden, cada etiqueta de apertura de la página con sus atributos."""

    def __init__(self) -> None:
        super().__init__()
        self.start_tags: list[tuple[str, dict[str, str | None]]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.start_tags.append((tag, dict(attrs)))


def get_start_tags(html: str) -> list[tuple[str, dict[str, str | None]]]:
    """Devuelve las etiquetas de apertura con sus atributos, en orden."""
    collector = StartTagCollector()
    collector.feed(html)
    collector.close()
    return collector.start_tags


def get_element(html: str, element_id: str) -> tuple[str, dict[str, str | None]]:
    """Devuelve la etiqueta y los atributos del único elemento con ese id."""
    matches = [
        (tag, attrs)
        for tag, attrs in get_start_tags(html)
        if attrs.get("id") == element_id
    ]
    assert len(matches) == 1, f"debe haber un solo elemento con id «{element_id}»"
    return matches[0]


def get_import_map(html: str) -> dict[str, str]:
    """Devuelve lo que dice el único mapa de importación de la página."""
    blocks = IMPORT_MAP_BLOCK.findall(html)
    assert len(blocks) == 1, "debe haber un solo mapa de importación"
    return json.loads(blocks[0])["imports"]


def find_room_files() -> set[str]:
    """Devuelve los módulos a los que se llega desde room.js y los modelos."""
    pending = ["room.js"]
    modules = set()
    while pending:
        name = pending.pop()
        if name not in modules:
            modules.add(name)
            source = (STATIC_DIR / "js" / name).read_text(encoding="utf-8")
            pending += LOCAL_IMPORT.findall(source)
    models = {path.name for path in (STATIC_DIR / "models").glob("*.glb")}
    return {f"/js/{name}" for name in modules} | {f"/models/{name}" for name in models}


def add_fingerprint(address: str, static_dir: Path = STATIC_DIR) -> str:
    """Devuelve la dirección de un archivo con la huella de su contenido."""
    content = (static_dir / address.lstrip("/")).read_bytes()
    return f"{address}?v={hashlib.sha256(content).hexdigest()[:10]}"


def get_node_names(path: Path) -> set[str]:
    """Devuelve los nombres de los nodos de un .glb."""
    gltf = pygltflib.GLTF2().load(str(path))
    return {node.name for node in gltf.nodes}


@pytest.fixture(scope="module")
def site_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Genera una vez el sitio con el contenido real y devuelve su carpeta."""
    output_dir = tmp_path_factory.mktemp("sitio") / "dist"
    build_site(CONTENT_DIR, TEMPLATES_DIR, STATIC_DIR, output_dir)
    return output_dir


@pytest.fixture(scope="module")
def room_html(site_dir: Path) -> str:
    """El HTML de /workspace/ en el sitio generado."""
    return (site_dir / ROOM_PAGE).read_text(encoding="utf-8")


def test_build_writes_room_page(site_dir):
    """El build deja /workspace/ junto a la portada y la 404."""
    assert (site_dir / ROOM_PAGE).is_file()
    assert (site_dir / "index.html").is_file()
    assert (site_dir / "404.html").is_file()


def test_room_page_says_whose_room(room_html):
    """La página va en español, con el título y el nombre del perfil."""
    name = load_profile(CONTENT_DIR)["name"]

    assert '<html lang="es">' in room_html
    assert f"<title>Mi workspace · {name}</title>" in room_html
    assert re.findall(r"<h1[^>]*>(.*?)</h1>", room_html, re.DOTALL) == [name]


def test_room_page_stays_out_of_search(room_html):
    """No la guardan los buscadores: su dirección va a llevar a la portada."""
    assert '<meta name="robots" content="noindex">' in room_html


def test_home_page_leads_to_the_room(site_dir):
    """La portada lleva al cuarto con una sola tecla, que dice qué se abre."""
    home_html = (site_dir / "index.html").read_text(encoding="utf-8")

    keys = re.findall(r'<a [^>]*href="(/workspace[^"]*)"[^>]*>(.*?)</a>', home_html)
    assert keys == [("/workspace/", "Diorama 3D de mi workspace")]


def test_room_page_links_only_home(room_html):
    """El único enlace de la página es la tecla que lleva a la portada."""
    anchors = [attrs for tag, attrs in get_start_tags(room_html) if tag == "a"]

    assert anchors == [{"class": "key", "href": "/"}]
    assert re.search(r'<a [^>]*href="/"[^>]*>Portada</a>', room_html)


def test_room_page_asks_its_files_from_root(room_html, site_dir):
    """Pide el ícono, las letras y site.css como la 404, y luego room.css y room.js."""
    not_found_html = (site_dir / "404.html").read_text(encoding="utf-8")
    not_found_links = [
        attrs for tag, attrs in get_start_tags(not_found_html) if tag == "link"
    ]
    start_tags = get_start_tags(room_html)
    links = [attrs for tag, attrs in start_tags if tag == "link"]
    [module] = [
        attrs for tag, attrs in start_tags if tag == "script" and "src" in attrs
    ]

    for link in not_found_links:
        assert link in links, f"falta {link} de la 404"
    assert len(links) == len(not_found_links) + 1
    stylesheets = [
        link.get("href") for link in links if link.get("rel") == "stylesheet"
    ]
    assert stylesheets == ["/css/site.css", "/css/room.css"]
    # Lo que hace su onerror se prueba con Node, en tests/room-page.test.mjs.
    assert module.pop("onerror", None), "falta el aviso si un módulo no baja"
    assert module == {"type": "module", "src": add_fingerprint("/js/room.js")}
    for url in HTML_URL.findall(room_html):
        assert url.startswith("/"), f"{url} no empieza en «/»"
        assert not url.startswith("//"), f"{url} apunta a otro sitio"


def test_import_map_points_to_published_three(room_html, site_dir):
    """El mapa de importación va antes del módulo y sus rutas existen en el sitio."""
    import_map = get_import_map(room_html)
    assert {name: import_map.get(name) for name in THREE_IMPORTS} == THREE_IMPORTS

    script_types = [
        attrs.get("type") for tag, attrs in get_start_tags(room_html) if tag == "script"
    ]
    assert "module" in script_types, "falta el módulo /js/room.js"
    assert script_types.index("importmap") < script_types.index("module")

    for url in import_map.values():
        path = site_dir / url.partition("?")[0].lstrip("/")
        assert path.exists(), f"{url} no existe en el sitio"
    for relative_path in THREE_FILES:
        path = site_dir / "vendor" / "three" / relative_path
        assert path.is_file(), f"falta vendor/three/{relative_path} en el sitio"


def test_every_room_file_carries_its_fingerprint(room_html):
    """Cada módulo al que llega room.js y cada modelo se pide con su huella.

    Si faltara uno, el navegador podría sacar de su caché el viejo y juntarlo con los
    nuevos: con un avatar.glb viejo, la página se quedaba en «Cargando mi workspace…».
    """
    import_map = get_import_map(room_html)
    room_files = find_room_files()

    assert {"/js/room-arm.js", "/js/room-stella-moves.js"} <= room_files
    assert {f"/models/{name}.glb" for name in MODELS} <= room_files
    for address in sorted(room_files):
        assert import_map.get(address) == add_fingerprint(address)


def test_changing_a_file_changes_only_its_address(tmp_path, room_html):
    """Otro contenido es otra dirección, y lo que no cambió se queda con la suya."""
    static_dir = tmp_path / "static"
    for folder in ("img", "js", "models"):
        shutil.copytree(STATIC_DIR / folder, static_dir / folder)
    with (static_dir / "models" / "avatar.glb").open("ab") as model:
        model.write(b"otro")

    build_site(CONTENT_DIR, TEMPLATES_DIR, static_dir, tmp_path / "dist")

    html = (tmp_path / "dist" / ROOM_PAGE).read_text(encoding="utf-8")
    before, after = get_import_map(room_html), get_import_map(html)
    changed = {address for address in before if before[address] != after[address]}
    assert changed == {"/models/avatar.glb"}
    assert after["/models/avatar.glb"] == add_fingerprint(
        "/models/avatar.glb", static_dir
    )


def test_room_page_controls_start_ready(room_html):
    """El botón del fondo empieza oculto; el lienzo y el estado se describen solos."""
    tag, button = get_element(room_html, "theme-toggle")
    assert tag == "button"
    assert button.get("type") == "button"
    assert "hidden" in button

    tag, canvas = get_element(room_html, "room")
    assert tag == "canvas"
    assert canvas.get("role") == "img"
    assert canvas.get("aria-label") == CANVAS_LABEL

    tag, status = get_element(room_html, "room-status")
    assert tag == "p"
    assert status.get("role") == "status"
    assert status.get("data-failure") == FAILURE_TEXT
    assert [text.strip() for text in STATUS_TEXT.findall(room_html)] == [LOADING_TEXT]


def test_failure_text_is_written_once(room_html):
    """El aviso está solo en la página: room.js y el onerror lo leen de ahí."""
    assert room_html.count(FAILURE_TEXT) == 1
    for path in (STATIC_DIR / "js").glob("*.js"):
        assert FAILURE_TEXT not in path.read_text(encoding="utf-8"), path.name


def test_theme_script_runs_before_styles(room_html):
    """Un solo script sin atributos, el del fondo, en el <head> y antes de los estilos.

    Así el fondo se elige antes de pintar. Se revisa en la página generada porque el
    <head> lo arma templates/base.html; el script mismo se prueba con Node.
    """
    scripts = list(PLAIN_SCRIPT.finditer(room_html))
    head_end = room_html.index("</head>")
    styles_start = room_html.index('rel="stylesheet"')

    assert len(scripts) == 1, "debe haber un solo <script> sin atributos"
    assert scripts[0].start() < head_end, "el script debe ir en <head>"
    assert scripts[0].start() < styles_start, "el script debe ir antes de los estilos"


def test_room_page_explains_itself_without_javascript(room_html):
    """Sin JavaScript se oculta el estado de carga y la página dice qué falta."""
    blocks = list(NOSCRIPT_BLOCK.finditer(room_html))
    assert len(blocks) == 2, "debe haber dos <noscript>"
    hide_status, message = blocks

    assert hide_status.end() < room_html.index("</head>")
    assert HIDE_STATUS_STYLE.fullmatch(hide_status.group(1))
    assert room_html.index("<main") < message.start() < room_html.index("</main>")
    assert NO_SCRIPT_TEXT in message.group(1)
    for block in blocks:
        assert not re.search(r"<a\b", block.group(1)), "un <noscript> lleva un enlace"


def test_models_bring_the_pieces_the_page_uses(site_dir):
    """cuarto.glb trae las piezas que la página cambia; los otros dos, todas las suyas.

    Stella no va en cuarto.glb: se vería dos veces, una quieta y otra caminando.
    """
    room_nodes = get_node_names(site_dir / "models" / "cuarto.glb")

    assert room_nodes >= ROOM_PIECES, f"faltan {sorted(ROOM_PIECES - room_nodes)}"
    assert "stella" not in room_nodes
    assert get_node_names(site_dir / "models" / "avatar.glb") == AVATAR_PARTS
    assert get_node_names(site_dir / "models" / "stella.glb") == set(STELLA_JOINTS)


def test_lamp_light_aims_where_the_scene_says():
    """La luz de la lámpara apunta al LAMP_TARGET de scene/room.py, en metros."""
    source = (STATIC_DIR / "js" / "room.js").read_text(encoding="utf-8")
    lines = LAMP_TARGET_LINE.findall(source)

    assert len(lines) == 1, "room.js debe tener «const LAMP_TARGET = [x, y, z];»"
    values = [float(value) for value in lines[0].split(",")]
    assert values == pytest.approx([value / 100 for value in LAMP_TARGET])


def test_room_page_escapes_html(tmp_path):
    """Un «<» en el nombre se muestra como texto también en /workspace/."""
    content_dir = tmp_path / "content"
    content_dir.mkdir()
    (content_dir / "profile.toml").write_text(TEST_PROFILE, encoding="utf-8")
    output_dir = tmp_path / "dist"

    build_site(content_dir, TEMPLATES_DIR, STATIC_DIR, output_dir)

    html = (output_dir / ROOM_PAGE).read_text(encoding="utf-8")
    assert "Nombre &lt;b&gt;de prueba&lt;/b&gt;" in html
    assert "<b>de prueba</b>" not in html
