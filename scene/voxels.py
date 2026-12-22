"""Convierte una figura en cubitos, con la sombra de cada esquina ya calculada.

Un cubito se llena si su centro queda dentro de la figura. De cada cubito lleno salen
solo las caras que dan al aire. Cada esquina de cara lleva su sombra: más oscura cuanto
más cubitos la rodean, y un poco más si la figura la tapa de lejos (bajo el mentón,
entre las patas). Así el modelo se ve con volumen sin calcular sombras en el navegador.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

import numpy as np

from scene import sdf

# Brillo de una esquina según cuántos de sus tres vecinos están libres (0 a 3).
CORNER_LIGHT = np.array([0.5, 0.68, 0.84, 1.0])
# Cuánto oscurece la sombra lejana: 0 nada, 1 hasta el negro.
FAR_SHADOW_STRENGTH = 0.5
# Distancia en cm hasta la que se busca qué tapa la luz de lejos.
FAR_SHADOW_REACH = 3.0

# Caras de un cubito como (eje, signo de su normal): las seis o solo las que ve la
# cámara de la esquina (+X, +Y, +Z).
ALL_SIDES = frozenset({(0, 1), (0, -1), (1, 1), (1, -1), (2, 1), (2, -1)})
CAMERA_SIDES = frozenset({(0, 1), (1, 1), (2, 1)})

# Para cada eje, los otros dos en el orden en que su producto vectorial da el primero:
# así las esquinas de cada cara quedan en sentido antihorario vistas desde afuera.
_FACE_AXES = {0: (1, 2), 1: (2, 0), 2: (0, 1)}
_CORNER_STEPS = ((-1, -1), (1, -1), (1, 1), (-1, 1))


class VoxelModel(Protocol):
    """Figura con distancia y color de piel para armar su malla."""

    def distance(self, points: np.ndarray) -> np.ndarray:
        """Distancia con signo de cada punto a la piel."""

    def color(
        self,
        points: np.ndarray,
        spot_points: np.ndarray | None = None,
    ) -> np.ndarray:
        """Color sRGB de la piel en cada punto."""


@dataclass(frozen=True)
class VoxelGrid:
    """Cubitos llenos. filled lleva un borde vacío de un cubito por cada lado."""

    filled: np.ndarray
    origin: np.ndarray
    size: float

    def centers(self, indices: np.ndarray) -> np.ndarray:
        """Centro, en cm, de los cubitos con esos índices (de forma (n, 3))."""
        return self.origin + indices * self.size


@dataclass(frozen=True)
class Mesh:
    """Malla lista para escribir: posiciones en cm, colores lineales y triángulos."""

    positions: np.ndarray
    colors: np.ndarray
    triangles: np.ndarray


def voxelize(
    distance: sdf.DistanceFn,
    bounds: tuple[sdf.Vector3, sdf.Vector3],
    size: float,
) -> VoxelGrid:
    """Llena con cubitos de `size` cm lo que queda dentro de la figura.

    Hay una columna de cubitos centrada en x = 0, para que lo que va a pares quede
    igual a los dos lados, y el suelo (y = 0) es el borde de abajo de la primera fila.
    """
    low, high = np.asarray(bounds[0]), np.asarray(bounds[1])
    half_columns = int(np.ceil(max(-low[0], high[0]) / size))
    columns = np.arange(-half_columns, half_columns + 1)
    rows = np.arange(0, int(np.ceil(high[1] / size)))
    layers = np.arange(int(np.floor(low[2] / size)), int(np.ceil(high[2] / size)) + 1)
    origin = np.array([columns[0] * size, 0.5 * size, layers[0] * size])
    grid = np.stack(
        np.meshgrid(columns * size, (rows + 0.5) * size, layers * size, indexing="ij"),
        axis=-1,
    )
    inside = distance(grid.reshape(-1, 3).astype(np.float32)) < 0
    filled = np.zeros((len(columns) + 2, len(rows) + 2, len(layers) + 2), dtype=bool)
    filled[1:-1, 1:-1, 1:-1] = inside.reshape(len(columns), len(rows), len(layers))
    return VoxelGrid(filled, origin - size, size)


def build_mesh(
    grid: VoxelGrid,
    model: VoxelModel,
    *,
    sides: frozenset[tuple[int, int]] = ALL_SIDES,
    shadow_distance: sdf.DistanceFn | None = None,
    far_shadow_reach: float = FAR_SHADOW_REACH,
    only: np.ndarray | None = None,
    covered_by: VoxelGrid | None = None,
) -> Mesh:
    """Arma la malla de caras visibles con su color y la sombra de cada esquina.

    model debe tener distance(points) y color(points, spot_points). Con only salen
    solo las caras de esos cubitos, y con covered_by, solo las que tapa ese otro grupo
    de cubitos; los dos van en la misma grilla que grid.
    """
    filled = grid.filled
    voxels = np.argwhere(filled if only is None else filled & only)
    floor_row = 1
    shadow = model.distance if shadow_distance is None else shadow_distance
    positions, colors, triangles = [], [], []
    vertex_count = 0
    for axis in range(3):
        for sign in (1, -1):
            if (axis, sign) not in sides:
                continue
            normal = np.zeros(3, dtype=int)
            normal[axis] = sign
            open_face = ~_lookup(filled, voxels + normal)
            if covered_by is not None:
                open_face &= _lookup(covered_by.filled, voxels + normal)
            if axis == 1 and sign == -1:
                # Las caras de abajo de la primera fila tocan el suelo: no se ven.
                open_face &= voxels[:, 1] != floor_row
            face_voxels = voxels[open_face]
            if len(face_voxels) == 0:
                continue
            corners, corner_light = _face_corners(grid, face_voxels, axis, sign)
            face_color = _face_colors(grid, model, face_voxels, normal)
            far_light = _far_light(shadow, corners, normal, far_shadow_reach)
            light = corner_light * (1.0 - FAR_SHADOW_STRENGTH * (1.0 - far_light))
            linear = sdf.srgb_to_linear(face_color)[:, None, :] * light[..., None]
            positions.append(corners.reshape(-1, 3))
            colors.append(linear.reshape(-1, 3))
            triangles.append(_split_faces(light, vertex_count))
            vertex_count += corners.shape[0] * 4
    if not positions:
        return Mesh(
            np.empty((0, 3), dtype=np.float32),
            np.empty((0, 3), dtype=np.float64),
            np.empty((0, 3), dtype=np.int64),
        )
    return Mesh(
        np.concatenate(positions).astype(np.float32),
        np.concatenate(colors),
        np.concatenate(triangles),
    )


def merge_meshes(meshes: Sequence[Mesh]) -> Mesh:
    """Junta varias mallas en una."""
    starts = np.cumsum([0] + [len(mesh.positions) for mesh in meshes[:-1]])
    return Mesh(
        np.concatenate([mesh.positions for mesh in meshes]),
        np.concatenate([mesh.colors for mesh in meshes]),
        np.concatenate(
            [mesh.triangles + start for mesh, start in zip(meshes, starts, strict=True)]
        ),
    )


def _lookup(filled: np.ndarray, indices: np.ndarray) -> np.ndarray:
    return filled[indices[:, 0], indices[:, 1], indices[:, 2]]


def _face_corners(
    grid: VoxelGrid,
    face_voxels: np.ndarray,
    axis: int,
    sign: int,
) -> tuple[np.ndarray, np.ndarray]:
    """Las cuatro esquinas de cada cara y su brillo según los cubitos de alrededor."""
    first, second = _FACE_AXES[axis]
    steps = _CORNER_STEPS if sign == 1 else _CORNER_STEPS[::-1]
    normal = np.zeros(3, dtype=int)
    normal[axis] = sign
    centers = grid.centers(face_voxels)
    corners = np.empty((len(face_voxels), 4, 3))
    light = np.empty((len(face_voxels), 4))
    for corner, (step_first, step_second) in enumerate(steps):
        offset_first = np.zeros(3, dtype=int)
        offset_first[first] = step_first
        offset_second = np.zeros(3, dtype=int)
        offset_second[second] = step_second
        outside = face_voxels + normal
        side_first = _lookup(grid.filled, outside + offset_first)
        side_second = _lookup(grid.filled, outside + offset_second)
        diagonal = _lookup(grid.filled, outside + offset_first + offset_second)
        # Con los dos lados tapados, la esquina queda encerrada aunque la diagonal no.
        free = 3 - (
            side_first.astype(int) + side_second.astype(int) + diagonal.astype(int)
        )
        free = np.where(side_first & side_second, 0, free)
        light[:, corner] = CORNER_LIGHT[free]
        corners[:, corner] = centers + (normal + offset_first + offset_second) * (
            grid.size / 2
        )
    return corners, light


def _face_colors(
    grid: VoxelGrid,
    model: VoxelModel,
    face_voxels: np.ndarray,
    normal: np.ndarray,
) -> np.ndarray:
    """Color de cada cara: el de la piel más cercana al centro de la cara.

    Las manchas se deciden en el centro del cubito, para que sea de un solo tono.
    """
    centers = grid.centers(face_voxels).astype(np.float32)
    face_centers = centers + normal * (grid.size / 2)
    on_skin = sdf.project_to_surface(
        model.distance, face_centers.astype(np.float32), 2, max_step=grid.size
    )
    return model.color(on_skin, spot_points=centers)


def _far_light(
    distance: sdf.DistanceFn,
    corners: np.ndarray,
    normal: np.ndarray,
    reach: float,
) -> np.ndarray:
    """Cuánta luz llega de lejos a cada esquina, mirando hacia afuera de su cara."""
    flat = corners.reshape(-1, 3).astype(np.float32)
    normals = np.broadcast_to(normal.astype(np.float32), flat.shape)
    light = sdf.occlusion(distance, flat + normals * 0.1, normals, reach=reach)
    return light.reshape(corners.shape[:2])


def _split_faces(light: np.ndarray, first_vertex: int) -> np.ndarray:
    """Parte cada cara en dos triángulos.

    La diagonal no pasa por la esquina más oscura: si pasara, la sombra se estiraría
    a lo largo de toda la cara en vez de quedarse en su rincón.
    """
    base = first_vertex + 4 * np.arange(len(light))[:, None]
    through_first = light[:, 0] + light[:, 2] >= light[:, 1] + light[:, 3]
    along_02 = np.array([[0, 1, 2], [0, 2, 3]])
    along_13 = np.array([[1, 2, 3], [1, 3, 0]])
    chosen = np.where(through_first[:, None, None], along_02, along_13)
    return (base[:, :, None] + chosen).reshape(-1, 3)
