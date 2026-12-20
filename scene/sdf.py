"""Piezas para armar figuras con funciones de distancia con signo.

Una función de distancia con signo dice, para cada punto, a qué distancia está de la
piel de una figura: negativa adentro, cero en la piel y positiva afuera. De ella
salen los cubitos.

Las funciones reciben puntos como arreglos de numpy de forma (..., 3) y devuelven
arreglos de forma (...). Las medidas van en centímetros. Las fórmulas de las piezas son
las de Inigo Quilez (https://iquilezles.org/articles/distfunctions/).
"""

from collections.abc import Callable, Sequence

import numpy as np

type Vector3 = Sequence[float] | np.ndarray
type DistanceFn = Callable[[np.ndarray], np.ndarray]


def rotation(
    x_degrees: float = 0.0,
    y_degrees: float = 0.0,
    z_degrees: float = 0.0,
) -> np.ndarray:
    """Devuelve la matriz que gira primero en X, luego en Y y al final en Z.

    Cada columna es uno de los ejes de la pieza, visto desde afuera.
    """
    ax, ay, az = np.radians([x_degrees, y_degrees, z_degrees])
    turn_x = np.array(
        [[1, 0, 0], [0, np.cos(ax), -np.sin(ax)], [0, np.sin(ax), np.cos(ax)]]
    )
    turn_y = np.array(
        [[np.cos(ay), 0, np.sin(ay)], [0, 1, 0], [-np.sin(ay), 0, np.cos(ay)]]
    )
    turn_z = np.array(
        [[np.cos(az), -np.sin(az), 0], [np.sin(az), np.cos(az), 0], [0, 0, 1]]
    )
    return turn_z @ turn_y @ turn_x


def to_local(
    points: np.ndarray,
    center: Vector3,
    turn: np.ndarray | None = None,
) -> np.ndarray:
    """Pasa los puntos a las coordenadas de una pieza: su centro y sus ejes."""
    local = points - np.asarray(center, dtype=points.dtype)
    if turn is not None:
        local = local @ np.asarray(turn, dtype=points.dtype)
    return local


def mirror_x(points: np.ndarray) -> np.ndarray:
    """Refleja los puntos al lado de +X, para armar una sola vez lo que va a pares."""
    mirrored = points.copy()
    mirrored[..., 0] = np.abs(mirrored[..., 0])
    return mirrored


def sphere(points: np.ndarray, center: Vector3, radius: float) -> np.ndarray:
    """Distancia exacta a una esfera."""
    return np.linalg.norm(to_local(points, center), axis=-1) - radius


def ellipsoid(
    points: np.ndarray,
    center: Vector3,
    radii: Vector3,
    turn: np.ndarray | None = None,
) -> np.ndarray:
    """Distancia aproximada a un elipsoide: buena cerca de la piel, que lo que vale."""
    local = to_local(points, center, turn)
    radii = np.asarray(radii, dtype=points.dtype)
    k0 = np.linalg.norm(local / radii, axis=-1)
    k1 = np.linalg.norm(local / (radii * radii), axis=-1)
    # Justo en el centro la fórmula queda 0/0: ahí la distancia es el radio menor.
    safe_k1 = np.where(k1 > 1e-9, k1, 1.0)
    return np.where(k1 > 1e-9, k0 * (k0 - 1.0) / safe_k1, -radii.min())


def round_cone(
    points: np.ndarray,
    start: Vector3,
    end: Vector3,
    start_radius: float,
    end_radius: float,
) -> np.ndarray:
    """Distancia a una cápsula que se afina: dos esferas unidas por un cono tangente."""
    start = np.asarray(start, dtype=points.dtype)
    axis = np.asarray(end, dtype=points.dtype) - start
    length2 = float(axis @ axis)
    radius_change = start_radius - end_radius
    a2 = length2 - radius_change * radius_change
    from_start = points - start
    y = from_start @ axis
    z = y - length2
    x2 = np.sum((from_start * length2 - y[..., None] * axis) ** 2, axis=-1)
    y2 = y * y * length2
    z2 = z * z * length2
    k = np.sign(radius_change) * radius_change * radius_change * x2
    near_end = np.sqrt(x2 + z2) / length2 - end_radius
    near_start = np.sqrt(x2 + y2) / length2 - start_radius
    along_side = (np.sqrt(x2 * a2 / length2) + y * radius_change) / length2
    along_side = along_side - start_radius
    return np.where(
        np.sign(z) * a2 * z2 > k,
        near_end,
        np.where(np.sign(y) * a2 * y2 < k, near_start, along_side),
    )


def uneven_capsule_2d(
    u: np.ndarray,
    v: np.ndarray,
    bottom_radius: float,
    top_radius: float,
    height: float,
) -> np.ndarray:
    """Distancia en el plano a dos círculos unidos por tangentes: el de abajo en (0, 0).

    Sirve para la silueta de una oreja: ancha abajo y con la punta redondeada.
    """
    u = np.abs(u)
    b = (bottom_radius - top_radius) / height
    a = np.sqrt(1.0 - b * b)
    k = -b * u + a * v
    near_bottom = np.sqrt(u * u + v * v) - bottom_radius
    near_top = np.sqrt(u * u + (v - height) ** 2) - top_radius
    along_side = a * u + b * v - bottom_radius
    near_rest = np.where(k > a * height, near_top, along_side)
    return np.where(k < 0.0, near_bottom, near_rest)


def box(
    points: np.ndarray,
    low: Vector3,
    high: Vector3,
    radius: float = 0.0,
) -> np.ndarray:
    """Distancia exacta a una caja alineada a los ejes, con cantos redondeados."""
    low = np.asarray(low, dtype=points.dtype)
    high = np.asarray(high, dtype=points.dtype)
    center = (low + high) * 0.5
    half = (high - low) * 0.5 - radius
    delta = np.abs(points - center) - half
    outside = np.linalg.norm(np.maximum(delta, 0.0), axis=-1)
    inside = np.minimum(np.max(delta, axis=-1), 0.0)
    return outside + inside - radius


def turned_box(
    points: np.ndarray,
    center: Vector3,
    size: Vector3,
    turn: np.ndarray,
    radius: float = 0.0,
) -> np.ndarray:
    """Distancia exacta a una caja centrada en center y girada con turn.

    Si radius > 0, redondea los cantos como en box manteniendo su tamaño.
    """
    local = to_local(points, center, turn)
    half = np.asarray(size, dtype=points.dtype) * 0.5
    return box(local, -half, half, radius)


def cylinder(
    points: np.ndarray,
    base: Vector3,
    radius: float,
    height: float,
) -> np.ndarray:
    """Distancia exacta a un cilindro vertical, con la base en base y ese alto."""
    half_height = height * 0.5
    center = (base[0], base[1] + half_height, base[2])
    local = to_local(points, center)
    radial = np.hypot(local[..., 0], local[..., 2]) - radius
    vertical = np.abs(local[..., 1]) - half_height
    outside = np.hypot(np.maximum(radial, 0.0), np.maximum(vertical, 0.0))
    inside = np.minimum(np.maximum(radial, vertical), 0.0)
    return outside + inside


def torus(
    points: np.ndarray,
    center: Vector3,
    major_radius: float,
    minor_radius: float,
    axis: int = 1,
) -> np.ndarray:
    """Distancia exacta a un toro cuyo eje es axis (0 = X, 1 = Y, 2 = Z)."""
    if axis not in (0, 1, 2):
        raise ValueError(f"axis debe ser 0, 1 o 2, no {axis}")
    local = to_local(points, center)
    first, second = (index for index in range(3) if index != axis)
    ring = np.hypot(local[..., first], local[..., second]) - major_radius
    return np.hypot(ring, local[..., axis]) - minor_radius


def smooth_union(a: np.ndarray, b: np.ndarray, blend: float) -> np.ndarray:
    """Une dos figuras redondeando la juntura en un ancho de unos `blend` cm."""
    if blend <= 0:
        return np.minimum(a, b)
    h = np.maximum(blend - np.abs(a - b), 0.0) / blend
    return np.minimum(a, b) - h * h * blend * 0.25


def smooth_subtract(a: np.ndarray, b: np.ndarray, blend: float) -> np.ndarray:
    """Le quita la figura b a la figura a, con el borde redondeado."""
    return -smooth_union(-a, b, blend)


def round_intersection(a: np.ndarray, b: np.ndarray, radius: float) -> np.ndarray:
    """Lo común a dos figuras, con el canto redondeado con ese radio, en cm.

    Es la fórmula de hg_sdf (https://mercury.sexy/hg_sdf/): exacta cuando las dos
    pieles se cruzan en ángulo recto, como el borde y las caras de una lámina.
    """
    corner = np.hypot(np.maximum(a + radius, 0.0), np.maximum(b + radius, 0.0))
    return np.minimum(-radius, np.maximum(a, b)) + corner


def smoothstep(
    edge0: float | np.ndarray,
    edge1: float | np.ndarray,
    x: np.ndarray,
) -> np.ndarray:
    """Pasa de 0 a 1 sin saltos entre edge0 y edge1 (también si edge0 > edge1)."""
    t = np.clip((x - edge0) / (edge1 - edge0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def value_noise(points: np.ndarray, seed: int = 0) -> np.ndarray:
    """Ruido suave entre 0 y 1 que cambia de valor más o menos cada unidad.

    Siempre da lo mismo para el mismo punto y la misma semilla: el modelo no cambia
    entre una vez y otra.
    """
    cell = np.floor(points)
    fraction = points - cell
    weight = fraction * fraction * (3.0 - 2.0 * fraction)
    corner = cell.astype(np.int64)
    total = np.zeros(points.shape[:-1], dtype=points.dtype)
    for dx in (0, 1):
        wx = weight[..., 0] if dx else 1.0 - weight[..., 0]
        for dy in (0, 1):
            wy = weight[..., 1] if dy else 1.0 - weight[..., 1]
            for dz in (0, 1):
                wz = weight[..., 2] if dz else 1.0 - weight[..., 2]
                value = _hash_to_unit(
                    corner[..., 0] + dx, corner[..., 1] + dy, corner[..., 2] + dz, seed
                )
                total += (wx * wy * wz * value).astype(points.dtype)
    return total


def _hash_to_unit(
    i: np.ndarray,
    j: np.ndarray,
    k: np.ndarray,
    seed: int,
) -> np.ndarray:
    """Convierte tres enteros y una semilla en un número fijo entre 0 y 1."""
    # La semilla se mezcla con enteros de Python: numpy avisa si un número suelto
    # (no un arreglo) se desborda, y aquí el desborde es a propósito.
    seed_bits = np.uint64((seed * 0x27D4EB2F165667C5) & 0xFFFFFFFFFFFFFFFF)
    mixed = (
        i.astype(np.uint64) * np.uint64(0x9E3779B97F4A7C15)
        ^ j.astype(np.uint64) * np.uint64(0xC2B2AE3D27D4EB4F)
        ^ k.astype(np.uint64) * np.uint64(0x165667B19E3779F9)
        ^ seed_bits
    )
    mixed ^= mixed >> np.uint64(33)
    mixed *= np.uint64(0xFF51AFD7ED558CCD)
    mixed ^= mixed >> np.uint64(33)
    mixed *= np.uint64(0xC4CEB9FE1A85EC53)
    mixed ^= mixed >> np.uint64(33)
    return (mixed >> np.uint64(40)).astype(np.float64) / float(1 << 24)


def gradient(
    distance: DistanceFn,
    points: np.ndarray,
    step: float = 0.01,
) -> np.ndarray:
    """Pendiente de la función de distancia en cada punto, por diferencias centrales.

    Apunta hacia afuera de la piel; normalizada, es la normal de la superficie.
    """
    result = np.empty_like(points)
    for axis in range(3):
        offset = np.zeros(3, dtype=points.dtype)
        offset[axis] = step
        result[..., axis] = (distance(points + offset) - distance(points - offset)) / (
            2.0 * step
        )
    return result


def normalize(vectors: np.ndarray) -> np.ndarray:
    """Devuelve los vectores con largo 1 (los nulos quedan en cero)."""
    length = np.linalg.norm(vectors, axis=-1, keepdims=True)
    return vectors / np.maximum(length, 1e-12)


def project_to_surface(
    distance: DistanceFn,
    points: np.ndarray,
    iterations: int = 3,
    max_step: float | None = None,
) -> np.ndarray:
    """Lleva cada punto a la piel siguiendo la pendiente de la función.

    max_step limita cuánto se mueve un punto en cada paso, para que un punto cerca de
    una pieza delgada no salte a la piel de otra.
    """
    projected = points.copy()
    for _ in range(iterations):
        value = distance(projected)
        slope = gradient(distance, projected)
        slope2 = np.maximum(np.sum(slope * slope, axis=-1), 1e-12)
        move = (value / slope2)[..., None] * slope
        if max_step is not None:
            length = np.linalg.norm(move, axis=-1, keepdims=True)
            move *= np.minimum(1.0, max_step / np.maximum(length, 1e-12))
        projected -= move
    return projected


def occlusion(
    distance: DistanceFn,
    points: np.ndarray,
    normals: np.ndarray,
    reach: float = 3.0,
    samples: int = 5,
) -> np.ndarray:
    """Cuánta luz del ambiente llega a cada punto de la piel: 1 sin tapar, 0 tapado.

    Mira la distancia a la figura a lo largo de la normal: si a una distancia h de la
    piel la función vale menos que h, otra parte de la figura está cerca y tapa la luz.
    """
    hidden = np.zeros(points.shape[:-1], dtype=points.dtype)
    total_weight = 0.0
    for index in range(samples):
        height = reach * (index + 1) / samples
        weight = 0.75**index
        value = distance(points + normals * height)
        hidden += weight * np.clip((height - value) / height, 0.0, 1.0)
        total_weight += weight
    return 1.0 - hidden / total_weight


def mix_colors(
    first: np.ndarray,
    second: np.ndarray,
    amount: float | np.ndarray,
) -> np.ndarray:
    """Mezcla dos colores: amount 0 deja el primero y 1 deja el segundo."""
    amount = np.asarray(amount)[..., None]
    return first + (second - first) * amount


def srgb_to_linear(color: Vector3) -> np.ndarray:
    """Convierte colores sRGB (los de un #rrggbb, de 0 a 1) a luz lineal."""
    color = np.asarray(color, dtype=np.float64)
    return np.where(color <= 0.04045, color / 12.92, ((color + 0.055) / 1.055) ** 2.4)


def hex_color(code: str) -> np.ndarray:
    """Convierte '#rrggbb' en tres números sRGB de 0 a 1."""
    code = code.lstrip("#")
    return np.array([int(code[index : index + 2], 16) / 255 for index in (0, 2, 4)])
