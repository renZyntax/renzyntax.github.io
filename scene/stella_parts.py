"""Stella partida en las piezas que se mueven en el cuarto.

Descansa y camina con dos cuerpos que comparten la cabeza:

- Sentada es la figura de stella.py, cortada en tres: el cuerpo, la pata de adelante que
  se lame y la cabeza. Juntas se ven igual que la figura entera.
- De pie es un esqueleto: un hueso rígido por malla, con las puntas redondas para que al
  doblarse no quede un hueco. Vienen en línea, con las patas rectas y la cola estirada:
  quien los dobla es la página.

Unidades en centímetros, con los ejes de stella.py: Y hacia arriba y Stella mirando a
+Z. El origen de cada pieza es la articulación alrededor de la que gira, y de la
distancia entre dos articulaciones salen los largos de los huesos.
"""

import math
from collections.abc import Callable
from dataclasses import dataclass, replace

import numpy as np

from scene import pieces, sdf, stella, voxels

# En el cuarto va 1.5 veces más grande que en la vida real: así se le ve la cara.
ROOM_SCALE = 1.5

TONGUE_COLOR = sdf.hex_color("#e88f9c")
TONGUE_VOXEL_SIZE = 0.4
# Las uñas de amasar: cuatro por zarpa, claras y curvas, como en sus fotos.
CLAW_COLOR = sdf.hex_color("#f3e6cd")
CLAW_VOXEL_SIZE = 0.3
CLAW_OFFSETS = (-0.9, -0.3, 0.3, 0.9)

# Sentada: el cuello, donde gira la cabeza, y el hombro de la pata que se lame. Es la
# del lado +X, el contrario a la cola.
SIT_NECK = stella.NECK[1]
SIT_SHOULDER = stella.UPPER_ARM[0]

# De pie: el espinazo va a lo largo de Z y las patas, rectas hacia abajo.
PELVIS = (0.0, 12.4, -6.0)
CHEST = (0.0, 12.4, 5.0)
NECK_BASE = (0.0, 13.8, 7.4)
HEAD = (0.0, 13.8, 12.4)
SHOULDER = (2.0, 12.0, 5.6)
HIP = (1.9, 11.6, -6.6)
TAIL_BASE = (0.0, 13.6, -9.4)
PELVIS_CENTER = (0.0, 12.1, -6.6)
CHEST_CENTER = (0.0, 11.8, 5.4)

FRONT_UPPER_LENGTH = 4.8
FRONT_LOWER_LENGTH = 6.0
HIND_UPPER_LENGTH = 5.4
HIND_LOWER_LENGTH = 5.6
HIND_FOOT_LENGTH = 3.6
# Del tobillo a la planta: dos cubitos.
ANKLE_HEIGHT = 1.2

TAIL_BONES = 7
TAIL_BONE_LENGTH = 2.7
TAIL_RADII = (1.0, 0.45)

# La abertura del ojo, medida desde su centro: el borde del párpado cuando está a medio
# cerrar, y la raya oscura que queda abajo cuando está cerrado.
HALF_LID_EDGE = -0.1
CLOSED_LID_EDGE = -0.45


@dataclass(frozen=True)
class StellaPart:
    """Una pieza lista para el modelo: su malla, con la articulación en el origen."""

    name: str
    joint: pieces.Point3
    mesh: voxels.Mesh


@dataclass(frozen=True)
class _Bone:
    """Un hueso de Stella de pie, con sus figuras en las coordenadas de ella."""

    name: str
    joint: pieces.Point3
    parts: tuple[pieces.Part, ...]


@dataclass(frozen=True)
class _Lidded:
    """Stella con el párpado de arriba bajado hasta una altura del ojo."""

    model: stella.Stella
    lid_edge: float

    def distance(self, points: np.ndarray) -> np.ndarray:
        """Distancia de cada punto a la piel: el párpado no cambia la forma."""
        return self.model.distance(points)

    def color(
        self,
        points: np.ndarray,
        spot_points: np.ndarray | None = None,
    ) -> np.ndarray:
        """Color de la piel, con el párpado pintado sobre el ojo."""
        if spot_points is None:
            spot_points = points
        colors = self.model.color(points, spot_points)
        above_edge = points[..., 1] - stella.EYE_CENTER[1] - self.lid_edge
        on_eye = self.model.material(points) == stella.EYE
        lid = on_eye & (above_edge > 0)
        margin = on_eye & (np.abs(above_edge) <= 0.35)
        if np.any(lid):
            skin = stella.head_color(points[lid], spot_points[lid])
            colors[lid] = sdf.mix_colors(skin, stella.EYE_RING_COLOR, 0.5)
        colors[margin] = stella.LID_MARGIN_COLOR
        return colors


def _down(joint: pieces.Point3, length: float) -> pieces.Point3:
    """El punto que queda a esa distancia, justo debajo de una articulación."""
    return joint[0], joint[1] - length, joint[2]


def _skin_cone(
    start: pieces.Point3,
    end: pieces.Point3,
    start_radius: float,
    end_radius: float,
) -> pieces.Part:
    return pieces.cone_part(start, end, start_radius, end_radius, stella.skin_color)


def _skin_ellipsoid(center: pieces.Point3, radii: pieces.Point3) -> pieces.Part:
    return pieces.ellipsoid_part(center, radii, stella.skin_color)


def _build_spine() -> tuple[_Bone, ...]:
    """Cadera, panza, pecho y cuello. Es flaca: ancha, parecía un conejo panzón."""
    middle = (0.0, PELVIS[1] + 0.7, (PELVIS[2] + CHEST[2]) / 2)
    return (
        _Bone("pelvis", PELVIS, (_skin_ellipsoid(PELVIS_CENTER, (2.7, 3.3, 3.8)),)),
        # La panza va un poco arqueada: el lomo de ella es una curva, no una tabla.
        _Bone(
            "belly",
            PELVIS,
            (
                _skin_cone(PELVIS, middle, 2.7, 2.6),
                _skin_cone(middle, CHEST, 2.6, 2.75),
            ),
        ),
        _Bone("chest", CHEST, (_skin_ellipsoid(CHEST_CENTER, (2.7, 4.0, 3.5)),)),
        _Bone("neck", NECK_BASE, (_skin_cone(NECK_BASE, HEAD, 2.6, 2.2),)),
    )


def _build_legs() -> tuple[_Bone, ...]:
    """Una pata de adelante y una de atrás: la página usa cada una de los dos lados."""
    elbow = _down(SHOULDER, FRONT_UPPER_LENGTH)
    wrist = _down(elbow, FRONT_LOWER_LENGTH)
    knee = _down(HIP, HIND_UPPER_LENGTH)
    heel = _down(knee, HIND_LOWER_LENGTH)
    toes = _down(heel, HIND_FOOT_LENGTH)
    paw_center = (wrist[0], wrist[1] - 0.45, wrist[2] + 0.55)
    thigh_center = (HIP[0], HIP[1] - 1.7, HIP[2] + 0.1)
    return (
        _Bone("front_upper", SHOULDER, (_skin_cone(SHOULDER, elbow, 1.6, 1.2),)),
        _Bone("front_lower", elbow, (_skin_cone(elbow, wrist, 1.2, 0.9),)),
        _Bone(
            "paw",
            wrist,
            (pieces.ellipsoid_part(paw_center, (1.1, 0.78, 1.5), stella.paw_color),),
        ),
        _Bone(
            "hind_upper",
            HIP,
            (
                _skin_cone(HIP, knee, 1.9, 1.3),
                _skin_ellipsoid(thigh_center, (1.5, 3.3, 2.5)),
            ),
        ),
        _Bone("hind_lower", knee, (_skin_cone(knee, heel, 1.3, 0.85),)),
        _Bone("hind_foot", heel, (_skin_cone(heel, toes, 0.9, 0.85),)),
    )


def _build_tail() -> tuple[_Bone, ...]:
    """La cola, en tramos cada vez más finos."""
    x, y, z = TAIL_BASE
    radii = np.linspace(*TAIL_RADII, TAIL_BONES + 1)
    joints = [(x, y, z - TAIL_BONE_LENGTH * index) for index in range(TAIL_BONES + 1)]
    return tuple(
        _Bone(
            f"tail_{index + 1}",
            joints[index],
            (
                _skin_cone(
                    joints[index],
                    joints[index + 1],
                    float(radii[index]),
                    float(radii[index + 1]),
                ),
            ),
        )
        for index in range(TAIL_BONES)
    )


def _build_tongue() -> _Bone:
    """La lengua: sale de la boca, bajo la nariz, y cuelga un poco."""
    x, y, z = SIT_NECK
    low = (x - 0.6, y - 0.8, z + 4.2)
    high = (x + 0.6, y + 0.4, z + 5.0)
    return _Bone("tongue", SIT_NECK, (pieces.box_part(low, high, TONGUE_COLOR),))


def _build_claws(wrist: pieces.Point3) -> _Bone:
    """Las uñas de una zarpa, ya afuera: la página las guarda y las saca."""
    x, y, z = wrist
    parts = []
    for offset in CLAW_OFFSETS:
        left, right = x + offset - 0.15, x + offset + 0.15
        # La punta baja un cubito: así se ve curva.
        parts.append(
            pieces.box_part(
                (left, y - 0.6, z + 1.2), (right, y - 0.3, z + 2.7), CLAW_COLOR
            )
        )
        parts.append(
            pieces.box_part(
                (left, y - 0.9, z + 2.4), (right, y - 0.6, z + 3.0), CLAW_COLOR
            )
        )
    return _Bone("claws", wrist, tuple(parts))


def _build_bone_mesh(bone: _Bone, voxel_size: float) -> voxels.Mesh:
    """Arma la malla de un hueso suelto, con su articulación en el (0, 0, 0).

    voxels supone que la primera fila de cubitos toca el suelo y no le pone las caras de
    abajo. Una pata que se levanta las necesita: se arma una fila más arriba.
    """
    low_y = min(part.low[1] for part in bone.parts)
    rows_below = math.ceil((bone.joint[1] - low_y) / voxel_size) + 1
    lift = rows_below * voxel_size
    piece = pieces.Piece(
        bone.name,
        bone.parts,
        voxel_size,
        voxels.ALL_SIDES,
        anchor=_down(bone.joint, lift),
    )
    grid = voxels.voxelize(piece.distance, piece.bounds, voxel_size)
    return _move(voxels.build_mesh(grid, piece), (0.0, -lift, 0.0))


def _move(mesh: voxels.Mesh, step: pieces.Point3) -> voxels.Mesh:
    return replace(mesh, positions=mesh.positions + np.asarray(step, dtype=np.float32))


def _head_distance(points: np.ndarray) -> np.ndarray:
    """Distancia al cráneo y la cara, sin las orejas ni lo suave de las junturas."""
    mirrored = sdf.mirror_x(points)
    distances = [
        sdf.ellipsoid(points, *stella.SKULL),
        sdf.ellipsoid(mirrored, *stella.CHEEK),
        sdf.ellipsoid(points, *stella.MUZZLE),
        sdf.ellipsoid(points, *stella.CHIN),
    ]
    return np.minimum.reduce(distances)


def _leg_distance(points: np.ndarray) -> np.ndarray:
    """Distancia a la pata de adelante del lado +X."""
    distances = [
        sdf.round_cone(points, *stella.UPPER_ARM),
        sdf.round_cone(points, *stella.FOREARM),
        sdf.ellipsoid(points, *stella.FRONT_PAW),
    ]
    return np.minimum.reduce(distances)


def _body_distance(points: np.ndarray) -> np.ndarray:
    """Distancia a lo que queda bajo la cabeza, sin las patas."""
    distances = [
        sdf.ellipsoid(points, *stella.HIP),
        sdf.round_cone(points, *stella.TORSO),
        sdf.ellipsoid(points, *stella.CHEST),
        sdf.round_cone(points, *stella.NECK),
    ]
    return np.minimum.reduce(distances)


def _build_sitting(model: stella.Stella, voxel_size: float) -> tuple[StellaPart, ...]:
    """Corta a Stella sentada en cuerpo, pata, cabeza y ojos.

    Lo que se ve con ella quieta sale con el color y la sombra de la figura entera.
    Donde dos piezas se juntan, cada una lleva además las caras que la otra tapa: asoman
    cuando la cabeza o la pata se mueven.
    """
    grid = voxels.voxelize(model.distance, stella.BOUNDS, voxel_size)
    indices = np.argwhere(grid.filled)
    centers = grid.centers(indices).astype(np.float32)
    material = model.material(centers)

    is_face = ~np.isin(material, (stella.SKIN, stella.PAW))
    is_head = is_face | (_head_distance(centers) < 0)
    is_leg = (centers[:, 0] > 0) & (_leg_distance(centers) < 0.3) & ~is_face
    is_leg &= _leg_distance(centers) < _body_distance(centers)
    is_body = (~is_face & ~is_leg) | (_body_distance(centers) < 0)
    is_eye = _find_eyes(grid, model, indices)

    def build_part(
        name: str,
        joint: pieces.Point3,
        chosen: np.ndarray,
        own_distance: Callable[[np.ndarray], np.ndarray],
    ) -> StellaPart:
        own_filled = _fill(grid, indices[chosen])
        shown = voxels.build_mesh(
            grid, model, only=_fill(grid, indices[chosen & ~is_eye])
        )
        hidden = voxels.build_mesh(
            voxels.VoxelGrid(own_filled, grid.origin, grid.size),
            model,
            shadow_distance=own_distance,
            covered_by=grid,
        )
        mesh = voxels.merge_meshes((shown, hidden))
        return StellaPart(name, joint, _move(mesh, _opposite(joint)))

    eyes = _fill(grid, indices[is_eye])
    lids = (
        ("eyes", model),
        ("lids_half", _Lidded(model, HALF_LID_EDGE)),
        ("lids", _Lidded(model, CLOSED_LID_EDGE)),
    )
    return (
        build_part("sit_body", SIT_NECK, is_body, _body_distance),
        build_part("sit_leg", SIT_SHOULDER, is_leg, _leg_distance),
        build_part("head", SIT_NECK, is_head, _head_distance),
        *(
            StellaPart(
                name,
                SIT_NECK,
                _move(voxels.build_mesh(grid, painted, only=eyes), _opposite(SIT_NECK)),
            )
            for name, painted in lids
        ),
    )


def _find_eyes(
    grid: voxels.VoxelGrid,
    model: stella.Stella,
    indices: np.ndarray,
) -> np.ndarray:
    """Qué cubitos llevan alguna cara pintada de ojo: son los que tapa el párpado."""
    centers = grid.centers(indices).astype(np.float32)
    near_eye = np.zeros(len(indices), dtype=bool)
    for axis, sign in voxels.ALL_SIDES:
        normal = np.zeros(3, dtype=np.float32)
        normal[axis] = sign
        on_skin = sdf.project_to_surface(
            model.distance, centers + normal * (grid.size / 2), 2, max_step=grid.size
        )
        near_eye |= model.material(on_skin) == stella.EYE
    return near_eye


def _fill(grid: voxels.VoxelGrid, indices: np.ndarray) -> np.ndarray:
    """Una grilla como la de Stella, solo con esos cubitos llenos."""
    filled = np.zeros_like(grid.filled)
    filled[tuple(indices.T)] = True
    return filled


def _opposite(point: pieces.Point3) -> pieces.Point3:
    return -point[0], -point[1], -point[2]


def build_parts(model: stella.Stella, voxel_size: float) -> tuple[StellaPart, ...]:
    """Devuelve todas las piezas de Stella: las de sentada y los huesos de pie."""
    bones = (*_build_spine(), *_build_legs(), *_build_tail())
    wrist = _down(SHOULDER, FRONT_UPPER_LENGTH + FRONT_LOWER_LENGTH)
    small_parts = (
        (_build_tongue(), TONGUE_VOXEL_SIZE),
        (_build_claws(wrist), CLAW_VOXEL_SIZE),
    )
    return (
        *_build_sitting(model, voxel_size),
        *(
            StellaPart(part.name, part.joint, _build_bone_mesh(part, size))
            for part, size in small_parts
        ),
        *(
            StellaPart(bone.name, bone.joint, _build_bone_mesh(bone, voxel_size))
            for bone in bones
        ),
    )
