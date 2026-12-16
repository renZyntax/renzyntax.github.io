"""La malla lisa de una figura, con el método «surface nets», y las piezas de los ojos.

La función de distancia se mide en una rejilla de puntos. Cada celda que la piel
atraviesa (con esquinas adentro y afuera) lleva un vértice, en el promedio de los
puntos donde la piel corta sus aristas; después, ese vértice se empuja hasta la piel
con la pendiente de la función. Cada arista de la rejilla que la piel corta se vuelve
un cuadrilátero que une los vértices de las cuatro celdas que la rodean.

La sombra también sale de la función: si cerca de un punto, hacia afuera de la piel,
la figura vuelve a aparecer (bajo el mentón, entre las patas), a ese punto le llega
menos luz.

Este módulo también corre dentro de Blender (ver scene/blender_smooth.py): no uses
nada que no esté en Python 3.13 ni en numpy 2.3.
"""

import numpy as np

from scene import sdf

# Puntos que se miden de una vez: con todos juntos, numpy pediría varios GB.
CHUNK_POINTS = 250_000
# Pasos con los que cada vértice se acerca a la piel.
PROJECTION_STEPS = 4
# Cuánto oscurece la sombra del ambiente (0 nada, 1 hasta el negro) y hasta qué
# distancia, en cm, se busca lo que tapa la luz.
SHADOW_STRENGTH = 0.5
SHADOW_REACH = 3.0

# Las ocho esquinas de una celda y sus doce aristas, como pares de esquinas.
_CORNERS = np.array([(x, y, z) for x in (0, 1) for y in (0, 1) for z in (0, 1)])
_EDGES = [
    (first, second)
    for first in range(8)
    for second in range(first + 1, 8)
    if np.abs(_CORNERS[first] - _CORNERS[second]).sum() == 1
]
# Para cada eje, los otros dos en el orden en que su producto vectorial da el primero.
_FACE_AXES = {0: (1, 2), 1: (2, 0), 2: (0, 1)}


class FigureTooBigError(ValueError):
    """La figura toca el borde de la caja donde se mide: hay que agrandarla."""


def sample(distance, bounds, size):
    """Mide la función en una rejilla de puntos separados `size` cm que cubre bounds.

    Hay un plano de puntos en x = 0, para que lo que va a pares quede igual a los dos
    lados. Devuelve los valores, de forma (nx, ny, nz), y la posición del primero.
    """
    low = np.asarray(bounds[0], dtype=np.float64)
    high = np.asarray(bounds[1], dtype=np.float64)
    half_columns = int(np.ceil(max(-low[0], high[0]) / size))
    axes = [
        np.arange(-half_columns, half_columns + 1) * size,
        np.arange(np.floor(low[1] / size), np.ceil(high[1] / size) + 1) * size,
        np.arange(np.floor(low[2] / size), np.ceil(high[2] / size) + 1) * size,
    ]
    grid = np.meshgrid(*axes, indexing="ij")
    points = np.stack(grid, axis=-1).reshape(-1, 3).astype(np.float32)
    values = np.concatenate(
        [
            distance(points[start : start + CHUNK_POINTS])
            for start in range(0, len(points), CHUNK_POINTS)
        ]
    )
    origin = np.array([axis[0] for axis in axes])
    return values.reshape([len(axis) for axis in axes]), origin


def surface_nets(distance, bounds, size):
    """Malla de la piel de la figura, medida en una rejilla de `size` cm.

    Devuelve las posiciones de los vértices, en cm, y los triángulos, con sus vértices
    en sentido antihorario vistos desde afuera.
    """
    values, origin = sample(distance, bounds, size)
    inside = values < 0
    if _touches_border(inside):
        raise FigureTooBigError("La figura toca el borde de la caja: agrándala.")
    cell_vertex, positions = _cell_vertices(values, inside)
    positions = origin + positions * size
    positions = sdf.project_to_surface(
        distance, positions, PROJECTION_STEPS, max_step=size
    )
    quads = _quads(inside, cell_vertex)
    return positions, _split_quads(quads, positions)


def normals(distance, positions):
    """Normal de la piel en cada punto: la pendiente de la función, de largo 1."""
    return sdf.normalize(sdf.gradient(distance, positions))


def shade(
    distance,
    positions,
    surface_normals,
    colors,
    reach=SHADOW_REACH,
    strength=SHADOW_STRENGTH,
):
    """Pasa los colores sRGB a luz lineal y les pone la sombra del ambiente."""
    light = sdf.occlusion(distance, positions, surface_normals, reach=reach)
    light = 1.0 - strength * (1.0 - light)
    return sdf.srgb_to_linear(colors) * light[..., None]


def sphere_cap(center, turn, radius, max_angle_degrees, rings, segments):
    """Casquete de esfera que mira hacia el eje w de la pieza: el frente del ojo.

    turn trae los ejes de la pieza (u, v, w) en sus columnas, como en sdf.to_local.
    Devuelve posiciones en cm y triángulos en sentido antihorario vistos desde afuera.
    """
    angles = np.radians(max_angle_degrees) * np.arange(1, rings + 1) / rings
    around = 2 * np.pi * np.arange(segments) / segments
    ring_points = np.stack(
        [
            np.sin(angles)[:, None] * np.cos(around),
            np.sin(angles)[:, None] * np.sin(around),
            np.broadcast_to(np.cos(angles)[:, None], (rings, segments)),
        ],
        axis=-1,
    )
    local = radius * np.vstack([[0.0, 0.0, 1.0], ring_points.reshape(-1, 3)])

    def vertex(ring, step):
        return 1 + ring * segments + step % segments

    steps = np.arange(segments)
    triangles = [
        np.stack([np.zeros(segments, int), vertex(0, steps), vertex(0, steps + 1)], 1)
    ]
    for ring in range(rings - 1):
        corners = [
            vertex(ring, steps),
            vertex(ring + 1, steps),
            vertex(ring + 1, steps + 1),
            vertex(ring, steps + 1),
        ]
        triangles.append(np.stack([corners[0], corners[1], corners[2]], 1))
        triangles.append(np.stack([corners[0], corners[2], corners[3]], 1))
    return _to_world(local, center, turn), np.concatenate(triangles)


def oval_on_sphere(center, turn, radius, half_width, half_height, top, rows):
    """Óvalo vertical pegado a una esfera: la pupila.

    Su contorno es un óvalo de semiejes half_width y half_height en el plano u-v de la
    pieza, cortado arriba en v = top: lo de más arriba quedaría bajo el párpado. Las
    filas van a pasos iguales de ángulo, no de altura, para que abajo quede redondo y
    no en punta.
    Devuelve posiciones en cm y triángulos en sentido antihorario vistos desde afuera.
    """
    top_angle = np.arccos(np.clip(-top / half_height, -1.0, 1.0))
    angles = np.linspace(0.0, top_angle, rows + 1)[1:]
    heights = -half_height * np.cos(angles)
    widths = half_width * np.sin(angles)
    # La punta de abajo es un solo vértice; cada fila de arriba tiene tres.
    u = np.concatenate([[0.0], np.stack([-widths, 0 * widths, widths], 1).ravel()])
    v = np.concatenate([[-half_height], np.repeat(heights, 3)])
    w = np.sqrt(np.maximum(radius * radius - u * u - v * v, 0.0))
    local = np.stack([u, v, w], axis=-1)

    def vertex(row, column):
        return 1 + 3 * row + column

    triangles = [[0, vertex(0, 2), vertex(0, 1)], [0, vertex(0, 1), vertex(0, 0)]]
    for row in range(rows - 1):
        for column in (0, 1):
            corners = [
                vertex(row, column),
                vertex(row, column + 1),
                vertex(row + 1, column + 1),
                vertex(row + 1, column),
            ]
            triangles.append([corners[0], corners[1], corners[2]])
            triangles.append([corners[0], corners[2], corners[3]])
    return _to_world(local, center, turn), np.array(triangles)


def _to_world(local, center, turn):
    """Pasa puntos de las coordenadas de una pieza a las de la figura."""
    return np.asarray(center) + local @ np.asarray(turn).T


def _touches_border(inside):
    """True si algún punto del borde de la rejilla queda dentro de la figura."""
    return any(
        inside.take(index, axis=axis).any() for axis in range(3) for index in (0, -1)
    )


def _cell_vertices(values, inside):
    """Un vértice por cada celda que la piel atraviesa, en unidades de la rejilla.

    Devuelve el índice del vértice de cada celda (-1 si no tiene) y las posiciones.
    """
    nx, ny, nz = values.shape
    corners_inside = np.zeros((nx - 1, ny - 1, nz - 1), dtype=np.int8)
    for x, y, z in _CORNERS:
        corners_inside += inside[x : nx - 1 + x, y : ny - 1 + y, z : nz - 1 + z]
    cells = np.argwhere((corners_inside > 0) & (corners_inside < 8))
    cell_vertex = np.full(corners_inside.shape, -1, dtype=np.int64)
    cell_vertex[tuple(cells.T)] = np.arange(len(cells))

    total = np.zeros((len(cells), 3))
    crossings = np.zeros(len(cells))
    for first, second in _EDGES:
        start = cells + _CORNERS[first]
        end = cells + _CORNERS[second]
        start_value = values[tuple(start.T)].astype(np.float64)
        end_value = values[tuple(end.T)].astype(np.float64)
        crosses = (start_value < 0) != (end_value < 0)
        # Dónde la función pasa por cero entre las dos esquinas, en línea recta.
        t = start_value[crosses] / (start_value[crosses] - end_value[crosses])
        total[crosses] += start[crosses] + t[:, None] * (end[crosses] - start[crosses])
        crossings[crosses] += 1
    return cell_vertex, total / crossings[:, None]


def _quads(inside, cell_vertex):
    """Un cuadrilátero por cada arista de la rejilla que la piel corta.

    Sus vértices van en sentido antihorario vistos desde afuera de la figura.
    """
    quads = []
    for axis, (side, up) in _FACE_AXES.items():
        lower = [slice(None)] * 3
        upper = [slice(None)] * 3
        lower[axis] = slice(0, -1)
        upper[axis] = slice(1, None)
        starts_inside = inside[tuple(lower)]
        edges = np.argwhere(starts_inside != inside[tuple(upper)])
        # Las cuatro celdas que comparten la arista, en sentido antihorario visto
        # desde +axis. Como la figura no toca el borde, todas existen.
        around = []
        for side_step, up_step in ((1, 1), (0, 1), (0, 0), (1, 0)):
            cell = edges.copy()
            cell[:, side] -= side_step
            cell[:, up] -= up_step
            around.append(cell_vertex[tuple(cell.T)])
        quad = np.stack(around, axis=1)
        # Si la arista sale de afuera hacia adentro, la piel mira hacia -axis.
        flipped = ~starts_inside[tuple(edges.T)]
        quad[flipped] = quad[flipped, ::-1]
        quads.append(quad)
    return np.concatenate(quads)


def _split_quads(quads, positions):
    """Parte cada cuadrilátero en dos triángulos por su diagonal más corta."""
    first = np.linalg.norm(positions[quads[:, 0]] - positions[quads[:, 2]], axis=1)
    second = np.linalg.norm(positions[quads[:, 1]] - positions[quads[:, 3]], axis=1)
    along_first = quads[:, [[0, 1, 2], [0, 2, 3]]]
    along_second = quads[:, [[1, 2, 3], [1, 3, 0]]]
    triangles = np.where((first <= second)[:, None, None], along_first, along_second)
    return triangles.reshape(-1, 3)
