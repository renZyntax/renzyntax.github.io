"""Pruebas del cuarto en cubitos: build_scene.build_room() y su cuarto.glb.

Comprueban lo que pide la especificación del 2026-12-17: cada pieza es un nodo con su
nombre; el piso y las paredes quedan donde dice el plano y lo demás se apoya en el piso
o en la mesa; nada se mete dentro de otra cosa; la ventana deja su hueco en la pared;
Stella entra más grande y mirando a la esquina de la cámara; los muebles llevan solo las
caras que mira esa cámara, sin vértices repetidos, y el archivo pesa poco y sale
idéntico cada vez que se arma.
"""

import gzip
import itertools
import math

import numpy as np
import pygltflib
import pytest

import build_scene

# Medidas del plano, en cm (especificación del 2026-12-17).
ROOM_SIZE = (300, 230, 260)
DESK_TOP = 76
WINDOW_HOLE_LOW = (40, 100)
WINDOW_HOLE_HIGH = (120, 190)

SHELL = {"floor", "back_wall", "left_wall"}
ON_THE_FLOOR = {"desk", "chair", "shelf", "coat_rack", "rug", "cat_bed", "stella"}
ON_THE_DESK = {"lamp", "monitor", "laptop", "keyboard", "mouse", "mug"}
IN_THE_WALL = {"window", "window_glass"}
OTHERS = {"certificates", "lamp_bulb", "monitor_screen", "skill_cubes", "badges"}
PIECES = SHELL | ON_THE_FLOOR | ON_THE_DESK | IN_THE_WALL | OTHERS
MOVING = {"stella", "mug"}

# Lo que va metido en otra pieza a propósito: el vidrio en el marco, la pantalla en el
# monitor, los cubos en el estante y los fotochecks en el perchero.
NESTED = {
    frozenset(pair)
    for pair in (
        ("window", "back_wall"),
        ("window_glass", "back_wall"),
        ("window_glass", "window"),
        ("monitor_screen", "monitor"),
        ("lamp_bulb", "lamp"),
        ("skill_cubes", "shelf"),
        ("badges", "coat_rack"),
    )
}

# Stella en el cuarto: 1.5 veces su tamaño real, en (180, 0, 180) y girada 45° hacia la
# esquina de la cámara. Su malla es la de stella-voxels.glb, que el 2026-12-17 tenía
# 8 244 triángulos.
STELLA_SCALE = 1.5
STELLA_POSITION_CM = (180, 0, 180)
STELLA_TURN_DEGREES = 45
STELLA_TRIANGLES = 8244

MAX_GZIP_BYTES = 800 * 1024
TOLERANCE_CM = 0.01

# Tipos de número y de dato que usa el .glb, como los nombra pygltflib.
COMPONENT_TYPES = {
    pygltflib.FLOAT: np.float32,
    pygltflib.UNSIGNED_SHORT: np.uint16,
    pygltflib.UNSIGNED_INT: np.uint32,
}
TYPE_WIDTHS = {pygltflib.SCALAR: 1, pygltflib.VEC3: 3, pygltflib.VEC4: 4}


@pytest.fixture(scope="module", name="room_path")
def build_room_once(tmp_path_factory):
    """Arma el cuarto una sola vez para todas las pruebas."""
    path = tmp_path_factory.mktemp("cuarto") / "cuarto.glb"
    build_scene.build_room(path)
    return path


@pytest.fixture(scope="module", name="glb")
def load_room(room_path):
    """El cuarto.glb leído con pygltflib."""
    return pygltflib.GLTF2().load(str(room_path))


@pytest.fixture(scope="module", name="boxes")
def get_boxes(glb):
    """La caja de cada pieza en el cuarto, en cm: {nombre: (mínimo, máximo)}."""
    return {node.name: get_world_box(glb, node) for node in glb.nodes}


def read_accessor(glb, index):
    """Lee los datos de un accessor del .glb: una fila por elemento."""
    accessor = glb.accessors[index]
    view = glb.bufferViews[accessor.bufferView]
    width = TYPE_WIDTHS[accessor.type]
    data = np.frombuffer(
        glb.binary_blob(),
        dtype=COMPONENT_TYPES[accessor.componentType],
        count=accessor.count * width,
        offset=view.byteOffset + (accessor.byteOffset or 0),
    )
    return data.reshape(accessor.count, width)


def get_rotation_matrix(quaternion):
    """Matriz de giro de un cuaternión de glTF (x, y, z, w)."""
    x, y, z, w = quaternion
    return np.array(
        [
            [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
            [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
        ]
    )


def to_room_cm(node, points):
    """Pasa puntos de la malla de un nodo (en metros) al cuarto, en cm."""
    scale = np.array(node.scale if node.scale is not None else [1.0, 1.0, 1.0])
    quaternion = node.rotation if node.rotation is not None else [0.0, 0.0, 0.0, 1.0]
    move = np.array(node.translation if node.translation is not None else [0.0] * 3)
    turn = get_rotation_matrix(quaternion)
    return ((points * scale) @ turn.T + move) * 100


def get_world_box(glb, node):
    """La caja de un nodo en el cuarto, en cm, del mínimo y máximo de su malla."""
    primitive = glb.meshes[node.mesh].primitives[0]
    accessor = glb.accessors[primitive.attributes.POSITION]
    pairs = zip(accessor.min, accessor.max, strict=True)
    corners = np.array(list(itertools.product(*pairs)))
    room = to_room_cm(node, corners)
    return room.min(axis=0), room.max(axis=0)


def get_triangles(glb, node):
    """Las esquinas de cada triángulo de un nodo, en el cuarto y en cm: (n, 3, 3)."""
    primitive = glb.meshes[node.mesh].primitives[0]
    positions = read_accessor(glb, primitive.attributes.POSITION).astype(np.float64)
    triangles = read_accessor(glb, primitive.indices).reshape(-1, 3)
    return to_room_cm(node, positions)[triangles]


def get_node(glb, name):
    """El nodo con ese nombre."""
    return next(node for node in glb.nodes if node.name == name)


def test_every_piece_is_a_node(glb):
    """Cada pieza es un nodo con su malla y su nombre, sin nombres repetidos.

    Separadas, después se puede iluminar y tocar cada una.
    """
    names = [node.name for node in glb.nodes]
    assert len(names) == len(set(names)), "hay dos nodos con el mismo nombre"
    assert set(names) == PIECES
    assert all(node.mesh is not None for node in glb.nodes)


def test_shell_follows_the_plan(boxes):
    """El piso y las dos paredes quedan donde dice el plano.

    Lo de adentro del cuarto empieza justo en x = 0, y = 0 y z = 0.
    """
    expected = {
        "floor": ((-10, -10, -10), (300, 0, 260)),
        "back_wall": ((-10, 0, -10), (300, 230, 0)),
        "left_wall": ((-10, 0, 0), (0, 230, 260)),
    }
    for name, (low, high) in expected.items():
        np.testing.assert_allclose(boxes[name][0], low, atol=TOLERANCE_CM, err_msg=name)
        np.testing.assert_allclose(
            boxes[name][1], high, atol=TOLERANCE_CM, err_msg=name
        )


def test_pieces_stay_inside_the_room(boxes):
    """Nada se sale del cuarto, salvo la ventana, que va metida en su pared."""
    for name in PIECES - SHELL - IN_THE_WALL:
        low, high = boxes[name]
        assert (low >= -TOLERANCE_CM).all(), name
        assert (high <= np.array(ROOM_SIZE) + TOLERANCE_CM).all(), name


def test_floor_pieces_rest_on_the_floor(boxes):
    """Los muebles, la alfombra, la cama y Stella se apoyan en el piso (y = 0)."""
    for name in ON_THE_FLOOR:
        assert boxes[name][0][1] == pytest.approx(0, abs=TOLERANCE_CM), name


def test_desk_pieces_rest_on_the_desk(boxes):
    """Lo de la mesa se apoya en su tablero (y = 76) y no se sale de él."""
    desk_low, desk_high = boxes["desk"]
    assert desk_high[1] == pytest.approx(DESK_TOP, abs=TOLERANCE_CM)
    for name in ON_THE_DESK:
        low, high = boxes[name]
        assert low[1] == pytest.approx(DESK_TOP, abs=TOLERANCE_CM), name
        for axis in (0, 2):
            assert low[axis] >= desk_low[axis] - TOLERANCE_CM, name
            assert high[axis] <= desk_high[axis] + TOLERANCE_CM, name


def test_mug_is_next_to_the_mouse(boxes):
    """La taza va a la derecha del mouse, a menos de 12 cm y sin quedar al borde.

    Ahí la alcanza el brazo derecho del avatar: lo pidió él el 2026-12-21.
    """
    mouse_low, mouse_high = boxes["mouse"]
    mug_low, mug_high = boxes["mug"]
    assert 0 < mug_low[0] - mouse_high[0] < 12
    assert mug_low[2] < mouse_high[2], "queda más adelante que el mouse"
    assert boxes["desk"][1][2] - mug_high[2] > 4, "queda al borde de la mesa"


def test_mug_leaves_no_shadow_painted_on_the_desk(glb, boxes):
    """Debajo y alrededor de la taza, la mesa sale tan clara como en un sitio vacío.

    El avatar la levanta para tomar, y una sombra pintada se quedaría ahí sola: la que
    va con la taza la pone la página.
    """
    node = get_node(glb, "desk")
    attributes = glb.meshes[node.mesh].primitives[0].attributes
    corners = to_room_cm(node, read_accessor(glb, attributes.POSITION).astype(float))
    light = read_accessor(glb, attributes.COLOR_0)[:, :3].sum(axis=1, dtype=float)

    mug_low, mug_high = boxes["mug"]
    is_top = np.isclose(corners[:, 1], DESK_TOP)
    is_near = ((corners >= mug_low - 2) & (corners <= mug_high + 2)).all(axis=1)
    near = light[is_top & is_near]
    assert len(near) > 20
    assert near.min() > 0.9 * light[is_top].max()


def test_pieces_do_not_overlap(boxes):
    """Ninguna pieza se mete en otra, salvo las que van una dentro de otra.

    Tocarse sí vale: la mesa toca el piso y la pared del fondo.
    """
    for first, second in itertools.combinations(sorted(PIECES), 2):
        if frozenset((first, second)) in NESTED:
            continue
        overlap = np.minimum(boxes[first][1], boxes[second][1]) - np.maximum(
            boxes[first][0], boxes[second][0]
        )
        assert not (overlap > TOLERANCE_CM).all(), f"{first} se mete en {second}"


def test_window_leaves_its_hole(glb, boxes):
    """El vidrio llena el hueco de la ventana y la pared no tapa ese hueco."""
    low, high = boxes["window_glass"]
    np.testing.assert_allclose(low[:2], WINDOW_HOLE_LOW, atol=TOLERANCE_CM)
    np.testing.assert_allclose(high[:2], WINDOW_HOLE_HIGH, atol=TOLERANCE_CM)
    assert low[2] >= -10 - TOLERANCE_CM
    assert high[2] <= TOLERANCE_CM

    centers = get_triangles(glb, get_node(glb, "back_wall")).mean(axis=1)
    in_hole = (
        (centers[:, 0] > WINDOW_HOLE_LOW[0])
        & (centers[:, 0] < WINDOW_HOLE_HIGH[0])
        & (centers[:, 1] > WINDOW_HOLE_LOW[1])
        & (centers[:, 1] < WINDOW_HOLE_HIGH[1])
        & (centers[:, 2] > -TOLERANCE_CM)
    )
    assert not in_hole.any()


def test_stella_comes_bigger_and_facing_the_camera(glb):
    """Stella entra 1.5 veces más grande, en su sitio y girada hacia la cámara.

    Su malla es la misma de stella-voxels.glb, con todas sus caras.
    """
    node = get_node(glb, "stella")
    np.testing.assert_allclose(node.scale, [STELLA_SCALE] * 3)
    half_turn = math.radians(STELLA_TURN_DEGREES) / 2
    np.testing.assert_allclose(
        node.rotation, [0, math.sin(half_turn), 0, math.cos(half_turn)], atol=1e-6
    )
    np.testing.assert_allclose(
        np.array(node.translation) * 100, STELLA_POSITION_CM, atol=TOLERANCE_CM
    )
    assert len(get_triangles(glb, node)) == STELLA_TRIANGLES


def test_furniture_shows_only_what_the_camera_sees(glb):
    """Lo que no se mueve lleva solo caras que miran a +X, +Y o +Z.

    La cámara mira desde arriba y desde la esquina de adelante a la derecha: las caras
    que miran a -X, -Y o -Z nunca se ven y solo harían pesar el archivo. Stella y la
    taza las llevan todas: ella camina y se da la vuelta, y la taza gira en la mano.
    """
    for node in glb.nodes:
        if node.name in MOVING:
            continue
        corners = get_triangles(glb, node)
        normals = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
        normals /= np.linalg.norm(normals, axis=1, keepdims=True)
        facing = np.isclose(normals, 1.0, atol=1e-4).any(axis=1)
        assert facing.all(), f"{node.name}: {np.count_nonzero(~facing)} de espaldas"


def test_vertices_are_not_repeated(glb):
    """En cada malla, dos vértices con la misma posición y el mismo color son uno."""
    for node in glb.nodes:
        primitive = glb.meshes[node.mesh].primitives[0]
        positions = read_accessor(glb, primitive.attributes.POSITION)
        colors = read_accessor(glb, primitive.attributes.COLOR_0)
        rows = np.hstack([positions.view(np.uint32), colors.astype(np.uint32)])
        assert len(np.unique(rows, axis=0)) == len(rows), node.name


def test_room_is_light_enough(room_path):
    """El cuarto, con Stella, no pasa de 800 KB con gzip.

    La primera visita al cuarto no puede pasar de 1.5 MB comprimida (PLAN.md, «Topes»),
    y ahí entran también Three.js, las letras y tu avatar.
    """
    compressed = gzip.compress(room_path.read_bytes(), compresslevel=6)
    assert len(compressed) <= MAX_GZIP_BYTES, f"{len(compressed) / 1024:.0f} KB"


def test_room_build_is_repeatable(room_path, tmp_path):
    """Armar el cuarto dos veces da el mismo archivo, byte a byte."""
    again = tmp_path / "otra-vez.glb"
    build_scene.build_room(again)
    assert again.read_bytes() == room_path.read_bytes()
