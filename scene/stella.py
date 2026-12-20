"""Stella, la gata del cuarto, como una función de distancia con signo.

Está sentada, con la cola alrededor de las patas y cara de jueza cansada. Unidades en
centímetros: Y apunta hacia arriba, Stella mira hacia +Z y el suelo está en y = 0. Las
medidas y los colores salen de fotos suyas, que no están en el repo.

Se arma con piezas unidas en suave: elipsoides para la cadera, el pecho y la cara;
cápsulas que se afinan para el torso, el cuello, las patas y la cola, y orejas hechas a
medida. Lo que va a pares se arma una vez, del lado de +X, y se refleja.
"""

from dataclasses import dataclass

import numpy as np

from scene import sdf

# Qué es cada parte de la piel: decide de qué color se pinta.
SKIN, HEAD, LID, EAR, EYE, NOSE, PAW = range(7)

# Colores medidos en las fotos (sRGB), un poco más claros: la luz la pone la escena.
BODY_COLOR = sdf.hex_color("#6e6563")
SPOT_COLOR = sdf.hex_color("#9a8d8b")
FOREHEAD_COLOR = sdf.hex_color("#78716d")
GROOVE_COLOR = sdf.hex_color("#56504e")
EYE_RING_COLOR = sdf.hex_color("#8e8782")
MASK_COLOR = sdf.hex_color("#2e2a2c")
NOSE_COLOR = sdf.hex_color("#19181b")
LID_MARGIN_COLOR = sdf.hex_color("#2b2729")
EAR_INNER_COLOR = sdf.hex_color("#957a6b")
EAR_DEEP_COLOR = sdf.hex_color("#664a3b")
EAR_RIM_COLOR = sdf.hex_color("#2c221f")
IRIS_COLOR = sdf.hex_color("#a2a488")
IRIS_AMBER_COLOR = sdf.hex_color("#b09a5e")
LIMBUS_COLOR = sdf.hex_color("#5e604f")
PUPIL_COLOR = sdf.hex_color("#0e0e10")
PAW_COLOR = sdf.hex_color("#857c7f")

# Cuerpo: (centro, radios) de los elipsoides y (inicio, fin, radio inicial, radio
# final) de las cápsulas. Las piezas a pares van del lado de +X. Es flaca, como en sus
# fotos, y se sienta como gata: la cadera baja y atrás, el muslo largo sobre el suelo.
# Con la cadera, la panza y los muslos anchos, juntos y altos, parecía un conejo panzón
# (él, 2026-12-16).
HIP = ((0.0, 4.5, -3.8), (3.3, 4.1, 4.2))
BELLY = ((0.0, 6.6, 0.0), (2.2, 2.3, 2.2))
TORSO = ((0.0, 7.0, -3.5), (0.0, 12.0, 2.0), 3.4, 2.9)
CHEST = ((0.0, 11.8, 3.4), (2.65, 4.6, 3.1))
THIGH = ((2.7, 4.2, -1.6), (1.65, 3.0, 4.0))
THIGH_TURN = sdf.rotation(x_degrees=22)
HIND_LEG = ((3.1, 1.0, -2.2), (2.95, 0.85, 3.6), 1.05, 0.9)
HIND_PAW = ((2.95, 0.72, 4.3), (1.05, 0.72, 1.4))
UPPER_ARM = ((2.0, 12.4, 3.8), (2.05, 8.3, 4.9), 1.55, 1.2)
FOREARM = ((2.05, 8.3, 4.9), (1.85, 1.8, 6.1), 1.2, 0.95)
FRONT_PAW = ((1.85, 0.72, 6.7), (1.15, 0.75, 1.5))
NECK = ((0.0, 15.0, 2.6), (0.0, 19.4, 3.8), 2.8, 2.35)

# Cabeza. El ancho del cráneo (7.5 cm) es la medida de referencia de las fotos.
SKULL = ((0.0, 21.6, 4.4), (3.75, 3.3, 3.6))
CHEEK = ((2.15, 20.6, 5.9), (1.75, 1.6, 1.8))
BROW = ((2.1, 22.85, 6.3), (1.45, 0.62, 0.95))
BRIDGE = ((0.0, 21.7, 6.85), (0.95, 1.5, 0.95))
BRIDGE_TURN = sdf.rotation(x_degrees=-20)
MUZZLE = ((0.0, 20.05, 7.2), (1.3, 0.92, 1.1))
WHISKER_PAD = ((0.68, 19.95, 7.55), (0.78, 0.62, 0.75))
CHIN = ((0.0, 19.1, 7.2), (0.9, 0.65, 0.85))
NOSE_PIECE = ((0.0, 20.7, 8.2), (0.38, 0.26, 0.22))

# Ojos: los centros, separados 0.64 veces el ancho del cráneo; cada abertura mide 0.26
# de ese ancho y tiene forma de limón (ancho entre alto: 1.4), con la punta de afuera
# más alta. El párpado de arriba tapa un tercio: la cara de jueza cansada.
EYE_CENTER = (2.35, 21.75, 6.15)
EYE_RADIUS = 1.3
EYE_YAW_DEGREES = 14.0
EYE_TURN = sdf.rotation(y_degrees=EYE_YAW_DEGREES)
EYE_HALF_WIDTH = 1.18
EYE_HALF_HEIGHT = EYE_HALF_WIDTH / 1.4
EYE_TILT_DEGREES = 10.0
LID_COVER = 1 / 3
LID_THICKNESS = 0.08
# Altura del borde del párpado de arriba, medida desde el centro del ojo.
LID_EDGE = EYE_HALF_HEIGHT * (1 - 2 * LID_COVER)
# La pupila de todos los días es un óvalo vertical: solo se vuelve una rendija con
# mucha luz o contra la luz (él, 2026-12-16). Medidas de punta a punta, en cm; lo de
# arriba queda bajo el párpado.
PUPIL_WIDTH = 1.0
PUPIL_HEIGHT = 1.45
# Los cubitos llevan una rendija, un poco más alta que la abertura del ojo: él pidió el
# óvalo para la muestra lisa, que se descartó (2026-12-16).
SLIT_HEIGHT = 2 * EYE_HALF_HEIGHT * 1.1

# Orejas: abiertas unos 23° hacia afuera y curvas por todos lados, como en sus fotos:
# los bordes se abomban (es una hoja redondeada, no un triángulo), la lámina es una
# cuchara honda y la punta se dobla hacia atrás, como las de una elfa. Medidas en las
# fotos, eran casi tan altas como la cabeza; van al 85 %, porque así parecía un conejo
# (él, 2026-12-16). Lo curvo se divide por la escala, para que la cuchara y la punta
# doblada no queden más planas; el grosor de la lámina no cambia.
EAR_SCALE = 0.85
EAR_BASE = (2.6, 23.9, 3.8)
EAR_TURN = sdf.rotation(x_degrees=-8, y_degrees=25, z_degrees=-28)
EAR_BASE_RADIUS = 2.5 * EAR_SCALE
EAR_TIP_RADIUS = 0.85 * EAR_SCALE
EAR_LENGTH = 5.4 * EAR_SCALE
EAR_BULGE = 0.3 * EAR_SCALE
EAR_CUP = 0.24 / EAR_SCALE
EAR_BEND_START = 2.4 * EAR_SCALE
EAR_TIP_BEND = 0.14 / EAR_SCALE
# Radio del canto redondeado de la oreja. Se redondeó por la muestra lisa, que salía
# con el borde dentado; en cubitos solo cambia el color de algunas caras del borde.
EAR_RIM_RADIUS = 0.2

# Cola: sale de atrás, baja al suelo y rodea la pata trasera izquierda (-X).
TAIL_ROOT = (0.0, 3.2, -8.0)
TAIL_CENTER_Z = -0.6
TAIL_RADII_XZ = (6.1, 8.6)
TAIL_START_HEIGHT = 2.6
TAIL_ANGLES_DEGREES = (-90.0, -235.0)
TAIL_THICKNESS = (0.95, 0.45)
TAIL_SEGMENTS = 14

# Caja que contiene a Stella entera, con margen: (mínimo, máximo) en cm.
BOUNDS = ((-9.0, -0.5, -11.5), (9.0, 31.0, 11.0))


@dataclass(frozen=True)
class Stella:
    """Stella sentada. Los parámetros ajustan lo fino a cada estilo.

    ear_thickness: grosor de las orejas; en cubitos, dos cubitos, para que la lámina
        curva no quede con huecos.
    pupil_width, pupil_height: ancho y alto de la pupila, de punta a punta.
    has_amber: False quita el toque ámbar junto a la pupila, que en cubitos pinta de
        amarillo el ojo entero.
    """

    ear_thickness: float = 0.4
    pupil_width: float = PUPIL_WIDTH
    pupil_height: float = PUPIL_HEIGHT
    has_amber: bool = True

    def distance(self, points: np.ndarray) -> np.ndarray:
        """Distancia de cada punto a la piel: negativa adentro."""
        return self._evaluate(points, track_material=False)[0]

    def material(self, points: np.ndarray) -> np.ndarray:
        """Qué parte de la piel queda más cerca de cada punto (SKIN, HEAD, …)."""
        material = self._evaluate(points, track_material=True)[1]
        assert material is not None
        return material

    def color(
        self,
        points: np.ndarray,
        spot_points: np.ndarray | None = None,
    ) -> np.ndarray:
        """Color sRGB (de 0 a 1) de la piel en cada punto.

        spot_points, si se da, decide dónde caen las manchas claras: en cubitos se usa
        el centro de cada cubito, para que el cubito entero sea de un solo tono.
        """
        if spot_points is None:
            spot_points = points
        material = self.material(points)
        colors = np.zeros((*points.shape[:-1], 3))
        painters = {
            SKIN: _skin_color,
            HEAD: _head_color,
            LID: _lid_color,
            EAR: self._ear_color,
            EYE: self._eye_color,
            NOSE: lambda subset, _spots: np.broadcast_to(NOSE_COLOR, subset.shape),
            PAW: _paw_color,
        }
        for code, paint in painters.items():
            chosen = material == code
            if np.any(chosen):
                colors[chosen] = paint(points[chosen], spot_points[chosen])
        return colors

    def _evaluate(
        self,
        points: np.ndarray,
        track_material: bool,
    ) -> tuple[np.ndarray, np.ndarray | None]:
        shape = _Shape(track_material)
        mirrored = sdf.mirror_x(points)

        # Cuerpo: cadera, panza, torso y pecho, muy unidos entre sí. Una unión más
        # suave también le suma volumen: con 2.0 en la panza, se veía panzona.
        shape.add(sdf.ellipsoid(points, *HIP), SKIN, 0.0)
        shape.add(sdf.ellipsoid(points, *BELLY), SKIN, 1.5)
        shape.add(sdf.round_cone(points, *TORSO), SKIN, 1.6)
        shape.add(sdf.ellipsoid(points, *CHEST), SKIN, 1.5)

        # Patas de atrás: el muslo doblado al costado y el pie apoyado hacia adelante.
        shape.add(sdf.ellipsoid(mirrored, *THIGH, THIGH_TURN), SKIN, 1.0)
        shape.add(sdf.round_cone(mirrored, *HIND_LEG), SKIN, 0.6)
        shape.add(sdf.ellipsoid(mirrored, *HIND_PAW), PAW, 0.4)

        # Patas de adelante: rectas, delgadas y largas, como las de ella.
        shape.add(sdf.round_cone(mirrored, *UPPER_ARM), SKIN, 0.8)
        shape.add(sdf.round_cone(mirrored, *FOREARM), SKIN, 0.5)
        shape.add(sdf.ellipsoid(mirrored, *FRONT_PAW), PAW, 0.35)

        shape.add(sdf.round_cone(points, *NECK), SKIN, 1.2)
        self._add_head(shape, points, mirrored)
        shape.add(self._ear(mirrored), EAR, 0.4)
        _add_tail(shape, points)

        # El suelo corta lo que queda debajo: así se apoya plana, no en un punto.
        assert shape.distance is not None
        return np.maximum(shape.distance, -points[..., 1]), shape.material

    def _add_head(
        self,
        shape: _Shape,
        points: np.ndarray,
        mirrored: np.ndarray,
    ) -> None:
        shape.add(sdf.ellipsoid(points, *SKULL), HEAD, 1.0)
        shape.add(sdf.ellipsoid(mirrored, *CHEEK), HEAD, 0.7)
        shape.add(sdf.ellipsoid(mirrored, *BROW), HEAD, 0.5)
        shape.add(sdf.ellipsoid(points, *BRIDGE, BRIDGE_TURN), HEAD, 0.6)
        shape.add(sdf.ellipsoid(points, *MUZZLE), HEAD, 0.5)
        shape.add(sdf.ellipsoid(mirrored, *WHISKER_PAD), HEAD, 0.3)
        shape.add(sdf.ellipsoid(points, *CHIN), HEAD, 0.4)
        shape.add(sdf.ellipsoid(points, *NOSE_PIECE), NOSE, 0.15)

        # El ojo: se abre un hueco con forma de limón y se pone el globo detrás.
        eye_local = sdf.to_local(mirrored, EYE_CENTER, EYE_TURN)
        opening = _eye_opening(eye_local)
        shape.cut(np.maximum(opening, -eye_local[..., 2]), 0.12)
        shape.add(sdf.sphere(eye_local, (0.0, 0.0, 0.0), EYE_RADIUS), EYE, 0.0)
        lid = np.maximum(
            sdf.sphere(eye_local, (0.0, 0.0, 0.0), EYE_RADIUS + LID_THICKNESS),
            _lid_edge(eye_local) - eye_local[..., 1],
        )
        shape.add(np.maximum(lid, _lemon(eye_local) - 0.25), LID, 0.06)

    def _ear(self, mirrored: np.ndarray) -> np.ndarray:
        local = sdf.to_local(mirrored, EAR_BASE, EAR_TURN)
        outline, side = _ear_outline_and_side(local)
        shell = np.abs(side) - self.ear_thickness / 2
        rim_radius = min(EAR_RIM_RADIUS, self.ear_thickness / 2)
        sheet = sdf.round_intersection(outline, shell, rim_radius)
        # Lo que queda de la oreja por debajo de su base iría dentro de la cabeza.
        below_base = -(local[..., 1] + 0.8)
        return np.maximum(sheet, below_base)

    def _ear_color(self, points: np.ndarray, spot_points: np.ndarray) -> np.ndarray:
        local = sdf.to_local(sdf.mirror_x(points), EAR_BASE, EAR_TURN)
        outline, side = _ear_outline_and_side(local)
        height = local[..., 1]
        inner = sdf.mix_colors(
            EAR_DEEP_COLOR, EAR_INNER_COLOR, sdf.smoothstep(0.0, 3.0, height)
        )
        inner = sdf.mix_colors(
            inner, EAR_RIM_COLOR, sdf.smoothstep(-0.45, -0.1, outline)
        )
        outer = _skin_color(points, spot_points)
        facing_front = sdf.smoothstep(-0.05, 0.05, side)
        return sdf.mix_colors(outer, inner, facing_front)

    def _iris_color(self, points: np.ndarray) -> np.ndarray:
        """Color sRGB del ojo en cada punto, sin la pupila."""
        local = sdf.to_local(sdf.mirror_x(points), EYE_CENTER, EYE_TURN)
        u, v = local[..., 0], local[..., 1]
        radius = np.sqrt(u * u + v * v) / EYE_HALF_WIDTH
        amber = sdf.smoothstep(0.55, 0.15, radius) if self.has_amber else 0.0
        color = sdf.mix_colors(IRIS_COLOR, IRIS_AMBER_COLOR, amber)
        return sdf.mix_colors(color, LIMBUS_COLOR, sdf.smoothstep(0.75, 0.95, radius))

    def _eye_color(self, points: np.ndarray, _spot_points: np.ndarray) -> np.ndarray:
        local = sdf.to_local(sdf.mirror_x(points), EYE_CENTER, EYE_TURN)
        u, v = local[..., 0], local[..., 1]
        # La pupila: un óvalo vertical; si es muy angosto, una rendija.
        pupil_half = (
            self.pupil_width
            / 2
            * np.sqrt(np.clip(1.0 - (v / (self.pupil_height / 2)) ** 2, 0.0, 1.0))
        )
        in_pupil = sdf.smoothstep(pupil_half + 0.03, pupil_half - 0.03, np.abs(u))
        return sdf.mix_colors(self._iris_color(points), PUPIL_COLOR, in_pupil)


class _Shape:
    """Va uniendo piezas y, si se pide, recuerda cuál queda más cerca de cada punto."""

    def __init__(self, track_material: bool) -> None:
        self.distance: np.ndarray | None = None
        self.material: np.ndarray | None = None
        self._track_material = track_material
        self._closest: np.ndarray | None = None

    def add(self, piece: np.ndarray, material: int, blend: float) -> None:
        """Une una pieza a la figura; blend es el ancho de la juntura en cm."""
        if self.distance is None:
            self.distance = piece
        else:
            self.distance = sdf.smooth_union(self.distance, piece, blend)
        if not self._track_material:
            return
        closeness = np.abs(piece)
        if self._closest is None:
            self._closest = closeness
            self.material = np.full(piece.shape, material, dtype=np.int8)
            return
        assert self.material is not None
        closer = closeness < self._closest
        self._closest = np.where(closer, closeness, self._closest)
        self.material = np.where(closer, np.int8(material), self.material)

    def cut(self, piece: np.ndarray, blend: float) -> None:
        """Le quita una pieza a la figura."""
        assert self.distance is not None
        self.distance = sdf.smooth_subtract(self.distance, piece, blend)


def _lemon(eye_local: np.ndarray) -> np.ndarray:
    """Distancia en el plano del ojo a su abertura: un limón con la punta de afuera
    más alta. Negativa adentro."""
    tilt = np.radians(EYE_TILT_DEGREES)
    u = eye_local[..., 0] * np.cos(tilt) + eye_local[..., 1] * np.sin(tilt)
    v = -eye_local[..., 0] * np.sin(tilt) + eye_local[..., 1] * np.cos(tilt)
    # Dos círculos que se cruzan: la parte común tiene las puntas finas de un limón.
    offset = (EYE_HALF_WIDTH**2 - EYE_HALF_HEIGHT**2) / (2 * EYE_HALF_HEIGHT)
    radius = offset + EYE_HALF_HEIGHT
    upper = np.sqrt(u * u + (v + offset) ** 2) - radius
    lower = np.sqrt(u * u + (v - offset) ** 2) - radius
    return np.maximum(upper, lower)


def _lid_edge(eye_local: np.ndarray) -> np.ndarray:
    """Altura del borde del párpado de arriba, en las coordenadas del ojo."""
    return np.full(eye_local.shape[:-1], LID_EDGE)


def _eye_opening(eye_local: np.ndarray) -> np.ndarray:
    """Lo que se ve del ojo: el limón menos lo que tapa el párpado de arriba."""
    return np.maximum(_lemon(eye_local), eye_local[..., 1] - _lid_edge(eye_local))


def _ear_outline_and_side(local: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Silueta de la oreja en su plano y de qué lado de la lámina queda cada punto.

    La silueta tiene los bordes abombados, más arriba de la mitad. La lámina se curva:
    los bordes van hacia adelante (la oreja es una cuchara) y la punta se dobla hacia
    atrás. side > 0 es el lado de adentro, el que mira al frente.
    """
    u, v, w = local[..., 0], local[..., 1], local[..., 2]
    outline = sdf.uneven_capsule_2d(u, v, EAR_BASE_RADIUS, EAR_TIP_RADIUS, EAR_LENGTH)
    reach = EAR_LENGTH + EAR_TIP_RADIUS
    outline = outline - EAR_BULGE * np.sin(np.pi * np.clip(v / reach, 0.0, 1.0))
    bend = np.maximum(v - EAR_BEND_START, 0.0)
    middle = EAR_CUP * u * u - EAR_TIP_BEND * bend * bend
    # Donde la lámina se curva mucho, w - middle crece más rápido que la distancia de
    # verdad: dividir por su pendiente mantiene el grosor de la oreja parejo.
    slope = np.sqrt(1.0 + (2 * EAR_CUP * u) ** 2 + (2 * EAR_TIP_BEND * bend) ** 2)
    return outline, (w - middle) / slope


def _tail_pieces() -> list[tuple[np.ndarray, np.ndarray, float, float]]:
    """Los tramos de la cola: (inicio, fin, radio inicial, radio final)."""
    start_angle, end_angle = np.radians(TAIL_ANGLES_DEGREES)
    steps = np.linspace(0.0, 1.0, TAIL_SEGMENTS + 1)
    angles = start_angle + (end_angle - start_angle) * steps
    radii = TAIL_THICKNESS[0] + (TAIL_THICKNESS[1] - TAIL_THICKNESS[0]) * steps
    # Empieza alta, donde sale del cuerpo, y baja hasta apoyarse en el suelo.
    lift = (TAIL_START_HEIGHT - radii[0]) * (1.0 - sdf.smoothstep(0.0, 0.3, steps))
    centers = np.stack(
        [
            TAIL_RADII_XZ[0] * np.cos(angles),
            radii + lift,
            TAIL_CENTER_Z + TAIL_RADII_XZ[1] * np.sin(angles),
        ],
        axis=-1,
    )
    pieces = [(np.array(TAIL_ROOT), centers[0], radii[0] * 1.1, radii[0])]
    for index in range(TAIL_SEGMENTS):
        pieces.append(
            (centers[index], centers[index + 1], radii[index], radii[index + 1])
        )
    return pieces


TAIL_PIECES = _tail_pieces()


def _add_tail(shape: _Shape, points: np.ndarray) -> None:
    for index, piece in enumerate(TAIL_PIECES):
        blend = 0.8 if index == 0 else 0.12
        shape.add(sdf.round_cone(points, *piece), SKIN, blend)


def _spots(spot_points: np.ndarray) -> np.ndarray:
    """Cuánto de mancha clara hay en cada punto: 0 nada, 1 mancha."""
    noise = 0.6 * sdf.value_noise(spot_points * 1.9, seed=11)
    noise += 0.4 * sdf.value_noise(spot_points * 4.3, seed=12)
    return sdf.smoothstep(0.64, 0.72, noise)


def _mottled(
    color: np.ndarray,
    spot_points: np.ndarray,
    amount: float = 0.16,
) -> np.ndarray:
    """Varía un poco el tono en manchones grandes, como la piel de verdad."""
    patches = sdf.value_noise(spot_points * 0.35, seed=13)
    return color * (1.0 - amount / 2 + amount * patches)[..., None]


def _skin_color(points: np.ndarray, spot_points: np.ndarray) -> np.ndarray:
    color = _mottled(np.broadcast_to(BODY_COLOR, points.shape), spot_points)
    return sdf.mix_colors(color, SPOT_COLOR, _spots(spot_points))


def _paw_color(points: np.ndarray, spot_points: np.ndarray) -> np.ndarray:
    color = _mottled(np.broadcast_to(PAW_COLOR, points.shape), spot_points, 0.08)
    return sdf.mix_colors(color, SPOT_COLOR, 0.5 * _spots(spot_points))


def _head_color(points: np.ndarray, spot_points: np.ndarray) -> np.ndarray:
    x = np.abs(points[..., 0])
    height = points[..., 1] - EYE_CENTER[1]
    depth = points[..., 2]
    color = _mottled(np.broadcast_to(FOREHEAD_COLOR, points.shape), spot_points, 0.1)

    # Surcos verticales en la frente, entre las orejas, que se abren hacia arriba.
    forehead = sdf.smoothstep(0.7, 1.2, height) * sdf.smoothstep(2.6, 2.0, x)
    spread = x / (0.32 + 0.07 * np.maximum(height - 0.9, 0.0))
    spread += 0.15 * np.sin(2.3 * height + 4.0 * x)
    broken = sdf.smoothstep(0.35, 0.6, sdf.value_noise(spot_points * 2.5, seed=21))
    grooves = sdf.smoothstep(0.6, 0.9, np.cos(2 * np.pi * spread))
    color = sdf.mix_colors(color, GROOVE_COLOR, 0.6 * grooves * broken * forehead)

    # Alrededor de los ojos la piel es más clara.
    eye_local = sdf.to_local(sdf.mirror_x(points), EYE_CENTER, EYE_TURN)
    around_eye = sdf.smoothstep(0.7, 0.15, _lemon(eye_local))
    color = sdf.mix_colors(color, EYE_RING_COLOR, 0.7 * around_eye)

    # El antifaz: baja del centro de la frente al puente, la nariz y el hocico.
    half_width = np.interp(
        height,
        [-3.2, -1.8, -0.8, 0.0, 1.0, 2.0, 3.0],
        [1.1, 1.6, 1.3, 1.0, 0.75, 0.45, 0.2],
    )
    strength = np.interp(height, [-3.2, -2.4, 1.2, 2.6, 3.4], [0.55, 1, 1, 0.45, 0])
    front = sdf.smoothstep(SKULL[0][2] + 0.8, SKULL[0][2] + 1.8, depth)
    mask = sdf.smoothstep(half_width + 0.3, half_width - 0.3, x) * strength * front
    color = sdf.mix_colors(color, MASK_COLOR, mask)

    # Unas pocas manchas claras en los cachetes y la nuca.
    return sdf.mix_colors(color, SPOT_COLOR, 0.6 * _spots(spot_points) * (1 - mask))


def _lid_color(points: np.ndarray, spot_points: np.ndarray) -> np.ndarray:
    eye_local = sdf.to_local(sdf.mirror_x(points), EYE_CENTER, EYE_TURN)
    color = sdf.mix_colors(_head_color(points, spot_points), EYE_RING_COLOR, 0.5)
    # El borde del párpado es oscuro, como un delineado.
    above_edge = eye_local[..., 1] - _lid_edge(eye_local)
    return sdf.mix_colors(
        color, LID_MARGIN_COLOR, sdf.smoothstep(0.3, 0.08, above_edge)
    )
