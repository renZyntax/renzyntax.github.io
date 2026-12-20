"""Medidas, colores y pieza del avatar sentado escribiendo en el cuarto.

Todas las medidas van en centímetros, en los mismos ejes del cuarto: el piso en y = 0,
la pared del fondo en z = 0 y la pared izquierda en x = 0. El avatar mira hacia -z
(al monitor), así que su derecha es +x.
"""

import numpy as np

from scene import pieces, sdf

# Colores sRGB (de 0 a 1) del avatar.
SKIN_COLOR = sdf.hex_color("#d09c78")
HAIR_COLOR = sdf.hex_color("#221c19")
GLASSES_COLOR = sdf.hex_color("#151517")
SHIRT_COLOR = sdf.hex_color("#27345c")
POLO_COLOR = sdf.hex_color("#2c2d32")
JEANS_COLOR = sdf.hex_color("#86a7cf")
SHOE_COLOR = sdf.hex_color("#1c1c1f")
SOLE_COLOR = sdf.hex_color("#3a3a40")

AVATAR_VOXEL_SIZE = 1

# Torso inclinado 15° hacia la mesa: su eje Y apunta a (0, 0.966, -0.259).
TORSO_CENTER = (112.0, 81.15, 110.53)
TORSO_SIZE = (32.0, 46.0, 19.0)
TORSO_RADIUS = 6.0
TORSO_TURN = sdf.rotation(x_degrees=-15)


def _torso_color(points: np.ndarray, spot_points: np.ndarray) -> np.ndarray:
    """Pinta el torso: camisa abierta con el polo visible al centro del pecho."""
    local = sdf.to_local(spot_points, TORSO_CENTER, TORSO_TURN)
    in_polo = (local[..., 2] < -4) & (np.abs(local[..., 0]) < 5)
    color = np.broadcast_to(SHIRT_COLOR, points.shape)
    return np.where(in_polo[..., None], POLO_COLOR, color)


def build_avatar() -> pieces.Piece:
    """Devuelve la pieza del avatar sentado en la silla y escribiendo."""
    collar_ring = pieces.torus_part((112, 105, 106.5), 6.5, 1.5, SHIRT_COLOR)
    collar_hole = pieces.box_part((106, 100, 95), (118, 110, 104), SHIRT_COLOR)
    collar = pieces.carve(collar_ring, collar_hole)

    hair_outer = pieces.box_part((104, 117, 91), (120, 135, 112), HAIR_COLOR, radius=5)
    face_hole = pieces.box_part((100, 100, 80), (124, 129, 99), HAIR_COLOR)
    jaw_hole = pieces.box_part((100, 100, 80), (124, 121, 103), HAIR_COLOR)
    # El primer hueco despeja la cara bajo la línea del cabello (y = 129);
    # el segundo, la mandíbula y lo de debajo de las patillas (y = 121).
    hair = pieces.carve(pieces.carve(hair_outer, face_hole), jaw_hole)

    right_rim = pieces.carve(
        pieces.box_part((113, 121, 90), (119, 126, 91), GLASSES_COLOR),
        pieces.box_part((114, 122, 89), (118, 125, 92), GLASSES_COLOR),
    )
    left_rim = pieces.carve(
        pieces.box_part((105, 121, 90), (111, 126, 91), GLASSES_COLOR),
        pieces.box_part((106, 122, 89), (110, 125, 92), GLASSES_COLOR),
    )
    parts = (
        # Suelas (empiezan en y = 0 para alinear los cubitos a cm enteros).
        pieces.box_part((99, 0, 50), (109, 2, 78), SOLE_COLOR, radius=1),
        pieces.box_part((115, 0, 50), (125, 2, 78), SOLE_COLOR, radius=1),
        # Puntas y talones de las zapatillas.
        pieces.box_part((99, 1, 50), (109, 7, 72), SHOE_COLOR, radius=2.5),
        pieces.box_part((115, 1, 50), (125, 7, 72), SHOE_COLOR, radius=2.5),
        pieces.box_part((99, 1, 66), (109, 11, 78), SHOE_COLOR, radius=3),
        pieces.box_part((115, 1, 66), (125, 11, 78), SHOE_COLOR, radius=3),
        # Piernas y cadera.
        pieces.cone_part((104, 54, 77), (104, 10, 72), 5.8, 4.8, JEANS_COLOR),
        pieces.cone_part((120, 54, 77), (120, 10, 72), 5.8, 4.8, JEANS_COLOR),
        pieces.cone_part((104, 55.5, 118), (104, 54, 77), 7.5, 6.2, JEANS_COLOR),
        pieces.cone_part((120, 55.5, 118), (120, 54, 77), 7.5, 6.2, JEANS_COLOR),
        pieces.ellipsoid_part((112, 57, 117), (16, 9, 10.5), JEANS_COLOR),
        # Torso, hombros y brazos.
        pieces.turned_box_part(
            TORSO_CENTER, TORSO_SIZE, TORSO_TURN, _torso_color, radius=TORSO_RADIUS
        ),
        pieces.sphere_part((95, 99.5, 105.6), 5.2, SHIRT_COLOR),
        pieces.sphere_part((129, 99.5, 105.6), 5.2, SHIRT_COLOR),
        pieces.cone_part((95, 99.5, 105.6), (94, 78, 85), 4.8, 4.0, SHIRT_COLOR),
        pieces.cone_part((129, 99.5, 105.6), (129, 78, 84), 4.8, 4.0, SHIRT_COLOR),
        pieces.cone_part((94, 78, 85), (100, 81.5, 62.5), 4.0, 3.2, SHIRT_COLOR),
        pieces.cone_part((129, 78, 84), (117, 81.5, 62.5), 4.0, 3.2, SHIRT_COLOR),
        # Palmas y dedos sobre las teclas.
        pieces.box_part((96, 80, 52), (104, 84, 61), SKIN_COLOR, radius=1.5),
        pieces.box_part((113, 80, 52), (121, 84, 61), SKIN_COLOR, radius=1.5),
        pieces.box_part((96, 79, 47), (104, 82, 53), SKIN_COLOR, radius=1),
        pieces.box_part((113, 79, 47), (121, 82, 53), SKIN_COLOR, radius=1),
        # Cuello y cabeza.
        pieces.capsule_part((112, 99, 106), (112, 114, 103.5), 5.2, SKIN_COLOR),
        collar,
        pieces.box_part((107, 112, 92), (117, 121, 104), SKIN_COLOR, radius=3),
        pieces.box_part((105, 116, 92), (119, 134, 111), SKIN_COLOR, radius=4.5),
        pieces.cone_part((112, 124.5, 92.5), (112, 120.5, 90.5), 0.9, 1.2, SKIN_COLOR),
        pieces.box_part((119, 118, 101), (121, 124, 105), SKIN_COLOR, radius=0.8),
        pieces.box_part((103, 118, 101), (105, 124, 105), SKIN_COLOR, radius=0.8),
        # Cabello y flequillo.
        hair,
        pieces.sphere_part((108, 130.5, 91.5), 1.5, HAIR_COLOR),
        pieces.sphere_part((112, 131, 91.2), 1.5, HAIR_COLOR),
        pieces.sphere_part((116, 130.5, 91.5), 1.5, HAIR_COLOR),
        # Lentes: aros, puente, esquinas, patillas y puntas detrás de las orejas.
        right_rim,
        left_rim,
        pieces.box_part((111, 124, 90), (113, 125, 91), GLASSES_COLOR),
        pieces.box_part((119, 124, 90), (121, 126, 92), GLASSES_COLOR),
        pieces.box_part((103, 124, 90), (105, 126, 92), GLASSES_COLOR),
        pieces.box_part((120, 124, 92), (121, 125, 106), GLASSES_COLOR),
        pieces.box_part((103, 124, 92), (104, 125, 106), GLASSES_COLOR),
        pieces.box_part((120, 121, 105), (121, 124, 106), GLASSES_COLOR),
        pieces.box_part((103, 121, 105), (104, 124, 106), GLASSES_COLOR),
    )
    return pieces.Piece("avatar", parts, voxel_size=AVATAR_VOXEL_SIZE)
