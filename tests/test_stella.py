"""Pruebas de Stella partida en piezas: build_scene.build_stella() y su stella.glb.

Comprueban lo que pide el diseño del movimiento (2026-12-21): Stella viene en 25 piezas,
con su tamaño del cuarto y cada una con su origen en su articulación; sentada, las suyas
muestran las mismas caras que la figura entera; los ojos y los párpados son las mismas
caras con otro color; los huesos van cerrados, porque ella camina y se da la vuelta, y
donde se juntan se meten uno en el otro; no hay vértices repetidos, y el archivo pesa
poco y sale idéntico cada vez que se arma.
"""

import gzip
import itertools

import numpy as np
import pygltflib
import pytest
from test_room import get_triangles, get_world_box, read_accessor, to_room_cm
from test_scene import is_filled

import build_scene
from scene import stella, voxels

# En el cuarto va 1.5 veces más grande que en la vida real: así se le ve la cara.
ROOM_SCALE = 1.5

# Cada pieza y la articulación alrededor de la que gira, en cm de ella: mira a +Z, con
# el piso en y = 0. Sentada, todo gira en el cuello, menos la pata que se lame.
SIT_NECK = (0, 19.4, 3.8)
SITTING = {
    "sit_body": SIT_NECK,
    "sit_leg": (2, 12.4, 3.8),
    "head": SIT_NECK,
    "eyes": SIT_NECK,
}
LIDS = {"lids_half": SIT_NECK, "lids": SIT_NECK}
# Los huesos vienen en línea: el espinazo a lo largo de +Z, las patas rectas hacia abajo
# y la cola estirada hacia atrás. Quien los dobla es la página.
WRIST = (2, 1.2, 5.6)
BONES = {
    "pelvis": (0, 12.4, -6),
    "belly": (0, 12.4, -6),
    "chest": (0, 12.4, 5),
    "neck": (0, 13.8, 7.4),
    "front_upper": (2, 12, 5.6),
    "front_lower": (2, 7.2, 5.6),
    "paw": WRIST,
    "hind_upper": (1.9, 11.6, -6.6),
    "hind_lower": (1.9, 6.2, -6.6),
    "hind_foot": (1.9, 0.6, -6.6),
    **{f"tail_{i + 1}": (0, 13.6, -9.4 - 2.7 * i) for i in range(7)},
}
SMALL_PARTS = {"tongue": SIT_NECK, "claws": WRIST}
JOINTS = SITTING | LIDS | BONES | SMALL_PARTS

# Los huesos que se tocan, del cuerpo hacia las puntas.
CHAINS = (
    ("pelvis", "belly", "chest", "neck"),
    ("chest", "front_upper", "front_lower", "paw"),
    ("pelvis", "hind_upper", "hind_lower", "hind_foot"),
    ("pelvis", *(f"tail_{i + 1}" for i in range(7))),
)

MAX_GZIP_BYTES = 350 * 1024
TOLERANCE_CM = 0.01


@pytest.fixture(scope="module", name="stella_path")
def build_stella_once(tmp_path_factory):
    """Arma a Stella una sola vez para todas las pruebas."""
    path = tmp_path_factory.mktemp("stella") / "stella.glb"
    build_scene.build_stella(path)
    return path


@pytest.fixture(scope="module", name="glb")
def load_stella(stella_path):
    """El stella.glb leído con pygltflib."""
    return pygltflib.GLTF2().load(str(stella_path))


@pytest.fixture(scope="module", name="nodes")
def get_stella_nodes(glb):
    """Las piezas de Stella por su nombre."""
    return {node.name: node for node in glb.nodes}


@pytest.fixture(scope="module", name="whole")
def load_whole_stella(tmp_path_factory):
    """La figura entera, sentada, como sale en la muestra de build_scene.py."""
    path = tmp_path_factory.mktemp("entera") / "stella-voxels.glb"
    build_scene.build_voxel_stella(path)
    return pygltflib.GLTF2().load(str(path))


def read_painted_triangles(glb, node, scale=1.0):
    """Las esquinas de cada triángulo, en centésimas de cm de ella, y sus colores."""
    primitive = glb.meshes[node.mesh].primitives[0]
    positions = read_accessor(glb, primitive.attributes.POSITION).astype(np.float64)
    corners = np.round(to_room_cm(node, positions) / scale * 100)
    colors = read_accessor(glb, primitive.attributes.COLOR_0)
    triangles = read_accessor(glb, primitive.indices).reshape(-1, 3)
    return np.hstack([corners, colors]).astype(int)[triangles]


def get_keys(painted):
    """Una clave por triángulo, la misma aunque empiece por otra de sus esquinas."""
    return [tuple(sorted(map(tuple, triangle))) for triangle in painted.tolist()]


def test_stella_comes_in_parts(nodes):
    """Trae sus 25 piezas, ya con su tamaño del cuarto y el origen en su articulación.

    De la distancia entre dos articulaciones saca la página el largo de cada hueso.
    """
    assert set(nodes) == set(JOINTS)
    assert len(nodes) == 25
    for name, joint in JOINTS.items():
        assert nodes[name].mesh is not None, name
        np.testing.assert_allclose(nodes[name].scale, [ROOM_SCALE] * 3, err_msg=name)
        np.testing.assert_allclose(
            np.array(nodes[name].translation) * 100 / ROOM_SCALE,
            joint,
            atol=TOLERANCE_CM,
            err_msg=name,
        )


def test_sitting_parts_look_like_the_whole_stella(glb, nodes, whole):
    """Sentada, sus cuatro piezas muestran la figura entera, con sus colores.

    Así la reconoció alguien que la conoce. Lo que traen de más, en los cortes, queda
    dentro de la figura: solo asoma cuando mueve la cabeza o la pata.
    """
    model = build_scene.make_voxel_stella()
    size = build_scene.VOXEL_SIZE_CM
    grid = voxels.voxelize(model.distance, stella.BOUNDS, size)
    missing = set(get_keys(read_painted_triangles(whole, whole.nodes[0])))
    expected = frozenset(missing)

    for name in SITTING:
        painted = read_painted_triangles(glb, nodes[name], ROOM_SCALE)
        keys = get_keys(painted)
        missing -= set(keys)

        corners = painted[[key not in expected for key in keys]][..., :3] / 100
        normals = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
        normals /= np.linalg.norm(normals, axis=1, keepdims=True)
        in_front = corners.mean(axis=1) + normals * size / 2
        assert is_filled(grid, in_front).all(), f"{name} asoma quieta"

    assert not missing, f"faltan {len(missing)} de {len(expected)} triángulos"


def test_eyes_and_lids_are_the_same_faces(glb, nodes):
    """Los ojos, a medio cerrar y cerrados son las mismas caras con otro color.

    La página muestra una sola de las tres: juntas parpadearían una contra otra.
    """
    eyes = [
        read_painted_triangles(glb, nodes[name], ROOM_SCALE)
        for name in ("eyes", "lids_half", "lids")
    ]
    for first, second in itertools.combinations(eyes, 2):
        faces = [
            np.unique(part[..., :3].reshape(-1, 3), axis=0) for part in (first, second)
        ]
        np.testing.assert_array_equal(*faces)
        assert not np.array_equal(first, second), "se ven iguales"


def test_moving_parts_are_closed(glb, nodes):
    """Los huesos, la lengua y las uñas llevan todas sus caras.

    En una figura cerrada, lo que mira a un lado mide igual que lo que mira al otro.
    """
    for name in BONES | SMALL_PARTS:
        corners = get_triangles(glb, nodes[name])
        normals = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
        np.testing.assert_allclose(normals.sum(axis=0), 0, atol=0.01, err_msg=name)


def test_bones_meet_at_their_joints(glb, nodes):
    """Dos huesos vecinos se meten uno en el otro: al doblarse no queda un hueco."""
    boxes = {name: get_world_box(glb, nodes[name]) for name in BONES}
    for chain in CHAINS:
        for parent, child in itertools.pairwise(chain):
            low = np.maximum(boxes[parent][0], boxes[child][0])
            high = np.minimum(boxes[parent][1], boxes[child][1])
            shared = high - low
            assert (shared > 0.8).all(), f"{child} apenas toca a {parent}: {shared} cm"


def test_vertices_are_not_repeated(glb):
    """En cada pieza, dos vértices con la misma posición y el mismo color son uno."""
    for node in glb.nodes:
        primitive = glb.meshes[node.mesh].primitives[0]
        positions = read_accessor(glb, primitive.attributes.POSITION)
        colors = read_accessor(glb, primitive.attributes.COLOR_0)
        rows = np.hstack([positions.view(np.uint32), colors.astype(np.uint32)])
        assert len(np.unique(rows, axis=0)) == len(rows), node.name


def test_stella_is_light_enough(stella_path):
    """Stella no pasa de 350 KB con gzip.

    La primera visita al cuarto no puede pasar de 1.5 MB comprimida (PLAN.md, «Topes»),
    y ahí entran también el cuarto, el avatar, Three.js y las letras.
    """
    compressed = gzip.compress(stella_path.read_bytes(), compresslevel=6)
    assert len(compressed) <= MAX_GZIP_BYTES, f"{len(compressed) / 1024:.0f} KB"


def test_stella_build_is_repeatable(stella_path, tmp_path):
    """Armar a Stella dos veces da el mismo archivo, byte a byte."""
    again = tmp_path / "otra-vez.glb"
    build_scene.build_stella(again)
    assert again.read_bytes() == stella_path.read_bytes()
