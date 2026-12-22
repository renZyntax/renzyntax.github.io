"""Pruebas del avatar en cubitos: build_scene.build_avatar() y su avatar.glb.

Comprueban lo que piden la especificación del 2026-12-17 y el diseño del movimiento
(2026-12-21): el avatar viene en ocho partes, cada una con su origen en su articulación;
quietas, se ven como una sola figura, sentada en la silla con los pies en el piso y las
manos sobre el teclado, sin meterse en ningún mueble; las que se mueven mucho llevan
todas sus caras, y las demás, solo las que puede ver la cámara; no hay vértices
repetidos, y el archivo pesa poco y sale idéntico cada vez que se arma.
"""

import gzip

import numpy as np
import pygltflib
import pytest
from test_room import get_triangles, get_world_box, read_accessor, to_room_cm

import build_scene
from scene import avatar, room, voxels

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

# Cada parte y la articulación alrededor de la que gira, en cm.
JOINTS = {
    "body": (112, 57, 117),
    "head": (112, 114, 103.5),
    "right_arm": (129, 99.5, 105.6),
    "right_forearm": (129, 78, 84),
    "right_hand": (117, 81.5, 62.5),
    "left_arm": (95, 99.5, 105.6),
    "left_forearm": (94, 78, 85),
    "left_hand": (100, 81.5, 62.5),
}
# Las del brazo derecho, que levanta la taza, se ven por cualquier lado.
CLOSED_PARTS = {"right_arm", "right_forearm", "right_hand"}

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


@pytest.fixture(scope="module", name="nodes")
def get_avatar_nodes(glb):
    """Las partes del avatar por su nombre."""
    return {node.name: node for node in glb.nodes}


def get_vertices(glb, node):
    """Los vértices de una parte en el cuarto, en cm: (n, 3)."""
    primitive = glb.meshes[node.mesh].primitives[0]
    positions = read_accessor(glb, primitive.attributes.POSITION).astype(np.float64)
    return to_room_cm(node, positions)


@pytest.fixture(scope="module", name="vertices")
def get_all_vertices(glb):
    """Los vértices de todo el avatar en el cuarto, en cm: (n, 3)."""
    return np.concatenate([get_vertices(glb, node) for node in glb.nodes])


def get_normals(glb, node):
    """Hacia dónde mira cada triángulo de una parte y cuánto mide: (n, 3), en cm²."""
    corners = get_triangles(glb, node)
    return np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]) / 2


def is_between(values, limits):
    """Si cada valor cae entre los dos límites, con la tolerancia de las pruebas."""
    low, high = limits
    return (values >= low - TOLERANCE_CM) & (values <= high + TOLERANCE_CM)


def test_avatar_comes_in_parts(nodes):
    """El avatar.glb trae sus ocho partes, cada una con su origen en su articulación.

    Así la página mueve una parte con solo girar su nodo. Va aparte del cuarto:
    cambiarlo no toca cuarto.glb.
    """
    assert set(nodes) == set(JOINTS)
    for name, joint in JOINTS.items():
        assert nodes[name].mesh is not None, name
        np.testing.assert_allclose(
            np.array(nodes[name].translation) * 100,
            joint,
            atol=TOLERANCE_CM,
            err_msg=name,
        )


def test_bones_meet_at_their_joints(glb, nodes):
    """Dos partes vecinas se meten una en la otra: al doblarse no queda un hueco."""
    neighbors = (
        ("body", "head"),
        ("body", "right_arm"),
        ("right_arm", "right_forearm"),
        ("right_forearm", "right_hand"),
        ("body", "left_arm"),
        ("left_arm", "left_forearm"),
        ("left_forearm", "left_hand"),
    )
    for parent, child in neighbors:
        parent_low, parent_high = get_world_box(glb, nodes[parent])
        child_low, child_high = get_world_box(glb, nodes[child])
        shared = np.minimum(parent_high, child_high) - np.maximum(parent_low, child_low)
        assert (shared >= 1).all(), f"{child} apenas toca a {parent}: {shared} cm"


def get_faces(corners):
    """El centro de cada cara de cubito, en medios cm: dos triángulos seguidos son una.

    Se comparan caras y no triángulos porque la diagonal que las parte depende de la
    sombra.
    """
    faces = corners.reshape(-1, 6, 3)
    return np.round(faces.min(axis=1) + faces.max(axis=1)).astype(int)


def test_parts_look_like_one_body(glb):
    """Quietas, las partes muestran las mismas caras que el avatar en una sola pieza.

    Lo que cada una trae de más, si mira a la cámara, queda dentro de otra: solo asoma
    cuando se mueve.
    """
    whole = avatar.build_avatar()
    grid = voxels.voxelize(whole.distance, whole.bounds, whole.voxel_size)
    mesh = voxels.build_mesh(grid, whole, sides=voxels.CAMERA_SIDES)
    corners = mesh.positions[mesh.triangles] + np.array(whole.origin)
    expected = set(map(tuple, get_faces(corners)))

    seen = set()
    for node in glb.nodes:
        faces = get_faces(get_triangles(glb, node))
        normals = get_normals(glb, node)[::2]
        normals = np.round(normals / np.abs(normals).max(axis=1, keepdims=True))
        seen |= set(map(tuple, faces))

        is_extra = np.array([tuple(face) not in expected for face in faces])
        is_extra &= normals.max(axis=1) > 0
        in_front = faces[is_extra] / 2 + normals[is_extra] / 2 - np.array(whole.origin)
        assert (whole.distance(in_front) < 0).all(), f"{node.name} asoma quieta"

    missing = expected - seen
    assert not missing, f"faltan {len(missing)} de {len(expected)} caras"


def test_avatar_sits_with_feet_on_the_floor(vertices):
    """Las suelas tocan el piso y la coronilla queda a unos 87 cm del asiento.

    A lo ancho y a lo largo, el cuerpo no se sale del espacio de la silla, entre el
    teclado y el respaldo.
    """
    low, high = vertices.min(axis=0), vertices.max(axis=0)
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


def test_hands_rest_on_the_keyboard(glb, nodes):
    """Hay una mano sobre el teclado a cada lado de su medio (x = 110)."""
    for name, is_right in (("left_hand", False), ("right_hand", True)):
        x, y, z = get_vertices(glb, nodes[name]).T
        on_keys = (
            is_between(x, KEYBOARD_X)
            & is_between(z, KEYBOARD_Z)
            & is_between(y, HANDS_Y)
        )
        assert on_keys.any(), name
        assert ((x > KEYBOARD_MIDDLE_X) == is_right).all(), name


def test_parts_carry_only_the_sides_they_show(glb, nodes):
    """El brazo derecho está cerrado; las demás partes, solo con lo que pueden mostrar.

    En una figura cerrada, lo que mira a un lado mide igual que lo que mira al otro. El
    cuerpo no se mueve y el brazo izquierdo casi no gira: de ellos la cámara ve solo +X,
    +Y y +Z. La cabeza voltea a la derecha, así que también se le ve la cara (-Z).
    """
    for name, node in nodes.items():
        normals = get_normals(glb, node)
        if name in CLOSED_PARTS:
            np.testing.assert_allclose(normals.sum(axis=0), 0, atol=0.01, err_msg=name)
            continue
        hidden_axes = (0, 1) if name == "head" else (0, 1, 2)
        for axis in hidden_axes:
            assert normals[:, axis].min() > -TOLERANCE_CM, f"{name}, eje {axis}"


def test_head_has_eyes_and_rivets(glb, nodes):
    """La cara lleva dos ojos oscuros y los puntitos metálicos de los lentes.

    Van a cada lado de la nariz (x = 112) y miran al monitor (-Z): con el avatar quieto
    no se ven.
    """
    node = nodes["head"]
    primitive = glb.meshes[node.mesh].primitives[0]
    colors = read_accessor(glb, primitive.attributes.COLOR_0)[:, :3] / 65535
    triangles = read_accessor(glb, primitive.indices).reshape(-1, 3)
    centers = get_triangles(glb, node).mean(axis=1)
    normals = get_normals(glb, node)
    tones = colors[triangles].mean(axis=1)
    in_front = normals[:, 2] < -0.1

    eyes = in_front & (centers[:, 2] > 91.5) & (tones.max(axis=1) < 0.06)
    eyes &= is_between(centers[:, 1], (122, 124))
    rivets = in_front & (centers[:, 2] < 90.5) & (tones.min(axis=1) > 0.2)
    rivets &= is_between(centers[:, 1], (124, 126))
    for name, chosen in (("ojo", eyes), ("remaches", rivets)):
        for is_right in (False, True):
            on_side = (centers[:, 0] > JOINTS["head"][0]) == is_right
            side = "derecha" if is_right else "izquierda"
            assert (chosen & on_side).any(), f"falta {name} a la {side}"


def test_vertices_are_not_repeated(glb):
    """En cada parte, dos vértices con la misma posición y el mismo color son uno."""
    for node in glb.nodes:
        primitive = glb.meshes[node.mesh].primitives[0]
        positions = read_accessor(glb, primitive.attributes.POSITION)
        colors = read_accessor(glb, primitive.attributes.COLOR_0)
        rows = np.hstack([positions.view(np.uint32), colors.astype(np.uint32)])
        assert len(np.unique(rows, axis=0)) == len(rows), node.name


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
