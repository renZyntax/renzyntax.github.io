"""Juego de piezas para armar muebles y objetos del cuarto en cubitos.

Cada `Part` describe una figura elemental en coordenadas del cuarto (cm), con su color
y la caja que la contiene. Una `Piece` reúne varias partes con un mismo tamaño de
cubito y expone `distance` y `color` en coordenadas propias, como pide `voxels`.
"""

import math
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from scene import sdf, voxels

type Point3 = tuple[float, float, float]
type ColorFn = Callable[[np.ndarray, np.ndarray], np.ndarray]
type Color = np.ndarray | tuple[float, float, float] | ColorFn


@dataclass(frozen=True)
class Part:
    """Figura elemental en coordenadas del cuarto (cm), con su color y su caja."""

    distance: Callable[[np.ndarray], np.ndarray]
    color: Color
    low: Point3
    high: Point3


@dataclass(frozen=True)
class Piece:
    """Objeto del cuarto formado por varias partes con un mismo cubito."""

    name: str
    parts: tuple[Part, ...]
    voxel_size: float
    sides: frozenset[tuple[int, int]] = voxels.CAMERA_SIDES
    # Para que dos piezas usen los mismos cubitos, una toma el origen de la otra.
    anchor: Point3 | None = None

    @property
    def origin(self) -> Point3:
        """Posición en el cuarto (cm) donde va el (0, 0, 0) de la pieza."""
        if self.anchor is not None:
            return self.anchor
        low_x = min(part.low[0] for part in self.parts)
        high_x = max(part.high[0] for part in self.parts)
        low_y = min(part.low[1] for part in self.parts)
        low_z = min(part.low[2] for part in self.parts)
        high_z = max(part.high[2] for part in self.parts)
        size = self.voxel_size
        center_x = (low_x + high_x) * 0.5
        center_z = (low_z + high_z) * 0.5
        return (
            (math.floor(center_x / size) + 0.5) * size,
            float(low_y),
            (math.floor(center_z / size) + 0.5) * size,
        )

    @property
    def bounds(self) -> tuple[Point3, Point3]:
        """Caja de la pieza en coordenadas propias, con un cubito de margen."""
        origin_x, origin_y, origin_z = self.origin
        margin = self.voxel_size
        low = (
            min(part.low[0] for part in self.parts) - origin_x - margin,
            min(part.low[1] for part in self.parts) - origin_y - margin,
            min(part.low[2] for part in self.parts) - origin_z - margin,
        )
        high = (
            max(part.high[0] for part in self.parts) - origin_x + margin,
            max(part.high[1] for part in self.parts) - origin_y + margin,
            max(part.high[2] for part in self.parts) - origin_z + margin,
        )
        return low, high

    def distance(self, points: np.ndarray) -> np.ndarray:
        """Menor distancia a sus partes, con puntos en coordenadas de la pieza."""
        room_points = points + np.asarray(self.origin, dtype=points.dtype)
        result = self.parts[0].distance(room_points)
        for part in self.parts[1:]:
            result = np.minimum(result, part.distance(room_points))
        return result

    def color(
        self,
        points: np.ndarray,
        spot_points: np.ndarray | None = None,
    ) -> np.ndarray:
        """Color sRGB (0 a 1) de la parte más cercana a cada punto."""
        if spot_points is None:
            spot_points = points
        origin = np.asarray(self.origin, dtype=points.dtype)
        room_points = points + origin
        room_spots = spot_points + origin
        best_distance = self.parts[0].distance(room_points)
        chosen = np.zeros(points.shape[:-1], dtype=np.intp)
        for index, part in enumerate(self.parts[1:], start=1):
            part_distance = part.distance(room_points)
            closer = part_distance < best_distance
            best_distance = np.where(closer, part_distance, best_distance)
            chosen = np.where(closer, index, chosen)
        colors = np.zeros((*points.shape[:-1], 3), dtype=np.float64)
        for index, part in enumerate(self.parts):
            mask = chosen == index
            if not np.any(mask):
                continue
            if callable(part.color):
                colors[mask] = part.color(room_points[mask], room_spots[mask])
            else:
                colors[mask] = np.asarray(part.color, dtype=np.float64)
        return colors


def _point(coords: sdf.Vector3) -> Point3:
    return float(coords[0]), float(coords[1]), float(coords[2])


def box_part(
    low: sdf.Vector3,
    high: sdf.Vector3,
    color: Color,
    radius: float = 0.0,
) -> Part:
    """Parte con forma de caja alineada a los ejes, en cm del cuarto."""
    low_corner = _point(low)
    high_corner = _point(high)

    def distance(points: np.ndarray) -> np.ndarray:
        return sdf.box(points, low_corner, high_corner, radius)

    return Part(distance=distance, color=color, low=low_corner, high=high_corner)


def turned_box_part(
    center: sdf.Vector3,
    size: sdf.Vector3,
    turn: np.ndarray,
    color: Color,
    radius: float = 0.0,
) -> Part:
    """Parte con forma de caja centrada en center y girada con turn."""
    center_point = _point(center)
    size_values = _point(size)
    turn_matrix = np.asarray(turn, dtype=np.float64)
    extent = np.abs(turn_matrix) @ (np.asarray(size_values) * 0.5)
    low_corner = _point(np.asarray(center_point) - extent)
    high_corner = _point(np.asarray(center_point) + extent)

    def distance(points: np.ndarray) -> np.ndarray:
        return sdf.turned_box(points, center_point, size_values, turn_matrix, radius)

    return Part(distance=distance, color=color, low=low_corner, high=high_corner)


def cylinder_part(
    base: sdf.Vector3,
    radius: float,
    height: float,
    color: Color,
) -> Part:
    """Parte con forma de cilindro vertical desde base hasta base[1] + height."""
    base_point = _point(base)
    low_corner = (base_point[0] - radius, base_point[1], base_point[2] - radius)
    high_corner = (
        base_point[0] + radius,
        base_point[1] + height,
        base_point[2] + radius,
    )

    def distance(points: np.ndarray) -> np.ndarray:
        return sdf.cylinder(points, base_point, radius, height)

    return Part(distance=distance, color=color, low=low_corner, high=high_corner)


def cone_part(
    start: sdf.Vector3,
    end: sdf.Vector3,
    start_radius: float,
    end_radius: float,
    color: Color,
) -> Part:
    """Parte con forma de cápsula cónica (dos esferas unidas por un cono)."""
    start_point = _point(start)
    end_point = _point(end)
    start_arr = np.asarray(start_point)
    end_arr = np.asarray(end_point)
    low_corner = _point(np.minimum(start_arr - start_radius, end_arr - end_radius))
    high_corner = _point(np.maximum(start_arr + start_radius, end_arr + end_radius))

    def distance(points: np.ndarray) -> np.ndarray:
        return sdf.round_cone(points, start_point, end_point, start_radius, end_radius)

    return Part(distance=distance, color=color, low=low_corner, high=high_corner)


def capsule_part(
    start: sdf.Vector3,
    end: sdf.Vector3,
    radius: float,
    color: Color,
) -> Part:
    """Parte con forma de cápsula: dos esferas iguales unidas por un cilindro."""
    return cone_part(start, end, radius, radius, color)


def sphere_part(center: sdf.Vector3, radius: float, color: Color) -> Part:
    """Parte con forma de esfera."""
    center_point = _point(center)
    low_corner = _point(np.asarray(center_point) - radius)
    high_corner = _point(np.asarray(center_point) + radius)

    def distance(points: np.ndarray) -> np.ndarray:
        return sdf.sphere(points, center_point, radius)

    return Part(distance=distance, color=color, low=low_corner, high=high_corner)


def ellipsoid_part(center: sdf.Vector3, radii: sdf.Vector3, color: Color) -> Part:
    """Parte con forma de elipsoide alineado a los ejes."""
    center_point = _point(center)
    radii_values = _point(radii)
    low_corner = _point(np.asarray(center_point) - np.asarray(radii_values))
    high_corner = _point(np.asarray(center_point) + np.asarray(radii_values))

    def distance(points: np.ndarray) -> np.ndarray:
        return sdf.ellipsoid(points, center_point, radii_values)

    return Part(distance=distance, color=color, low=low_corner, high=high_corner)


def torus_part(
    center: sdf.Vector3,
    major_radius: float,
    minor_radius: float,
    color: Color,
    axis: int = 1,
) -> Part:
    """Parte con forma de toro cuyo eje es axis (0 = X, 1 = Y, 2 = Z)."""
    if axis not in (0, 1, 2):
        raise ValueError(f"axis debe ser 0, 1 o 2, no {axis}")
    center_point = _point(center)
    outer = major_radius + minor_radius
    extents = np.array([minor_radius if i == axis else outer for i in range(3)])
    low_corner = _point(np.asarray(center_point) - extents)
    high_corner = _point(np.asarray(center_point) + extents)

    def distance(points: np.ndarray) -> np.ndarray:
        return sdf.torus(points, center_point, major_radius, minor_radius, axis)

    return Part(distance=distance, color=color, low=low_corner, high=high_corner)


def carve(part: Part, hole: Part | Callable[[np.ndarray], np.ndarray]) -> Part:
    """Devuelve la parte sin el hueco; conserva la caja y el color de la parte."""
    hole_distance = hole.distance if isinstance(hole, Part) else hole

    def distance(points: np.ndarray) -> np.ndarray:
        return np.maximum(part.distance(points), -hole_distance(points))

    return Part(distance=distance, color=part.color, low=part.low, high=part.high)
