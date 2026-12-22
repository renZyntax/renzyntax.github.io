"""Medidas, colores y partes del avatar sentado escribiendo en el cuarto.

Todas las medidas van en centímetros, en los mismos ejes del cuarto: el piso en y = 0,
la pared del fondo en z = 0 y la pared izquierda en x = 0. El avatar mira hacia -z
(al monitor), así que su derecha es +x.

Se mueve por partes: la cabeza y, de cada lado, el brazo, el antebrazo y la mano. Cada
una gira alrededor de su articulación, donde se mete en la parte vecina para que al
doblarse no quede un hueco. Las medidas son las de la pose quieta: sentado, con las
manos en el teclado.
"""

from dataclasses import dataclass

import numpy as np

from scene import pieces, sdf, voxels

# Colores sRGB (de 0 a 1) del avatar.
SKIN_COLOR = sdf.hex_color("#d09c78")
HAIR_COLOR = sdf.hex_color("#221c19")
EYE_COLOR = sdf.hex_color("#3a2418")
GLASSES_COLOR = sdf.hex_color("#151517")
RIVET_COLOR = sdf.hex_color("#c9ccd1")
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

# Articulaciones: alrededor de ellas gira cada parte.
HIPS = (112.0, 57.0, 117.0)
NECK = (112.0, 114.0, 103.5)
RIGHT_SHOULDER = (129.0, 99.5, 105.6)
RIGHT_ELBOW = (129.0, 78.0, 84.0)
RIGHT_WRIST = (117.0, 81.5, 62.5)
LEFT_SHOULDER = (95.0, 99.5, 105.6)
LEFT_ELBOW = (94.0, 78.0, 85.0)
LEFT_WRIST = (100.0, 81.5, 62.5)

# La cabeza voltea a la derecha y se inclina poco: su lado izquierdo y su base nunca dan
# a la cámara, y sin esas caras el archivo pesa menos.
HEAD_SIDES = voxels.ALL_SIDES - {(0, -1), (1, -1)}


@dataclass(frozen=True)
class Limb:
    """Una parte del avatar que gira sola alrededor de su articulación."""

    name: str
    joint: pieces.Point3
    parts: tuple[pieces.Part, ...]
    sides: frozenset[tuple[int, int]] = voxels.ALL_SIDES


def _torso_color(points: np.ndarray, spot_points: np.ndarray) -> np.ndarray:
    """Pinta el torso: camisa abierta con el polo visible al centro del pecho."""
    local = sdf.to_local(spot_points, TORSO_CENTER, TORSO_TURN)
    in_polo = (local[..., 2] < -4) & (np.abs(local[..., 0]) < 5)
    color = np.broadcast_to(SHIRT_COLOR, points.shape)
    return np.where(in_polo[..., None], POLO_COLOR, color)


def _build_body() -> tuple[pieces.Part, ...]:
    """Lo que no se mueve: zapatillas, piernas, torso, hombros y cuello."""
    collar_ring = pieces.torus_part((112, 105, 106.5), 6.5, 1.5, SHIRT_COLOR)
    collar_hole = pieces.box_part((106, 100, 95), (118, 110, 104), SHIRT_COLOR)
    return (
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
        pieces.ellipsoid_part(HIPS, (16, 9, 10.5), JEANS_COLOR),
        # Torso, hombros, cuello y cuello de la camisa.
        pieces.turned_box_part(
            TORSO_CENTER, TORSO_SIZE, TORSO_TURN, _torso_color, radius=TORSO_RADIUS
        ),
        pieces.sphere_part(LEFT_SHOULDER, 5.2, SHIRT_COLOR),
        pieces.sphere_part(RIGHT_SHOULDER, 5.2, SHIRT_COLOR),
        pieces.capsule_part((112, 99, 106), NECK, 5.2, SKIN_COLOR),
        pieces.carve(collar_ring, collar_hole),
    )


def _build_hair() -> pieces.Part:
    """El cabello: un casco con el hueco de la cara y el de la mandíbula."""
    outer = pieces.box_part((104, 117, 91), (120, 135, 112), HAIR_COLOR, radius=5)
    face_hole = pieces.box_part((100, 100, 80), (124, 129, 99), HAIR_COLOR)
    jaw_hole = pieces.box_part((100, 100, 80), (124, 121, 103), HAIR_COLOR)
    # El primer hueco despeja la cara bajo la línea del cabello (y = 129);
    # el segundo, la mandíbula y lo de debajo de las patillas (y = 121).
    return pieces.carve(pieces.carve(outer, face_hole), jaw_hole)


def _build_head() -> tuple[pieces.Part, ...]:
    """La cabeza con su cara, su cabello y sus lentes; el cuello se queda abajo."""
    right_rim = pieces.carve(
        pieces.box_part((113, 121, 90), (119, 126, 91), GLASSES_COLOR),
        pieces.box_part((114, 122, 89), (118, 125, 92), GLASSES_COLOR),
    )
    left_rim = pieces.carve(
        pieces.box_part((105, 121, 90), (111, 126, 91), GLASSES_COLOR),
        pieces.box_part((106, 122, 89), (110, 125, 92), GLASSES_COLOR),
    )
    return (
        # Mandíbula, cráneo, nariz y orejas.
        pieces.box_part((107, 112, 92), (117, 121, 104), SKIN_COLOR, radius=3),
        pieces.box_part((105, 116, 92), (119, 134, 111), SKIN_COLOR, radius=4.5),
        pieces.cone_part((112, 124.5, 92.5), (112, 120.5, 90.5), 0.9, 1.2, SKIN_COLOR),
        pieces.box_part((119, 118, 101), (121, 124, 105), SKIN_COLOR, radius=0.8),
        pieces.box_part((103, 118, 101), (105, 124, 105), SKIN_COLOR, radius=0.8),
        # Ojos: sobresalen 1 mm de la cara, lo justo para ganarle el color.
        pieces.box_part((107, 122, 91.9), (109, 124, 93), EYE_COLOR),
        pieces.box_part((115, 122, 91.9), (117, 124, 93), EYE_COLOR),
        # Cabello y flequillo.
        _build_hair(),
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
        # Los dos puntitos metálicos de cada bisagra, en el frente de la esquina.
        pieces.box_part((119, 125, 89.9), (121, 126, 90.5), RIVET_COLOR),
        pieces.box_part((103, 125, 89.9), (105, 126, 90.5), RIVET_COLOR),
    )


def _build_hand(center_x: float) -> tuple[pieces.Part, ...]:
    """Una mano sobre las teclas: la palma y los dedos juntos."""
    low_x, high_x = center_x - 4, center_x + 4
    return (
        pieces.box_part((low_x, 80, 52), (high_x, 84, 61), SKIN_COLOR, radius=1.5),
        pieces.box_part((low_x, 79, 47), (high_x, 82, 53), SKIN_COLOR, radius=1),
    )


def build_limbs() -> tuple[Limb, ...]:
    """Devuelve las ocho partes del avatar, en la pose quieta.

    El brazo izquierdo solo teclea: gira pocos grados y le bastan las caras que ve la
    cámara, como al cuerpo, que no se mueve. El derecho las lleva todas, para la taza.
    """
    seen = voxels.CAMERA_SIDES
    right_arm = pieces.cone_part(RIGHT_SHOULDER, RIGHT_ELBOW, 4.8, 4.0, SHIRT_COLOR)
    right_forearm = pieces.cone_part(RIGHT_ELBOW, RIGHT_WRIST, 4.0, 3.2, SHIRT_COLOR)
    left_arm = pieces.cone_part(LEFT_SHOULDER, LEFT_ELBOW, 4.8, 4.0, SHIRT_COLOR)
    left_forearm = pieces.cone_part(LEFT_ELBOW, LEFT_WRIST, 4.0, 3.2, SHIRT_COLOR)
    return (
        Limb("body", HIPS, _build_body(), seen),
        Limb("left_arm", LEFT_SHOULDER, (left_arm,), seen),
        Limb("left_forearm", LEFT_ELBOW, (left_forearm,), seen),
        Limb("left_hand", LEFT_WRIST, _build_hand(LEFT_WRIST[0]), seen),
        Limb("right_arm", RIGHT_SHOULDER, (right_arm,)),
        Limb("right_forearm", RIGHT_ELBOW, (right_forearm,)),
        Limb("right_hand", RIGHT_WRIST, _build_hand(RIGHT_WRIST[0])),
        Limb("head", NECK, _build_head(), HEAD_SIDES),
    )


def build_avatar() -> pieces.Piece:
    """Devuelve el avatar entero, sentado en la silla y escribiendo."""
    parts = tuple(part for limb in build_limbs() for part in limb.parts)
    return pieces.Piece("avatar", parts, voxel_size=AVATAR_VOXEL_SIZE)
