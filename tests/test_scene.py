"""Pruebas de Stella en cubitos: scene/ y build_scene.py.

Comprueban que Stella cabe en su caja, se apoya en el suelo y sale igual a los dos
lados; que la malla de cubitos no tiene huecos ni caras al revés, y que el .glb guarda
la misma malla, en metros, y sale idéntico cada vez que se arma.
"""

import numpy as np
import pygltflib
import pytest

import build_scene
from scene import stella, voxels

# Solo la cola no va a pares: rodea la pata de atrás izquierda, y lo que cambia por ella
# no llega a los 8 cm de alto (el 2026-12-16 llegaba hasta los 6.6 cm).
ABOVE_TAIL_CM = 8.0

# Tipos de número y de dato que usa el .glb, como los nombra pygltflib.
COMPONENT_TYPES = {
    pygltflib.FLOAT: np.float32,
    pygltflib.UNSIGNED_SHORT: np.uint16,
    pygltflib.UNSIGNED_INT: np.uint32,
}
TYPE_WIDTHS = {pygltflib.SCALAR: 1, pygltflib.VEC3: 3, pygltflib.VEC4: 4}


@pytest.fixture(scope="module", name="model")
def make_model():
    """Stella como se arma en cubitos: la misma de build_scene.py."""
    return build_scene.make_voxel_stella()


@pytest.fixture(scope="module", name="grid")
def make_grid(model):
    """Los cubitos llenos de Stella."""
    return voxels.voxelize(model.distance, stella.BOUNDS, build_scene.VOXEL_SIZE_CM)


@pytest.fixture(scope="module", name="mesh")
def make_mesh(grid, model):
    """La malla con las caras de los cubitos que dan al aire."""
    return voxels.build_mesh(grid, model)


def sample_plane(axis, value, steps=150):
    """Devuelve puntos repartidos en la caja de Stella, sobre el plano axis = value."""
    low, high = np.array(stella.BOUNDS)
    first, second = (other for other in range(3) if other != axis)
    across, along = np.meshgrid(
        np.linspace(low[first], high[first], steps),
        np.linspace(low[second], high[second], steps),
        indexing="ij",
    )
    points = np.full((steps * steps, 3), value, dtype=np.float32)
    points[:, first] = across.ravel()
    points[:, second] = along.ravel()
    return points


def get_triangle_normals(mesh):
    """Devuelve el centro de cada triángulo y la dirección hacia la que mira."""
    corners = mesh.positions[mesh.triangles]
    normals = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    normals /= np.linalg.norm(normals, axis=-1, keepdims=True)
    return corners.mean(axis=1), normals


def is_filled(grid, points):
    """Dice, para cada punto, si el cubito que lo contiene está lleno."""
    indices = np.round((points - grid.origin) / grid.size).astype(int)
    return grid.filled[indices[:, 0], indices[:, 1], indices[:, 2]]


def read_accessor(glb, index):
    """Lee los datos de un accessor del .glb: una fila por elemento."""
    accessor = glb.accessors[index]
    view = glb.bufferViews[accessor.bufferView]
    width = TYPE_WIDTHS[accessor.type]
    data = np.frombuffer(
        glb.binary_blob(),
        dtype=COMPONENT_TYPES[accessor.componentType],
        count=accessor.count * width,
        offset=view.byteOffset,
    )
    return data.reshape(accessor.count, width)


def test_stella_fits_in_her_box(model):
    """Stella cabe entera en BOUNDS: su piel no toca ninguna de las seis caras.

    Si una oreja o la cola se salieran de la caja, los cubitos las cortarían sin avisar.
    """
    low, high = np.array(stella.BOUNDS)
    for axis in range(3):
        for value in (low[axis], high[axis]):
            distance = model.distance(sample_plane(axis, value))
            assert distance.min() > 0, f"toca la cara {'xyz'[axis]} = {value}"


def test_stella_rests_on_the_floor(model):
    """Stella se apoya en el suelo (y = 0): hay piel justo encima y nada debajo."""
    assert (model.distance(sample_plane(1, 0.05)) < 0).any()
    assert (model.distance(sample_plane(1, -0.05)) > 0).all()


def test_paired_parts_match_on_both_sides(model):
    """Lo que va a pares (orejas, ojos y patas) sale igual a los dos lados.

    Por encima de la cola, un punto (x, y, z) y su reflejo (-x, y, z) están a la misma
    distancia de la piel.
    """
    low, high = np.array(stella.BOUNDS)
    low[1] = ABOVE_TAIL_CM
    points = np.random.default_rng(0).uniform(low, high, (50_000, 3))
    points = points.astype(np.float32)
    reflected = points * np.array([-1, 1, 1], dtype=np.float32)
    np.testing.assert_allclose(
        model.distance(points), model.distance(reflected), atol=1e-5
    )


def test_voxels_match_on_both_sides(grid):
    """Los cubitos de lo que va a pares salen iguales a los dos lados.

    Lo logra la columna de cubitos centrada en x = 0: sin ella, cada ojo y cada oreja
    caerían en cubitos distintos.
    """
    heights = grid.origin[1] + grid.size * np.arange(grid.filled.shape[1])
    upper = grid.filled[:, heights > ABOVE_TAIL_CM]
    assert upper.any()
    np.testing.assert_array_equal(upper, upper[::-1])


def test_faces_point_outward(grid, mesh):
    """Cada triángulo mira hacia afuera: medio cubito adelante hay aire, y atrás, piel.

    Three.js no dibuja los triángulos que le dan la espalda a la cámara: uno al revés
    se vería como un hueco.
    """
    centers, normals = get_triangle_normals(mesh)
    step = normals * grid.size / 2
    assert not is_filled(grid, centers + step).any()
    assert is_filled(grid, centers - step).all()


def test_every_open_side_has_a_face(grid, mesh):
    """La malla no tiene huecos: cada lado de un cubito que da al aire lleva su cara.

    Solo faltan las caras de abajo de la primera fila, que tocan el suelo y no se ven.
    """
    filled = grid.filled
    open_sides = 0
    for axis in range(3):
        for shift in (1, -1):
            neighbors = np.roll(filled, shift, axis=axis)
            open_sides += np.count_nonzero(filled & ~neighbors)
    on_floor = np.count_nonzero(filled[:, 1])
    assert len(mesh.triangles) == 2 * (open_sides - on_floor)

    centers, normals = get_triangle_normals(mesh)
    assert not ((normals[:, 1] < -0.5) & (centers[:, 1] < 0.01)).any()


def test_glb_keeps_the_mesh_in_meters(tmp_path, mesh):
    """El .glb guarda la misma malla, en metros, con colores de 16 bits por canal.

    glTF mide en metros y scene/ en centímetros: sin pasarla a metros, Stella saldría
    cien veces más grande.
    """
    path = tmp_path / "stella.glb"
    build_scene.build_voxel_stella(path)

    glb = pygltflib.GLTF2().load(str(path))
    primitive = glb.meshes[0].primitives[0]
    positions = read_accessor(glb, primitive.attributes.POSITION)
    colors = read_accessor(glb, primitive.attributes.COLOR_0)
    triangles = read_accessor(glb, primitive.indices).reshape(-1, 3)

    np.testing.assert_allclose(positions, mesh.positions / 100, rtol=1e-6)
    np.testing.assert_allclose(colors[:, :3] / 65535, mesh.colors, rtol=0, atol=1e-5)
    assert (colors[:, 3] == 65535).all()
    np.testing.assert_array_equal(triangles, mesh.triangles)


def test_build_is_repeatable(tmp_path):
    """Armar a Stella dos veces da el mismo archivo, byte a byte.

    Las manchas salen de un ruido con semilla fija: si cambiaran en cada armado, git
    vería un modelo nuevo aunque nada hubiera cambiado.
    """
    first, second = tmp_path / "first.glb", tmp_path / "second.glb"
    build_scene.build_voxel_stella(first)
    build_scene.build_voxel_stella(second)
    assert first.read_bytes() == second.read_bytes()
