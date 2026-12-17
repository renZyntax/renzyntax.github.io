"""Pruebas unitarias de lo nuevo en sdf.py, pieces.py, voxels.py y gltf.py."""

import math

import numpy as np
import pygltflib
import pytest

from scene import gltf, pieces, sdf, voxels

COMPONENT_TYPES = {
    pygltflib.FLOAT: np.float32,
    pygltflib.UNSIGNED_SHORT: np.uint16,
    pygltflib.UNSIGNED_INT: np.uint32,
}
TYPE_WIDTHS = {pygltflib.SCALAR: 1, pygltflib.VEC3: 3, pygltflib.VEC4: 4}


def _read_accessor(glb, index):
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


def test_box_exact_distance():
    """box da la distancia exacta adentro, en la piel y afuera, con y sin radio."""
    points = np.array(
        [
            [6.0, 5.0, 5.0],
            [10.0, 5.0, 5.0],
            [11.0, 5.0, 5.0],
            [14.0, 5.0, 5.0],
            [14.0, 12.0, 5.0],
            [14.0, 12.0, 19.0],
        ]
    )
    expected = np.array([-2.0, -1.0, 0.0, 3.0, 5.0, 13.0])
    np.testing.assert_allclose(
        sdf.box(points, (1.0, 2.0, 3.0), (11.0, 8.0, 7.0)), expected, atol=1e-6
    )

    rounded_points = np.array(
        [
            [5.0, 3.0, 2.0],
            [10.0, 3.0, 2.0],
            [10.0, 6.0, 4.0],
            [13.0, 3.0, 2.0],
        ]
    )
    rounded_expected = np.array([-2.0, 0.0, math.sqrt(3.0) - 1.0, 3.0])
    actual = sdf.box(rounded_points, (0.0, 0.0, 0.0), (10.0, 6.0, 4.0), radius=1.0)
    np.testing.assert_allclose(actual, rounded_expected, atol=1e-6)


def test_turned_box_distance():
    """turned_box gira los ejes de la caja con la matriz de rotation."""
    turn = sdf.rotation(y_degrees=90.0)
    points = np.array(
        [
            [10.0, 20.0, 30.0],
            [11.0, 20.0, 30.0],
            [10.0, 20.0, 32.0],
            [14.0, 20.0, 30.0],
        ]
    )
    expected = np.array([-1.0, 0.0, 0.0, 3.0])
    actual = sdf.turned_box(points, (10.0, 20.0, 30.0), (4.0, 6.0, 2.0), turn)
    np.testing.assert_allclose(actual, expected, atol=1e-6)


def test_turned_box_rounded_distance():
    """turned_box y turned_box_part redondean los cantos sin cambiar el tamaño."""
    center = (10.0, 20.0, 30.0)
    size = (10.0, 6.0, 4.0)
    turn = sdf.rotation(y_degrees=90.0)
    points = np.array(
        [
            [10.0, 20.0, 30.0],
            [12.0, 20.0, 30.0],
            [10.0, 20.0, 35.0],
            [12.0, 23.0, 35.0],
            [15.0, 20.0, 30.0],
        ]
    )
    expected = np.array([-2.0, 0.0, 0.0, math.sqrt(3.0) - 1.0, 3.0])
    actual = sdf.turned_box(points, center, size, turn, radius=1.0)
    np.testing.assert_allclose(actual, expected, atol=1e-6)
    np.testing.assert_array_equal(
        sdf.turned_box(points, center, size, turn, radius=0.0),
        sdf.turned_box(points, center, size, turn),
    )

    color = sdf.hex_color("#27345c")
    plain = pieces.turned_box_part(center, size, turn, color)
    rounded = pieces.turned_box_part(center, size, turn, color, radius=1.0)
    assert rounded.low == plain.low
    assert rounded.high == plain.high
    np.testing.assert_allclose(rounded.distance(points), expected, atol=1e-6)
    np.testing.assert_array_equal(
        plain.distance(points), sdf.turned_box(points, center, size, turn)
    )

    tilted = sdf.rotation(x_degrees=-15.0)
    local_points = np.array([[0.0, 0.0, 0.0], [5.0, 0.0, 0.0], [5.0, 3.0, 2.0]])
    world_points = np.asarray(center) + local_points @ tilted.T
    expected_tilted = sdf.box(
        local_points, (-5.0, -3.0, -2.0), (5.0, 3.0, 2.0), radius=1.0
    )
    actual_tilted = sdf.turned_box(world_points, center, size, tilted, radius=1.0)
    np.testing.assert_allclose(actual_tilted, expected_tilted, atol=1e-6)


def test_cylinder_exact_distance():
    """cylinder da la distancia exacta adentro, en la piel y afuera."""
    points = np.array(
        [
            [10.0, 6.0, 5.0],
            [10.0, 3.0, 5.0],
            [10.0, 2.0, 5.0],
            [11.0, 10.0, 5.0],
            [13.0, 6.0, 5.0],
            [15.0, 6.0, 5.0],
            [10.0, 13.0, 5.0],
            [16.0, 14.0, 5.0],
        ]
    )
    expected = np.array([-3.0, -1.0, 0.0, 0.0, 0.0, 2.0, 3.0, 5.0])
    actual = sdf.cylinder(points, (10.0, 2.0, 5.0), radius=3.0, height=8.0)
    np.testing.assert_allclose(actual, expected, atol=1e-6)


def test_torus_exact_distance():
    """torus da la distancia exacta alrededor del eje Y y del eje Z."""
    points_y = np.array(
        [
            [11.0, 2.0, 3.0],
            [13.0, 2.0, 3.0],
            [9.0, 2.0, 3.0],
            [11.0, 4.0, 3.0],
            [1.0, 2.0, 3.0],
            [14.0, 6.0, 3.0],
        ]
    )
    expected_y = np.array([-2.0, 0.0, 0.0, 0.0, 8.0, 3.0])
    actual_y = sdf.torus(points_y, (1.0, 2.0, 3.0), 10.0, 2.0, axis=1)
    np.testing.assert_allclose(actual_y, expected_y, atol=1e-6)

    points_z = np.array(
        [
            [5.0, 0.0, 0.0],
            [0.0, 6.0, 0.0],
            [5.0, 0.0, 1.0],
            [0.0, 0.0, 0.0],
        ]
    )
    expected_z = np.array([-1.0, 0.0, 0.0, 4.0])
    actual_z = sdf.torus(points_z, (0.0, 0.0, 0.0), 5.0, 1.0, axis=2)
    np.testing.assert_allclose(actual_z, expected_z, atol=1e-6)


@pytest.mark.parametrize(
    ("size", "low", "high"),
    [
        (10, (-10, -10, -10), (30, 0, 20)),
        (2, (12, 76, 6), (26, 84, 18)),
        (1, (3, 0, 5), (9, 4, 11)),
    ],
)
def test_piece_origin_aligns_voxel_faces(size, low, high):
    """Piece.origin deja las caras de los cubitos en múltiplos de voxel_size."""
    part = pieces.box_part(low, high, sdf.hex_color("#cccccc"))
    piece = pieces.Piece("caja", (part,), voxel_size=size)
    grid = voxels.voxelize(piece.distance, piece.bounds, piece.voxel_size)
    mesh = voxels.build_mesh(grid, piece, sides=voxels.ALL_SIDES)
    room_positions = mesh.positions + np.asarray(piece.origin, dtype=np.float32)

    for axis in (0, 2):
        multiples = room_positions[:, axis] / size
        np.testing.assert_allclose(multiples, np.round(multiples), atol=1e-5)
    assert room_positions[:, 1].min() == pytest.approx(low[1], abs=1e-5)


def test_piece_carve_and_color_ties():
    """carve vacía el hueco y Piece.color desempata eligiendo la primera parte."""
    red = sdf.hex_color("#ff0000")
    blue = sdf.hex_color("#0000ff")
    outer = pieces.box_part((0, 0, 0), (10, 10, 10), red)
    carved = pieces.carve(outer, lambda p: sdf.box(p, (2, 2, 2), (8, 8, 8)))
    assert carved.low == outer.low
    assert carved.high == outer.high
    assert carved.distance(np.array([[5.0, 5.0, 5.0]]))[0] > 0
    assert carved.distance(np.array([[1.0, 5.0, 5.0]]))[0] < 0

    seen = {}

    def paint_first(points, spot_points):
        seen["points"] = points
        seen["spots"] = spot_points
        return np.broadcast_to(red, points.shape)

    first = pieces.box_part((10, 0, 10), (14, 4, 14), paint_first)
    second = pieces.box_part((14, 0, 10), (18, 4, 14), blue)
    piece = pieces.Piece("par", (first, second), voxel_size=2)
    origin = np.asarray(piece.origin)

    tie_room = np.array([[14.0, 2.0, 12.0]])
    spot_room = np.array([[13.0, 2.0, 12.0]])
    result = piece.color(tie_room - origin, spot_points=spot_room - origin)
    np.testing.assert_allclose(result[0], red)
    np.testing.assert_allclose(seen["points"], tie_room)
    np.testing.assert_allclose(seen["spots"], spot_room)

    second_room = np.array([[16.0, 2.0, 12.0]])
    np.testing.assert_allclose(piece.color(second_room - origin)[0], blue)


def test_build_mesh_camera_sides_and_shadow():
    """CAMERA_SIDES solo arma caras +X, +Y y +Z, y shadow_distance oscurece debajo."""
    part = pieces.box_part((0, 0, 0), (6, 6, 6), sdf.hex_color("#dddddd"))
    piece = pieces.Piece("bloque", (part,), voxel_size=2)
    grid = voxels.voxelize(piece.distance, piece.bounds, piece.voxel_size)
    mesh = voxels.build_mesh(grid, piece, sides=voxels.CAMERA_SIDES)

    corners = mesh.positions[mesh.triangles]
    normals = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    normals /= np.linalg.norm(normals, axis=-1, keepdims=True)
    assert (normals >= -1e-5).all()
    assert np.isclose(normals, 1.0, atol=1e-5).any(axis=1).all()
    for axis in range(3):
        assert np.isclose(normals[:, axis], 1.0, atol=1e-5).any()

    def with_roof(points):
        roof = sdf.box(points, (-5.0, 9.0, -5.0), (5.0, 11.0, 5.0))
        return np.minimum(piece.distance(points), roof)

    shaded = voxels.build_mesh(
        grid,
        piece,
        sides=voxels.CAMERA_SIDES,
        shadow_distance=with_roof,
        far_shadow_reach=10.0,
    )
    assert shaded.colors.mean() < mesh.colors.mean()


def test_write_scene_glb_merges_vertices_and_keeps_nodes(tmp_path):
    """Dos caras vecinas del mismo color dejan 6 vértices, con nodos en orden."""
    positions = np.array(
        [
            [0.0, 0.0, 0.0],
            [10.0, 0.0, 0.0],
            [10.0, 10.0, 0.0],
            [0.0, 10.0, 0.0],
            [10.0, 0.0, 0.0],
            [20.0, 0.0, 0.0],
            [20.0, 10.0, 0.0],
            [10.0, 10.0, 0.0],
        ],
        dtype=np.float32,
    )
    colors = np.full((8, 3), 0.5, dtype=np.float64)
    triangles = np.array([[0, 1, 2], [0, 2, 3], [4, 5, 6], [4, 6, 7]], dtype=np.int64)
    first_mesh = voxels.Mesh(positions, colors, triangles)

    second_mesh = voxels.Mesh(
        np.array([[0.0, 0.0, 0.0], [10.0, 0.0, 0.0], [0.0, 10.0, 0.0]], np.float32),
        np.full((3, 3), 0.25, dtype=np.float64),
        np.array([[0, 1, 2]], dtype=np.int64),
    )
    nodes = [
        gltf.SceneNode("primero", first_mesh),
        gltf.SceneNode(
            "segundo",
            second_mesh,
            translation=(100.0, 20.0, 50.0),
            turn_y_degrees=90.0,
            scale=2.0,
        ),
    ]

    path = tmp_path / "escena.glb"
    written = gltf.write_scene_glb(path, nodes)
    assert written == path.stat().st_size

    glb = pygltflib.GLTF2().load(str(path))
    assert [node.name for node in glb.nodes] == ["primero", "segundo"]
    assert glb.scenes[0].nodes == [0, 1]
    assert len(glb.materials) == 1
    assert glb.materials[0].name == "cubitos"

    primitive = glb.meshes[0].primitives[0]
    saved_positions = _read_accessor(glb, primitive.attributes.POSITION)
    saved_colors = _read_accessor(glb, primitive.attributes.COLOR_0)
    saved_triangles = _read_accessor(glb, primitive.indices).reshape(-1, 3)
    assert len(saved_positions) == 6
    assert len(saved_colors) == 6
    assert len(saved_triangles) == 4
    np.testing.assert_allclose(
        saved_positions[saved_triangles], positions[triangles] / 100.0, atol=1e-6
    )

    second = glb.nodes[1]
    np.testing.assert_allclose(second.translation, [1.0, 0.2, 0.5], atol=1e-6)
    half_turn = math.radians(90.0) / 2
    np.testing.assert_allclose(
        second.rotation, [0.0, math.sin(half_turn), 0.0, math.cos(half_turn)], atol=1e-6
    )
    np.testing.assert_allclose(second.scale, [2.0, 2.0, 2.0], atol=1e-6)

    again = tmp_path / "otra.glb"
    gltf.write_scene_glb(again, nodes)
    assert again.read_bytes() == path.read_bytes()
