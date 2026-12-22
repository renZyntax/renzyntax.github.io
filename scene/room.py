"""Medidas, colores y piezas del cuarto en cubitos.

Todas las medidas van en centímetros: el piso está en y = 0, la pared del fondo en
z = 0 y la pared izquierda en x = 0. El cuarto queda en x > 0, y > 0, z > 0.
"""

import functools
import itertools
import math
from typing import cast

import numpy as np

from scene import pieces, sdf, stella, voxels

# Medidas generales del cuarto y alcance de sombra (cm).
ROOM_WIDTH = 300
ROOM_DEPTH = 260
WALL_HEIGHT = 230
WALL_THICKNESS = 10
DESK_TOP = 76
ROOM_SHADOW_REACH = 12.0

# Posición, giro y escala de Stella dentro del cuarto.
STELLA_POSITION = (180.0, 0.0, 180.0)
STELLA_TURN_DEGREES = 45.0
STELLA_SCALE = 1.5
STELLA_TURN = sdf.rotation(y_degrees=STELLA_TURN_DEGREES)

# La lámpara (cm): la base va a la mitad del lado derecho de la mesa. Su pantalla sale
# de LAMP_HEAD y mira a LAMP_TARGET, en la mesa, entre el teclado y el mouse: si mirara
# al borde de adelante, su luz caería al piso.
LAMP_ELBOW = (184.0, 114.0, 36.0)
LAMP_HEAD = (166.0, 110.0, 40.0)
LAMP_TARGET = (140.0, float(DESK_TOP), 48.0)

# Eje de la taza (x, z): a la derecha del mouse. Ahí el brazo derecho la alcanza sin
# estirarse del todo y, desde la cámara, la taza no tapa el mouse.
MUG_AXIS = (161, 60)

# Lo que se mueve no pinta su sombra en lo demás: se quedaría ahí cuando se va. La de la
# taza la pone room.js, y va con ella.
MOVING_PIECES = frozenset({"mug"})

# Colores sRGB (de 0 a 1) de cada elemento del cuarto.
FLOOR_TONES = np.array(
    [
        sdf.hex_color("#b98d61"),
        sdf.hex_color("#ad8257"),
        sdf.hex_color("#c29669"),
    ]
)
FLOOR_PATTERN = np.array([0, 2, 1, 1, 0, 2, 0, 1, 2])
EDGE_COLOR = sdf.hex_color("#b9ad9b")
WALL_COLOR = sdf.hex_color("#e6dfd2")
BASEBOARD_COLOR = sdf.hex_color("#d2c8b7")
WINDOW_COLOR = sdf.hex_color("#f1eee8")
WINDOW_GLASS_COLOR = sdf.hex_color("#9cc6e4")
FRAME_COLOR = sdf.hex_color("#2b2b2b")
PAPER_COLOR = sdf.hex_color("#f4f1ea")
SEAL_COLOR = sdf.hex_color("#c9a64a")
DESK_TOP_COLOR = sdf.hex_color("#c8a27a")
DESK_LEG_COLOR = sdf.hex_color("#2a2a2d")
LAMP_COLOR = sdf.hex_color("#2b2b2f")
LAMP_BULB_COLOR = sdf.hex_color("#ffe2a6")
MONITOR_STAND_COLOR = sdf.hex_color("#2a2a2e")
MONITOR_PANEL_COLOR = sdf.hex_color("#1b1b1e")
SCREEN_COLOR = sdf.hex_color("#011627")
LAPTOP_BODY_COLOR = sdf.hex_color("#2e2f33")
LAPTOP_KEYS_COLOR = sdf.hex_color("#1d1e21")
LAPTOP_PAD_COLOR = sdf.hex_color("#3a3b40")
KEYBOARD_BODY_COLOR = sdf.hex_color("#1c1c1f")
KEYBOARD_KEY_COLOR = sdf.hex_color("#3a3a40")
KEYBOARD_GAP_COLOR = sdf.hex_color("#141416")
MOUSE_BODY_COLOR = sdf.hex_color("#1f1f22")
MOUSE_WHEEL_COLOR = sdf.hex_color("#4a4a50")
MUG_COLOR = sdf.hex_color("#f2efe8")
COFFEE_COLOR = sdf.hex_color("#3b2414")
CHAIR_FABRIC_COLOR = sdf.hex_color("#3a3d44")
CHAIR_FRAME_COLOR = sdf.hex_color("#26272b")
CHAIR_CASTER_COLOR = sdf.hex_color("#1a1a1c")
SHELF_COLOR = sdf.hex_color("#a8784f")
SKILL_CUBE_COLOR = sdf.hex_color("#ece6d9")
COAT_RACK_COLOR = sdf.hex_color("#7a5537")
BADGE_BLUE_STRAP = sdf.hex_color("#1f3b73")
BADGE_BLUE_STRIPE = sdf.hex_color("#2563eb")
BADGE_RED_STRAP = sdf.hex_color("#8a2b1f")
BADGE_RED_STRIPE = sdf.hex_color("#e8543a")
RUG_CENTER_COLOR = sdf.hex_color("#8a9bb0")
RUG_BORDER_COLOR = sdf.hex_color("#5c6d84")
CAT_BED_BASE_COLOR = sdf.hex_color("#9c9287")
CAT_BED_RIM_COLOR = sdf.hex_color("#aaa094")
CAT_BED_CUSHION_COLOR = sdf.hex_color("#dcd3c6")

# Los seis cubos de Habilidades, (x0, x1, y0, y1) en cm, de izquierda a derecha y de
# arriba abajo. Con cubitos de 2 cm, sus bordes en x caen en números pares.
SKILL_CUBES = (
    (226, 238, 96, 108),
    (244, 256, 96, 108),
    (262, 274, 96, 108),
    (230, 242, 48, 60),
    (258, 270, 48, 60),
    (244, 256, 4, 16),
)
# Dónde empiezan y terminan los cubos en z: el logo va en la cara de adelante, la de 22.
SKILL_CUBE_Z = (10, 22)
# El logo de cada cubo, en el orden de SKILL_CUBES. Su PNG está en scene/logos/.
# PostgreSQL y GitHub llevan su nombre escrito y no su logo: sus condiciones de marca
# no permiten el logo aquí (decidido el 2026-12-17).
SKILL_LOGOS = ("python", "django", "postgresql", "git", "github", "javascript")


def _stella_room_box() -> tuple[pieces.Point3, pieces.Point3]:
    """Caja que contiene a Stella en coordenadas del cuarto (cm)."""
    low, high = stella.BOUNDS
    pairs = zip(low, high, strict=True)
    corners = np.array(list(itertools.product(*pairs)), dtype=np.float64)
    scaled = STELLA_SCALE * (corners @ STELLA_TURN.T)
    room_corners = np.asarray(STELLA_POSITION) + scaled
    low_corner = tuple(float(value) for value in room_corners.min(axis=0))
    high_corner = tuple(float(value) for value in room_corners.max(axis=0))
    return cast(tuple[pieces.Point3, pieces.Point3], (low_corner, high_corner))


STELLA_ROOM_LOW, STELLA_ROOM_HIGH = _stella_room_box()


def _floor_color(points: np.ndarray, spot_points: np.ndarray) -> np.ndarray:
    plank = np.floor(spot_points[..., 0] / 10.0).astype(np.int64)
    tone_index = FLOOR_PATTERN[plank % len(FLOOR_PATTERN)]
    color = FLOOR_TONES[tone_index]
    is_edge = (points[..., 0] > ROOM_WIDTH - 0.5) | (points[..., 2] > ROOM_DEPTH - 0.5)
    return np.where(is_edge[..., None], EDGE_COLOR, color)


def _wall_color(edge_axis: int, edge_limit: float) -> pieces.ColorFn:
    def paint(points: np.ndarray, _spot_points: np.ndarray) -> np.ndarray:
        color = np.broadcast_to(WALL_COLOR, points.shape)
        color = np.where((points[..., 1] < 10.0)[..., None], BASEBOARD_COLOR, color)
        top_edge = points[..., 1] > WALL_HEIGHT - 0.5
        side_edge = points[..., edge_axis] > edge_limit - 0.5
        return np.where((top_edge | side_edge)[..., None], EDGE_COLOR, color)

    return paint


def _certificate_paper_color(seal_low_x: float, seal_high_x: float) -> pieces.ColorFn:
    def paint(points: np.ndarray, spot_points: np.ndarray) -> np.ndarray:
        x, y = spot_points[..., 0], spot_points[..., 1]
        in_seal = (x >= seal_low_x) & (x <= seal_high_x) & (y >= 130.0) & (y <= 134.0)
        color = np.broadcast_to(PAPER_COLOR, points.shape)
        return np.where(in_seal[..., None], SEAL_COLOR, color)

    return paint


def _laptop_base_color(points: np.ndarray, _spot_points: np.ndarray) -> np.ndarray:
    x, y, z = points[..., 0], points[..., 1], points[..., 2]
    on_top = y > 77.5
    in_keys = on_top & (x >= 49.0) & (x <= 75.0) & (z >= 39.0) & (z <= 49.0)
    in_pad = on_top & (x >= 55.0) & (x <= 69.0) & (z >= 50.0) & (z <= 56.0)
    color = np.broadcast_to(LAPTOP_BODY_COLOR, points.shape)
    color = np.where(in_keys[..., None], LAPTOP_KEYS_COLOR, color)
    return np.where(in_pad[..., None], LAPTOP_PAD_COLOR, color)


def _keyboard_color(points: np.ndarray, spot_points: np.ndarray) -> np.ndarray:
    col = np.floor(spot_points[..., 0] - 92.0).astype(np.int64)
    row = np.floor(spot_points[..., 2] - 44.0).astype(np.int64)
    is_key = (col % 3 != 2) & (row % 3 != 2)
    top = np.where(is_key[..., None], KEYBOARD_KEY_COLOR, KEYBOARD_GAP_COLOR)
    return np.where((points[..., 1] > 78.5)[..., None], top, KEYBOARD_BODY_COLOR)


def _badge_card_color(stripe_color: np.ndarray) -> pieces.ColorFn:
    def paint(points: np.ndarray, _spot_points: np.ndarray) -> np.ndarray:
        color = np.broadcast_to(PAPER_COLOR, points.shape)
        return np.where((points[..., 1] > 136.0)[..., None], stripe_color, color)

    return paint


def _rug_color(points: np.ndarray, spot_points: np.ndarray) -> np.ndarray:
    x, z = spot_points[..., 0], spot_points[..., 2]
    on_border = (x < 30.0) | (x > 150.0) | (z < 146.0) | (z > 230.0)
    color = np.broadcast_to(RUG_CENTER_COLOR, points.shape)
    return np.where(on_border[..., None], RUG_BORDER_COLOR, color)


def _build_certificates() -> pieces.Piece:
    parts = []
    for x0, x1 in ((208, 234), (238, 264), (268, 294)):
        paper = pieces.box_part(
            (x0 + 2, 128, 0),
            (x1 - 2, 158, 2),
            _certificate_paper_color(x1 - 8, x1 - 4),
        )
        outer = pieces.box_part((x0, 126, 0), (x1, 160, 4), FRAME_COLOR)
        hole = functools.partial(sdf.box, low=(x0 + 2, 128, 2), high=(x1 - 2, 158, 10))
        # El papel va primero: en el plano z = 2 empata con el marco y debe ganar.
        parts.append(paper)
        parts.append(pieces.carve(outer, hole))
    return pieces.Piece("certificates", tuple(parts), voxel_size=2)


def _build_desk() -> pieces.Piece:
    parts = [pieces.box_part((34, 72, 0), (186, DESK_TOP, 70), DESK_TOP_COLOR)]
    for x0, x1 in ((36, 40), (180, 184)):
        for z0, z1 in ((2, 6), (64, 68)):
            parts.append(pieces.box_part((x0, 0, z0), (x1, 72, z1), DESK_LEG_COLOR))
    return pieces.Piece("desk", tuple(parts), voxel_size=2)


def _lamp_axis_point(distance: float) -> tuple[float, float, float]:
    """Punto del eje de la pantalla de la lámpara, a `distance` cm de LAMP_HEAD."""
    head = np.array(LAMP_HEAD)
    axis = np.array(LAMP_TARGET) - head
    point = head + distance * axis / np.linalg.norm(axis)
    return float(point[0]), float(point[1]), float(point[2])


def _build_lamp() -> pieces.Piece:
    # Toda a la derecha del mouse (x > 147) y detrás de la taza (z < 55), para que su
    # caja no cruce las de ellos. Detrás de la Mac, desde la cámara parecía que la
    # lámpara salía de ella.
    shade_outer = pieces.cone_part(
        _lamp_axis_point(0), _lamp_axis_point(9), 3, 6, LAMP_COLOR
    )
    shade_hole = functools.partial(
        sdf.round_cone,
        start=_lamp_axis_point(2),
        end=_lamp_axis_point(11),
        start_radius=2,
        end_radius=5,
    )
    parts = (
        pieces.cylinder_part((180, DESK_TOP, 38), 5, 2, LAMP_COLOR),
        pieces.capsule_part((180, 78, 38), LAMP_ELBOW, 1.2, LAMP_COLOR),
        pieces.sphere_part(LAMP_ELBOW, 2, LAMP_COLOR),
        pieces.capsule_part(LAMP_ELBOW, LAMP_HEAD, 1.2, LAMP_COLOR),
        pieces.carve(shade_outer, shade_hole),
    )
    return pieces.Piece("lamp", parts, voxel_size=1)


def _build_laptop() -> pieces.Piece:
    lid_turn = sdf.rotation(x_degrees=-15)
    parts = (
        pieces.box_part((46, DESK_TOP, 36), (78, 78, 58), _laptop_base_color),
        pieces.turned_box_part(
            (62, 88.50, 32.67), (32, 22, 1), lid_turn, LAPTOP_BODY_COLOR
        ),
        pieces.turned_box_part((62, 88.76, 33.64), (29, 18, 1), lid_turn, SCREEN_COLOR),
    )
    return pieces.Piece("laptop", parts, voxel_size=1)


def _build_mug() -> pieces.Piece:
    x, z = MUG_AXIS
    body_outer = pieces.cylinder_part((x, DESK_TOP, z), 4.5, 10, MUG_COLOR)
    body_hole = functools.partial(sdf.cylinder, base=(x, 77, z), radius=3.5, height=12)
    parts = (
        pieces.carve(body_outer, body_hole),
        pieces.cylinder_part((x, 77, z), 3.5, 7, COFFEE_COLOR),
        pieces.capsule_part((x + 4, 84, z), (x + 7.5, 84, z), 0.8, MUG_COLOR),
        pieces.capsule_part((x + 7.5, 84, z), (x + 7.5, 79, z), 0.8, MUG_COLOR),
        pieces.capsule_part((x + 7.5, 79, z), (x + 4, 79, z), 0.8, MUG_COLOR),
    )
    # Lleva todas sus caras porque el avatar la levanta y la gira para tomar.
    return pieces.Piece("mug", parts, voxel_size=1, sides=voxels.ALL_SIDES)


def _build_chair() -> pieces.Piece:
    parts = [
        pieces.box_part((88, 40, 85), (136, 48, 131), CHAIR_FABRIC_COLOR, radius=2),
        pieces.box_part((90, 56, 128), (134, 102, 134), CHAIR_FABRIC_COLOR, radius=2),
        pieces.box_part((109, 42, 129), (115, 58, 133), CHAIR_FRAME_COLOR),
        pieces.cylinder_part((112, 8, 108), 3, 32, CHAIR_FRAME_COLOR),
    ]
    for angle_degrees in (0, 72, 144, 216, 288):
        angle = math.radians(angle_degrees)
        sin_a, cos_a = math.sin(angle), math.cos(angle)
        leg_end = (112 + 26 * sin_a, 6, 108 + 26 * cos_a)
        caster_center = (112 + 28 * sin_a, 3, 108 + 28 * cos_a)
        parts.append(pieces.capsule_part((112, 7, 108), leg_end, 2, CHAIR_FRAME_COLOR))
        parts.append(pieces.sphere_part(caster_center, 3, CHAIR_CASTER_COLOR))
    return pieces.Piece("chair", tuple(parts), voxel_size=2)


def _build_skill_cubes() -> pieces.Piece:
    parts = tuple(
        pieces.box_part(
            (x0, y0, SKILL_CUBE_Z[0]),
            (x1, y1, SKILL_CUBE_Z[1]),
            SKILL_CUBE_COLOR,
        )
        for x0, x1, y0, y1 in SKILL_CUBES
    )
    return pieces.Piece("skill_cubes", parts, voxel_size=2)


def _build_coat_rack() -> pieces.Piece:
    hook_ends = (
        (272, 162, 100),
        (252, 162, 100),
        (262, 162, 110),
        (262, 162, 90),
    )
    parts = [
        pieces.cylinder_part((262, 0, 100), 16, 2, COAT_RACK_COLOR),
        pieces.cylinder_part((262, 2, 100), 2, 170, COAT_RACK_COLOR),
        pieces.sphere_part((262, 175, 100), 4, COAT_RACK_COLOR),
    ]
    for end in hook_ends:
        parts.append(pieces.capsule_part((262, 156, 100), end, 1.5, COAT_RACK_COLOR))
    return pieces.Piece("coat_rack", tuple(parts), voxel_size=2)


def _build_badges() -> pieces.Piece:
    parts = (
        pieces.capsule_part((262, 162, 110), (259, 140, 111), 0.6, BADGE_BLUE_STRAP),
        pieces.capsule_part((262, 162, 110), (265, 140, 111), 0.6, BADGE_BLUE_STRAP),
        pieces.box_part(
            (258, 128, 110), (266, 140, 112), _badge_card_color(BADGE_BLUE_STRIPE)
        ),
        pieces.capsule_part((272, 162, 100), (273, 140, 97), 0.6, BADGE_RED_STRAP),
        pieces.capsule_part((272, 162, 100), (273, 140, 103), 0.6, BADGE_RED_STRAP),
        pieces.box_part(
            (272, 128, 96), (274, 140, 104), _badge_card_color(BADGE_RED_STRIPE)
        ),
    )
    return pieces.Piece("badges", parts, voxel_size=1)


def build_pieces() -> list[pieces.Piece]:
    """Devuelve las 22 piezas del cuarto en el orden del plano."""
    floor = pieces.Piece(
        "floor",
        (
            pieces.box_part(
                (-WALL_THICKNESS, -WALL_THICKNESS, -WALL_THICKNESS),
                (ROOM_WIDTH, 0, ROOM_DEPTH),
                _floor_color,
            ),
        ),
        voxel_size=10,
    )
    back_wall_box = pieces.box_part(
        (-WALL_THICKNESS, 0, -WALL_THICKNESS),
        (ROOM_WIDTH, WALL_HEIGHT, 0),
        _wall_color(0, ROOM_WIDTH),
    )
    back_wall_hole = functools.partial(sdf.box, low=(40, 100, -20), high=(120, 190, 10))
    back_wall = pieces.Piece(
        "back_wall", (pieces.carve(back_wall_box, back_wall_hole),), voxel_size=10
    )
    left_wall = pieces.Piece(
        "left_wall",
        (
            pieces.box_part(
                (-WALL_THICKNESS, 0, 0),
                (0, WALL_HEIGHT, ROOM_DEPTH),
                _wall_color(2, ROOM_DEPTH),
            ),
        ),
        voxel_size=10,
    )
    window_outer = pieces.box_part((38, 98, -10), (122, 192, 2), WINDOW_COLOR)
    window_hole = functools.partial(sdf.box, low=(46, 106, -20), high=(114, 184, 10))
    window = pieces.Piece(
        "window",
        (
            pieces.carve(window_outer, window_hole),
            pieces.box_part((78, 106, -10), (82, 184, 2), WINDOW_COLOR),
            pieces.box_part((36, 94, -10), (124, 98, 4), WINDOW_COLOR),
        ),
        voxel_size=2,
    )
    window_glass = pieces.Piece(
        "window_glass",
        (pieces.box_part((40, 100, -10), (120, 190, 0), WINDOW_GLASS_COLOR),),
        voxel_size=10,
    )
    lamp_bulb = pieces.Piece(
        "lamp_bulb",
        (pieces.sphere_part(_lamp_axis_point(14), 2.5, LAMP_BULB_COLOR),),
        voxel_size=1,
    )
    monitor_panel = pieces.box_part((79, 88, 12), (141, 126, 18), MONITOR_PANEL_COLOR)
    monitor_hole = functools.partial(sdf.box, low=(81, 92, 16), high=(139, 124, 30))
    monitor = pieces.Piece(
        "monitor",
        (
            pieces.box_part((98, DESK_TOP, 6), (122, 78, 24), MONITOR_STAND_COLOR),
            pieces.box_part((106, 78, 8), (114, 100, 12), MONITOR_STAND_COLOR),
            pieces.carve(monitor_panel, monitor_hole),
        ),
        voxel_size=2,
    )
    monitor_screen = pieces.Piece(
        "monitor_screen",
        (pieces.box_part((81, 92, 16), (139, 124, 18), SCREEN_COLOR),),
        voxel_size=2,
    )
    keyboard = pieces.Piece(
        "keyboard",
        (pieces.box_part((92, DESK_TOP, 44), (128, 79, 59), _keyboard_color),),
        voxel_size=1,
    )
    mouse = pieces.Piece(
        "mouse",
        (
            pieces.box_part(
                (140, DESK_TOP, 45), (147, 79, 58), MOUSE_BODY_COLOR, radius=1.5
            ),
            pieces.ellipsoid_part((143.5, 79, 53), (3.5, 1.5, 4.5), MOUSE_BODY_COLOR),
            pieces.box_part((143, 79, 53), (144, 81, 56), MOUSE_WHEEL_COLOR),
        ),
        voxel_size=1,
    )
    shelf = pieces.Piece(
        "shelf",
        (
            pieces.box_part((218, 0, 0), (220, 96, 32), SHELF_COLOR),
            pieces.box_part((282, 0, 0), (284, 96, 32), SHELF_COLOR),
            pieces.box_part((220, 0, 0), (282, 4, 32), SHELF_COLOR),
            pieces.box_part((220, 46, 0), (282, 48, 32), SHELF_COLOR),
            pieces.box_part((218, 94, 0), (284, 96, 32), SHELF_COLOR),
        ),
        voxel_size=2,
    )
    rug = pieces.Piece(
        "rug",
        (pieces.box_part((24, 0, 140), (156, 2, 236), _rug_color),),
        voxel_size=2,
    )
    cat_bed = pieces.Piece(
        "cat_bed",
        (
            pieces.cylinder_part((236, 0, 206), 28, 4, CAT_BED_BASE_COLOR),
            pieces.torus_part((236, 10, 206), 22, 7, CAT_BED_RIM_COLOR, axis=1),
            pieces.cylinder_part((236, 0, 206), 17, 10, CAT_BED_CUSHION_COLOR),
        ),
        voxel_size=2,
    )
    return [
        floor,
        back_wall,
        left_wall,
        window,
        window_glass,
        _build_certificates(),
        _build_desk(),
        _build_lamp(),
        lamp_bulb,
        monitor,
        monitor_screen,
        _build_laptop(),
        keyboard,
        mouse,
        _build_mug(),
        _build_chair(),
        shelf,
        _build_skill_cubes(),
        _build_coat_rack(),
        _build_badges(),
        rug,
        cat_bed,
    ]


@functools.cache
def _still_pieces() -> tuple[tuple[pieces.Piece, pieces.Point3, pieces.Point3], ...]:
    entries = []
    for piece in build_pieces():
        if piece.name in MOVING_PIECES:
            continue
        low = (
            min(part.low[0] for part in piece.parts),
            min(part.low[1] for part in piece.parts),
            min(part.low[2] for part in piece.parts),
        )
        high = (
            max(part.high[0] for part in piece.parts),
            max(part.high[1] for part in piece.parts),
            max(part.high[2] for part in piece.parts),
        )
        entries.append((piece, low, high))
    return tuple(entries)


@functools.cache
def _voxel_stella() -> stella.Stella:
    import build_scene

    return build_scene.make_voxel_stella()


def _piece_room_distance(piece: pieces.Piece, points: np.ndarray) -> np.ndarray:
    result = piece.parts[0].distance(points)
    for part in piece.parts[1:]:
        result = np.minimum(result, part.distance(points))
    return result


def scene_distance(points: np.ndarray) -> np.ndarray:
    """Menor distancia desde puntos del cuarto (cm) a lo que está quieto y a Stella."""
    points = np.asarray(points)
    dtype = points.dtype if np.issubdtype(points.dtype, np.floating) else np.float64
    flat = points.astype(dtype, copy=False).reshape(-1, 3)
    result = np.full(len(flat), np.inf, dtype=dtype)
    for piece, low, high in _still_pieces():
        box_dist = sdf.box(flat, low, high)
        near = box_dist <= ROOM_SHADOW_REACH
        if np.any(near):
            exact = _piece_room_distance(piece, flat[near])
            result[near] = np.minimum(result[near], exact)
        far = ~near
        if np.any(far):
            result[far] = np.minimum(result[far], box_dist[far])

    stella_box = sdf.box(flat, STELLA_ROOM_LOW, STELLA_ROOM_HIGH)
    near_stella = stella_box <= ROOM_SHADOW_REACH
    if np.any(near_stella):
        local = sdf.to_local(flat[near_stella], STELLA_POSITION, STELLA_TURN)
        local = (local / STELLA_SCALE).astype(flat.dtype)
        exact_stella = _voxel_stella().distance(local) * STELLA_SCALE
        result[near_stella] = np.minimum(result[near_stella], exact_stella)
    far_stella = ~near_stella
    if np.any(far_stella):
        result[far_stella] = np.minimum(result[far_stella], stella_box[far_stella])
    return result.reshape(points.shape[:-1])
