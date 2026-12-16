"""Pinta la textura de una malla con los colores de la figura, píxel por píxel.

La malla simplificada tiene pocos vértices: si el color va en ellos, una mancha más
chica que un triángulo se estira o desaparece. Con una textura, cada píxel lleva el
color del punto de la malla que le toca, calculado con la misma función que la forma,
con su sombra ya puesta.

Las coordenadas de textura van de 0 a 1, con v hacia arriba, como en Blender: la fila
0 de la imagen es la de abajo. Este módulo también corre dentro de Blender: no uses
nada que no esté en Python 3.13 ni en numpy 2.3.
"""

import numpy as np

from scene import sdf, surface

# Píxeles que se extiende el borde de cada isla de la textura hacia el vacío.
PADDING_STEPS = 16
_NEIGHBORS = ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1))


def paint(model, positions, normals, triangles, uvs, size):
    """Textura sRGB (size, size, 3), de 0 a 1, con el color y la sombra de la figura.

    positions y normals son los de los vértices (en cm); triangles, sus índices; uvs,
    las coordenadas de textura de las tres esquinas de cada triángulo, (n, 3, 2).
    """
    rows, columns, owners, weights = rasterize(uvs, size)
    corners = triangles[owners]
    points = np.einsum("mk,mkd->md", weights, positions[corners])
    point_normals = sdf.normalize(np.einsum("mk,mkd->md", weights, normals[corners]))
    linear = surface.shade(model.distance, points, point_normals, model.color(points))
    image = np.zeros((size, size, 3))
    filled = np.zeros((size, size), dtype=bool)
    image[rows, columns] = sdf.linear_to_srgb(linear)
    filled[rows, columns] = True
    return pad(image, filled, PADDING_STEPS)


def rasterize(uvs, size):
    """Qué triángulo cubre el centro de cada píxel, y con qué pesos baricéntricos.

    Devuelve las filas y columnas de los píxeles cubiertos, el triángulo de cada uno
    y sus tres pesos, (m, 3), que suman 1.
    """
    # En estas unidades, el centro de cada píxel cae en un número entero.
    corners = uvs * size - 0.5
    low = np.clip(np.floor(corners.min(axis=1)).astype(int), 0, size - 1)
    high = np.clip(np.ceil(corners.max(axis=1)).astype(int), 0, size - 1)
    rows, columns, owners, weights = [], [], [], []
    for index, (a, b, c) in enumerate(corners):
        area = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(area) < 1e-12:
            continue
        x, y = np.meshgrid(
            np.arange(low[index, 0], high[index, 0] + 1),
            np.arange(low[index, 1], high[index, 1] + 1),
        )
        weight_a = ((b[1] - c[1]) * (x - c[0]) + (c[0] - b[0]) * (y - c[1])) / area
        weight_b = ((c[1] - a[1]) * (x - c[0]) + (a[0] - c[0]) * (y - c[1])) / area
        weight_c = 1.0 - weight_a - weight_b
        inside = (weight_a >= 0) & (weight_b >= 0) & (weight_c >= 0)
        if not inside.any():
            continue
        rows.append(y[inside])
        columns.append(x[inside])
        owners.append(np.full(inside.sum(), index))
        weights.append(
            np.stack([weight_a[inside], weight_b[inside], weight_c[inside]], 1)
        )
    return (
        np.concatenate(rows),
        np.concatenate(columns),
        np.concatenate(owners),
        np.concatenate(weights),
    )


def pad(image, filled, steps):
    """Extiende el borde de cada isla de la textura `steps` píxeles hacia el vacío.

    Sin esto, al achicarse la textura en pantalla, el vacío entre islas se mezcla
    con sus bordes y se ven costuras. Lo que sigue vacío toma el color promedio.
    """
    image = image.copy()
    filled = filled.copy()
    height, width = filled.shape
    for _ in range(steps):
        padded_image = np.pad(image, ((1, 1), (1, 1), (0, 0)))
        padded_filled = np.pad(filled, 1)
        total = np.zeros_like(image)
        count = np.zeros(filled.shape)
        for row_step, column_step in _NEIGHBORS:
            window = (
                slice(1 + row_step, 1 + row_step + height),
                slice(1 + column_step, 1 + column_step + width),
            )
            neighbor_filled = padded_filled[window]
            total += padded_image[window] * neighbor_filled[..., None]
            count += neighbor_filled
        grow = ~filled & (count > 0)
        if not grow.any():
            break
        image[grow] = total[grow] / count[grow][:, None]
        filled |= grow
    image[~filled] = image[filled].mean(axis=0)
    return image
