"""Pruebas de los logos en los cubos de Habilidades del cuarto.

Comprueban lo que pide la especificación de los logos (2026-12-17): los seis cubos miden
12 cm por lado; cada uno lleva su logo en la cara de adelante, 1 mm delante de ella,
centrado, de 8 cm por su lado más largo y con la proporción de su PNG; el logo es una
grilla de celdas de 2 cm como máximo, con la imagen derecha y la misma sombra horneada
que la cara de su cubo, y su PNG va dentro de cuarto.glb tal cual, con un material y
una textura por logo y un solo sampler para los seis.
"""

import math
import struct
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pygltflib
import pytest

import build_scene
from scene import room, sdf, voxels

LOGO_DIR = Path(__file__).resolve().parent.parent / "scene" / "logos"

# Los seis cubos, (x0, x1, y0, y1) en cm, con su logo: de izquierda a derecha y de
# arriba abajo. Todos van de z = 10 a z = 22, y el logo va en la cara de z = 22.
CUBES = {
    "python": (226, 238, 96, 108),
    "django": (244, 256, 96, 108),
    "postgresql": (262, 274, 96, 108),
    "git": (230, 242, 48, 60),
    "github": (258, 270, 48, 60),
    "javascript": (244, 256, 4, 16),
}
CUBE_Z = (10, 22)
# Estos dos logos son cuadrados y su centro cae en números pares, como los bordes de
# los cubitos: cada vértice suyo coincide con uno de la cara de su cubo.
ON_THE_FACE_GRID = ("git", "javascript")

LOGO_Z = 22.1
LOGO_SIZE_CM = 8.0
MAX_CELL_CM = 2.0
ROUGHNESS = 0.85
TOLERANCE_CM = 1e-3
# Un paso de uint16 es 1.5e-5: la luz del logo y la de la cara se comparan con holgura.
LIGHT_TOLERANCE = 1e-4

# Tipos de número y de dato que usa el .glb, como los nombra pygltflib.
COMPONENT_TYPES = {
    pygltflib.FLOAT: np.float32,
    pygltflib.UNSIGNED_SHORT: np.uint16,
    pygltflib.UNSIGNED_INT: np.uint32,
}
TYPE_WIDTHS = {
    pygltflib.SCALAR: 1,
    pygltflib.VEC2: 2,
    pygltflib.VEC3: 3,
    pygltflib.VEC4: 4,
}


@dataclass(frozen=True)
class LogoMesh:
    """La malla de un logo leída del .glb, con sus posiciones en el cuarto y en cm."""

    positions: np.ndarray
    uvs: np.ndarray
    colors: np.ndarray
    triangles: np.ndarray


@pytest.fixture(scope="module", name="glb")
def build_room_once(tmp_path_factory):
    """Arma el cuarto una sola vez y lo lee con pygltflib."""
    path = tmp_path_factory.mktemp("cuarto") / "cuarto.glb"
    build_scene.build_room(path)
    return pygltflib.GLTF2().load(str(path))


def read_accessor(glb, index):
    """Lee los datos de un accessor del .glb: una fila por elemento."""
    accessor = glb.accessors[index]
    view = glb.bufferViews[accessor.bufferView]
    width = TYPE_WIDTHS[accessor.type]
    data = np.frombuffer(
        glb.binary_blob(),
        dtype=COMPONENT_TYPES[accessor.componentType],
        count=accessor.count * width,
        offset=(view.byteOffset or 0) + (accessor.byteOffset or 0),
    )
    return data.reshape(accessor.count, width)


def read_view(glb, index):
    """Los bytes de un bufferView."""
    view = glb.bufferViews[index]
    start = view.byteOffset or 0
    return glb.binary_blob()[start : start + view.byteLength]


def get_skill_cubes(glb):
    """El nodo de los cubos y su malla."""
    node = next(node for node in glb.nodes if node.name == "skill_cubes")
    return node, glb.meshes[node.mesh]


def to_room_cm(node, points):
    """Pasa puntos de la malla del nodo (en metros) al cuarto, en cm.

    El nodo de los cubos solo se mueve: no gira ni cambia de tamaño.
    """
    np.testing.assert_allclose(node.rotation, [0, 0, 0, 1], atol=1e-12)
    np.testing.assert_allclose(node.scale, [1, 1, 1])
    return (points.astype(np.float64) + np.array(node.translation)) * 100


def get_logo_size_cm(name):
    """Ancho y alto del logo en cm: 8 por su lado más largo y la proporción del PNG."""
    png = (LOGO_DIR / f"{name}.png").read_bytes()
    width, height = struct.unpack(">II", png[16:24])
    longest = max(width, height)
    return LOGO_SIZE_CM * width / longest, LOGO_SIZE_CM * height / longest


def get_logo(glb, name):
    """La malla del logo con ese nombre, que se reconoce por su material."""
    node, mesh = get_skill_cubes(glb)
    found = [
        primitive
        for primitive in mesh.primitives[1:]
        if glb.materials[primitive.material].name == f"logo-{name}"
    ]
    assert len(found) == 1, f"logo-{name}: {len(found)} primitivas"
    attributes = found[0].attributes
    uv_accessor = glb.accessors[attributes.TEXCOORD_0]
    assert uv_accessor.type == pygltflib.VEC2, name
    assert uv_accessor.componentType == pygltflib.FLOAT, name
    color_accessor = glb.accessors[attributes.COLOR_0]
    assert color_accessor.type == pygltflib.VEC4, name
    assert color_accessor.componentType == pygltflib.UNSIGNED_SHORT, name
    assert color_accessor.normalized, name
    return LogoMesh(
        positions=to_room_cm(node, read_accessor(glb, attributes.POSITION)),
        uvs=read_accessor(glb, attributes.TEXCOORD_0).astype(np.float64),
        colors=read_accessor(glb, attributes.COLOR_0),
        triangles=read_accessor(glb, found[0].indices).reshape(-1, 3),
    )


def test_skill_cubes_measure_twelve_cm(glb):
    """Cada cubo mide 12 cm por lado, con los bordes donde dice CUBES.

    Con cubitos de 2 cm, los bordes en x caen en números pares: las x impares del plano
    de antes (227, 239…) dejaban cubos de 10 cm de ancho.
    """
    node, mesh = get_skill_cubes(glb)
    primitive = mesh.primitives[0]
    positions = to_room_cm(node, read_accessor(glb, primitive.attributes.POSITION))
    for name, (x0, x1, y0, y1) in CUBES.items():
        near = (
            (positions[:, 0] > x0 - 3)
            & (positions[:, 0] < x1 + 3)
            & (positions[:, 1] > y0 - 3)
            & (positions[:, 1] < y1 + 3)
        )
        cube = positions[near]
        np.testing.assert_allclose(
            cube.min(axis=0), (x0, y0, CUBE_Z[0]), atol=TOLERANCE_CM, err_msg=name
        )
        np.testing.assert_allclose(
            cube.max(axis=0), (x1, y1, CUBE_Z[1]), atol=TOLERANCE_CM, err_msg=name
        )


def test_skill_cubes_carry_six_logos(glb):
    """Los cubos son la primitiva 0, con «cubitos», y los logos, las primitivas 1 a 6.

    Cada logo tiene su material, «logo-<nombre>»: transparente donde su PNG lo es, sin
    brillo de metal y con la rugosidad de los cubitos. Su textura es su PNG, dentro del
    .glb tal cual, byte a byte. Las demás piezas siguen con una primitiva cada una.
    """
    _, mesh = get_skill_cubes(glb)
    assert len(mesh.primitives) == 1 + len(CUBES)
    assert glb.materials[mesh.primitives[0].material].name == "cubitos"
    names = [glb.materials[primitive.material].name for primitive in mesh.primitives]
    assert names[1:] == [f"logo-{name}" for name in CUBES]
    assert len(glb.materials) == 1 + len(CUBES)
    assert len(glb.textures) == len(CUBES)
    assert len(glb.images) == len(CUBES)
    for primitive, name in zip(mesh.primitives[1:], CUBES, strict=True):
        material = glb.materials[primitive.material]
        assert material.alphaMode == pygltflib.BLEND, name
        pbr = material.pbrMetallicRoughness
        assert pbr.metallicFactor == 0, name
        assert pbr.roughnessFactor == pytest.approx(ROUGHNESS), name
        assert pbr.baseColorFactor in (None, [1.0, 1.0, 1.0, 1.0]), name
        assert pbr.baseColorTexture.texCoord in (None, 0), name
        texture = glb.textures[pbr.baseColorTexture.index]
        image = glb.images[texture.source]
        assert image.mimeType == "image/png", name
        assert image.uri is None, name
        assert glb.bufferViews[image.bufferView].target is None, name
        png = (LOGO_DIR / f"{name}.png").read_bytes()
        assert read_view(glb, image.bufferView) == png, name
    for other in glb.meshes:
        if other.name != "skill_cubes":
            assert len(other.primitives) == 1, other.name


def test_logos_share_one_sampler(glb):
    """Las seis texturas usan un mismo sampler, suave de cerca y de lejos.

    LINEAR_MIPMAP_LINEAR usa los mipmaps, para que el logo no titile con la cámara
    lejos, y CLAMP_TO_EDGE no repite la imagen en los bordes.
    """
    assert len(glb.samplers) == 1
    sampler = glb.samplers[0]
    assert sampler.magFilter == pygltflib.LINEAR
    assert sampler.minFilter == pygltflib.LINEAR_MIPMAP_LINEAR
    assert sampler.wrapS == pygltflib.CLAMP_TO_EDGE
    assert sampler.wrapT == pygltflib.CLAMP_TO_EDGE
    assert [texture.sampler for texture in glb.textures] == [0] * len(CUBES)


def test_logos_sit_in_front_of_their_cube(glb):
    """Cada logo va 1 mm delante de la cara de su cubo, centrado en ella.

    Mide 8 cm por su lado más largo y guarda la proporción de su PNG: deja 2 cm de
    margen, un cubito.
    """
    for name, (x0, x1, y0, y1) in CUBES.items():
        positions = get_logo(glb, name).positions
        np.testing.assert_allclose(
            positions[:, 2], LOGO_Z, atol=TOLERANCE_CM, err_msg=name
        )
        low = positions[:, :2].min(axis=0)
        high = positions[:, :2].max(axis=0)
        np.testing.assert_allclose(
            (low + high) / 2,
            ((x0 + x1) / 2, (y0 + y1) / 2),
            atol=TOLERANCE_CM,
            err_msg=name,
        )
        np.testing.assert_allclose(
            high - low, get_logo_size_cm(name), atol=TOLERANCE_CM, err_msg=name
        )


def test_logos_face_the_camera_and_cover_their_rectangle(glb):
    """Los triángulos miran a +Z y cubren el rectángulo del logo, y la imagen sale
    derecha: (0, 0) arriba a la izquierda y (1, 1) abajo a la derecha.
    """
    for name in CUBES:
        logo = get_logo(glb, name)
        corners = logo.positions[logo.triangles]
        normals = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
        unit = normals / np.linalg.norm(normals, axis=1, keepdims=True)
        assert (unit[:, 2] > 1 - 1e-6).all(), name
        width, height = get_logo_size_cm(name)
        assert normals[:, 2].sum() / 2 == pytest.approx(width * height, abs=1e-3), name
        low = logo.positions[:, :2].min(axis=0)
        high = logo.positions[:, :2].max(axis=0)
        expected_u = (logo.positions[:, 0] - low[0]) / (high[0] - low[0])
        expected_v = (high[1] - logo.positions[:, 1]) / (high[1] - low[1])
        np.testing.assert_allclose(logo.uvs[:, 0], expected_u, atol=1e-5, err_msg=name)
        np.testing.assert_allclose(logo.uvs[:, 1], expected_v, atol=1e-5, err_msg=name)


def test_logo_cells_are_at_most_two_cm(glb):
    """El logo es una grilla de ceil(ancho / 2) × ceil(alto / 2) celdas.

    Ninguna pasa de 2 cm por lado: así su sombra cambia al paso de los cubitos.
    """
    for name in CUBES:
        logo = get_logo(glb, name)
        width, height = get_logo_size_cm(name)
        columns = math.ceil(width / MAX_CELL_CM)
        rows = math.ceil(height / MAX_CELL_CM)
        assert len(logo.positions) == (columns + 1) * (rows + 1), name
        assert len(logo.triangles) == 2 * columns * rows, name
        corners = logo.positions[logo.triangles][:, :, :2]
        spans = corners.max(axis=1) - corners.min(axis=1)
        assert (spans <= MAX_CELL_CM + TOLERANCE_CM).all(), name


def test_logo_light_matches_its_cube(glb):
    """El logo se oscurece donde su cubo: cada vértice lleva, en gris, la sombra
    horneada de la cara, que multiplica a su textura.

    Donde un vértice del logo coincide con uno de la cara (en Git y JavaScript), la luz
    es la misma. En todos es la sombra lejana de la cara en ese punto, como la calcula
    voxels.build_mesh con room.scene_distance; la de las esquinas no oscurece en medio
    de la cara.
    """
    node, mesh = get_skill_cubes(glb)
    primitive = mesh.primitives[0]
    face_positions = to_room_cm(node, read_accessor(glb, primitive.attributes.POSITION))
    face_colors = read_accessor(glb, primitive.attributes.COLOR_0) / 65535
    cube_color = sdf.srgb_to_linear(np.asarray(room.SKILL_CUBE_COLOR))
    on_front = np.abs(face_positions[:, 2] - CUBE_Z[1]) < TOLERANCE_CM
    face_light = {
        tuple(np.round(position[:2], 3)): color[0] / cube_color[0]
        for position, color in zip(
            face_positions[on_front], face_colors[on_front], strict=True
        )
    }

    for name in CUBES:
        logo = get_logo(glb, name)
        assert (logo.colors[:, 0] == logo.colors[:, 1]).all(), name
        assert (logo.colors[:, 1] == logo.colors[:, 2]).all(), name
        assert (logo.colors[:, 3] == 65535).all(), name
        light = logo.colors[:, 0] / 65535

        if name in ON_THE_FACE_GRID:
            keys = [tuple(np.round(position[:2], 3)) for position in logo.positions]
            assert all(key in face_light for key in keys), name
            expected = np.array([face_light[key] for key in keys])
            np.testing.assert_allclose(
                light, expected, atol=LIGHT_TOLERANCE, err_msg=name
            )

        on_face = logo.positions.copy()
        on_face[:, 2] = CUBE_Z[1]
        normals = np.broadcast_to(np.array([0.0, 0.0, 1.0]), on_face.shape)
        far_light = sdf.occlusion(
            room.scene_distance,
            on_face + normals * 0.1,
            normals,
            reach=room.ROOM_SHADOW_REACH,
        )
        expected = 1.0 - voxels.FAR_SHADOW_STRENGTH * (1.0 - far_light)
        np.testing.assert_allclose(light, expected, atol=LIGHT_TOLERANCE, err_msg=name)


def test_buffer_views_are_aligned_to_four_bytes(glb):
    """Cada bufferView y cada accessor empiezan en un múltiplo de 4 bytes.

    glTF lo pide para los números; los PNG lo cumplen igual, para que lo que va
    después de ellos quede alineado.
    """
    assert all((view.byteOffset or 0) % 4 == 0 for view in glb.bufferViews)
    assert all((accessor.byteOffset or 0) % 4 == 0 for accessor in glb.accessors)
