"""Pruebas del avatar en cubitos: build_scene.build_avatar() y su avatar.glb.

Comprueban lo que pide la especificación del 2026-12-17: el avatar es un solo nodo,
sentado en la silla con los pies en el piso y las manos sobre el teclado, sin meterse
en ningún mueble; lleva solo las caras que mira la cámara, sin vértices repetidos, y
el archivo pesa poco y sale idéntico cada vez que se arma.
"""

import gzip

import numpy as np
import pygltflib
import pytest
from test_room import get_triangles, get_world_box, read_accessor, to_room_cm

import build_scene
from scene import room

# Dónde queda el avatar en el cuarto, en cm (especificación del 2026-12-17): las suelas
# en el piso, la coronilla a unos 87 cm del asiento (que está en y = 48) y el cuerpo
# en el espacio de la silla, entre el teclado y el respaldo.
HEAD_TOP_Y = (133, 137)
AVATAR_X = (86, 138)
AVATAR_Z = (46, 129)

# Las manos, sobre el teclado (x de 92 a 128 y z de 44 a 59, con las teclas en
# y = 79), una a cada lado de su medio. El avatar mira a -z: su derecha es +x.
KEYBOARD_X = (92, 128)
KEYBOARD_Z = (44, 59)
HANDS_Y = (79, 85)
KEYBOARD_MIDDLE_X = 110

MAX_GZIP_BYTES = 350 * 1024
TOLERANCE_CM = 0.01


@pytest.fixture(scope="module", name="avatar_path")
def build_avatar_once(tmp_path_factory):
    """Arma el avatar una sola vez para todas las pruebas."""
    path = tmp_path_factory.mktemp("avatar") / "avatar.glb"
    build_scene.build_avatar(path)
    return path


@pytest.fixture(scope="module", name="glb")
def load_avatar(avatar_path):
    """El avatar.glb leído con pygltflib."""
    return pygltflib.GLTF2().load(str(avatar_path))


@pytest.fixture(scope="module", name="node")
def get_avatar_node(glb):
    """El nodo del avatar, el único del archivo."""
    return glb.nodes[0]


@pytest.fixture(scope="module", name="vertices")
def get_vertices(glb, node):
    """Los vértices del avatar en el cuarto, en cm: (n, 3)."""
    primitive = glb.meshes[node.mesh].primitives[0]
    positions = read_accessor(glb, primitive.attributes.POSITION).astype(np.float64)
    return to_room_cm(node, positions)


def is_between(values, limits):
    """Si cada valor cae entre los dos límites, con la tolerancia de las pruebas."""
    low, high = limits
    return (values >= low - TOLERANCE_CM) & (values <= high + TOLERANCE_CM)


def test_avatar_is_one_node(glb):
    """El avatar.glb trae un solo nodo, llamado avatar, con su malla.

    Va aparte del cuarto: cuarto.glb no cambia, y en la Fase 6 el avatar se mueve.
    """
    assert [node.name for node in glb.nodes] == ["avatar"]
    assert glb.nodes[0].mesh is not None


def test_avatar_sits_with_feet_on_the_floor(glb, node):
    """Las suelas tocan el piso y la coronilla queda a unos 87 cm del asiento.

    A lo ancho y a lo largo, el cuerpo no se sale del espacio de la silla, entre el
    teclado y el respaldo.
    """
    low, high = get_world_box(glb, node)
    assert low[1] == pytest.approx(0, abs=TOLERANCE_CM)
    assert is_between(high[1], HEAD_TOP_Y), f"la coronilla queda en y = {high[1]:.2f}"
    for axis, limits in ((0, AVATAR_X), (2, AVATAR_Z)):
        assert is_between(low[axis], limits), f"eje {axis}: mínimo {low[axis]:.2f}"
        assert is_between(high[axis], limits), f"eje {axis}: máximo {high[axis]:.2f}"


def test_avatar_does_not_go_into_the_room(vertices):
    """Ningún vértice del avatar queda dentro de un mueble, de una pared o de Stella.

    Tocar sí vale: se sienta en el asiento y apoya los dedos en las teclas.
    """
    distances = room.scene_distance(vertices)
    inside = distances < -TOLERANCE_CM
    worst = np.argmin(distances)
    assert not inside.any(), (
        f"{np.count_nonzero(inside)} vértices adentro; el más hundido, en "
        f"{vertices[worst].round(2)}, a {distances[worst]:.2f} cm"
    )


def test_hands_rest_on_the_keyboard(vertices):
    """Hay una mano sobre el teclado a cada lado de su medio (x = 110)."""
    x, y, z = vertices.T
    on_keys = (
        is_between(x, KEYBOARD_X) & is_between(z, KEYBOARD_Z) & is_between(y, HANDS_Y)
    )
    assert (on_keys & (x < KEYBOARD_MIDDLE_X)).any(), "falta la mano izquierda"
    assert (on_keys & (x > KEYBOARD_MIDDLE_X)).any(), "falta la mano derecha"


def test_avatar_shows_only_what_the_camera_sees(glb, node):
    """El avatar lleva solo caras que miran a +X, +Y o +Z, como los muebles.

    La cámara lo ve siempre desde arriba, de espaldas y por su derecha: las caras que
    miran a -X, -Y o -Z nunca se ven y solo harían pesar el archivo. En la Fase 6, las
    partes que se mueven llevarán todas sus caras.
    """
    corners = get_triangles(glb, node)
    normals = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    normals /= np.linalg.norm(normals, axis=1, keepdims=True)
    facing = np.isclose(normals, 1.0, atol=1e-4).any(axis=1)
    assert facing.all(), f"{np.count_nonzero(~facing)} caras de espaldas"


def test_vertices_are_not_repeated(glb, node):
    """Dos vértices con la misma posición y el mismo color son uno."""
    primitive = glb.meshes[node.mesh].primitives[0]
    positions = read_accessor(glb, primitive.attributes.POSITION)
    colors = read_accessor(glb, primitive.attributes.COLOR_0)
    rows = np.hstack([positions.view(np.uint32), colors.astype(np.uint32)])
    assert len(np.unique(rows, axis=0)) == len(rows)


def test_avatar_is_light_enough(avatar_path):
    """El avatar no pasa de 350 KB con gzip.

    La primera visita al cuarto no puede pasar de 1.5 MB comprimida (PLAN.md,
    «Topes»). Sin los 472 KB del cuarto, unos 175 KB de Three.js (estimado) y los
    62 KB de las letras, quedan unos 800 KB; con 350 KB queda espacio para la Fase 6.
    """
    compressed = gzip.compress(avatar_path.read_bytes(), compresslevel=6)
    assert len(compressed) <= MAX_GZIP_BYTES, f"{len(compressed) / 1024:.0f} KB"


def test_avatar_build_is_repeatable(avatar_path, tmp_path):
    """Armar el avatar dos veces da el mismo archivo, byte a byte."""
    again = tmp_path / "otra-vez.glb"
    build_scene.build_avatar(again)
    assert again.read_bytes() == avatar_path.read_bytes()
