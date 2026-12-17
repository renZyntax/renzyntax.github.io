"""Logos de tecnologías que van pegados sobre los cubos de Habilidades del cuarto.

Cada logo va como un decal: una malla plana con su PNG como textura, puesta 1 mm
delante de la cara del cubo, en vez de dibujarlo con cubitos. Así mantiene el dibujo
nítido y recibe la misma sombra horneada que su cubo.
"""

import math
import struct
from pathlib import Path

import numpy as np

from scene import gltf, room, sdf, voxels

LOGO_DIR = Path(__file__).resolve().parent / "logos"
# El lado más largo del logo: deja 2 cm de margen (un cubito) en un cubo de 12 cm.
LOGO_SIZE_CM = 8.0
# Cuánto va el logo delante de la cara de su cubo.
LOGO_GAP_CM = 0.1
# El lado máximo de una celda: así la sombra cambia al paso de los cubitos de 2 cm.
MAX_CELL_CM = 2.0


def read_png_size(png: bytes) -> tuple[int, int]:
    """Devuelve (ancho, alto) en píxeles leyendo el encabezado IHDR del PNG."""
    if (
        len(png) < 24
        or not png.startswith(b"\x89PNG\r\n\x1a\n")
        or png[12:16] != b"IHDR"
    ):
        raise ValueError("no es un PNG")
    width, height = struct.unpack(">II", png[16:24])
    return width, height


def _build_logo_decal(
    cube: tuple[int, int, int, int],
    name: str,
    origin: np.ndarray,
) -> gltf.Decal:
    """Arma el decal de un logo sobre la cara de adelante de su cubo."""
    x0, x1, y0, y1 = cube
    png = (LOGO_DIR / f"{name}.png").read_bytes()
    pixel_width, pixel_height = read_png_size(png)
    longest = max(pixel_width, pixel_height)
    width = LOGO_SIZE_CM * pixel_width / longest
    height = LOGO_SIZE_CM * pixel_height / longest

    center_x = (x0 + x1) / 2
    center_y = (y0 + y1) / 2
    left = center_x - width / 2
    top = center_y + height / 2
    z = room.SKILL_CUBE_Z[1] + LOGO_GAP_CM

    columns = math.ceil(width / MAX_CELL_CM)
    rows = math.ceil(height / MAX_CELL_CM)
    room_positions = np.array(
        [
            (left + width * col / columns, top - height * row / rows, z)
            for row in range(rows + 1)
            for col in range(columns + 1)
        ],
        dtype=np.float64,
    )
    uvs = np.array(
        [
            (col / columns, row / rows)
            for row in range(rows + 1)
            for col in range(columns + 1)
        ],
        dtype=np.float64,
    )

    stride = columns + 1
    triangles = []
    for row in range(rows):
        for col in range(columns):
            tl = row * stride + col
            tr = tl + 1
            bl = tl + stride
            br = bl + 1
            triangles.append((tl, bl, br))
            triangles.append((tl, br, tr))

    face_points = room_positions.copy()
    face_points[:, 2] = room.SKILL_CUBE_Z[1]
    normals = np.broadcast_to(np.array([0.0, 0.0, 1.0]), face_points.shape)
    far = sdf.occlusion(
        room.scene_distance,
        face_points + normals * 0.1,
        normals,
        reach=room.ROOM_SHADOW_REACH,
    )
    light = 1.0 - voxels.FAR_SHADOW_STRENGTH * (1.0 - far)

    return gltf.Decal(
        name=f"logo-{name}",
        positions=room_positions - origin,
        uvs=uvs,
        light=light,
        triangles=np.array(triangles, dtype=np.int64),
        png=png,
    )


def build_logo_decals(origin: tuple[float, float, float]) -> tuple[gltf.Decal, ...]:
    """Devuelve los seis decals de los logos en coordenadas de la pieza (cm)."""
    origin_array = np.asarray(origin, dtype=np.float64)
    return tuple(
        _build_logo_decal(cube, name, origin_array)
        for cube, name in zip(room.SKILL_CUBES, room.SKILL_LOGOS, strict=True)
    )
