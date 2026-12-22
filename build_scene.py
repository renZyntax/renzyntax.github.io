"""Arma los modelos 3D a partir de scene/ y los escribe como archivos .glb.

Arma en cubitos el cuarto, el avatar y a Stella, con numpy y pygltflib: el estilo que él
eligió en la Fase 4 (2026-12-16). El avatar y Stella van aparte, partidos en las piezas
que se mueven.

Uso: .venv/bin/python build_scene.py --out CARPETA
"""

import argparse
import dataclasses
import functools
import gzip
import sys
import time
from pathlib import Path

import numpy as np
import pygltflib

from scene import (
    avatar,
    gltf,
    pieces,
    room,
    skill_logos,
    stella,
    stella_parts,
    voxels,
)

# Con cubitos de 0.8 cm las orejas pierden su curva; con 0.6 cm se nota.
VOXEL_SIZE_CM = 0.6
VOXEL_FILE_NAME = "stella-voxels.glb"
ROOM_FILE_NAME = "cuarto.glb"
AVATAR_FILE_NAME = "avatar.glb"
STELLA_FILE_NAME = "stella.glb"


def make_voxel_stella() -> stella.Stella:
    """Devuelve a Stella con lo fino ajustado a los cubitos.

    La oreja, de dos cubitos de grosor para que la lámina curva no quede con huecos;
    la pupila, una rendija de un cubito de ancho, y sin el ámbar, que pintaría el ojo
    de amarillo.
    """
    return stella.Stella(
        ear_thickness=2 * VOXEL_SIZE_CM,
        pupil_width=VOXEL_SIZE_CM,
        pupil_height=stella.SLIT_HEIGHT,
        has_amber=False,
    )


def build_voxel_stella(path: Path) -> None:
    """Escribe en path la muestra en cubitos."""
    model = make_voxel_stella()
    grid = voxels.voxelize(model.distance, stella.BOUNDS, VOXEL_SIZE_CM)
    gltf.write_glb(path, voxels.build_mesh(grid, model))


def _shifted_scene_distance(
    points: np.ndarray,
    origin: tuple[float, float, float],
) -> np.ndarray:
    """Evalúa la distancia del cuarto para puntos en coordenadas de una pieza."""
    return room.scene_distance(points + np.asarray(origin, dtype=points.dtype))


def _own_shadow_distance(
    points: np.ndarray,
    origin: tuple[float, float, float],
    piece: pieces.Piece,
) -> np.ndarray:
    """Evalúa la distancia al cuarto y a la pieza en coordenadas de la pieza."""
    return np.minimum(_shifted_scene_distance(points, origin), piece.distance(points))


def build_room_nodes() -> list[gltf.SceneNode]:
    """Arma los nodos del cuarto en cubitos, sin lo que va en otros archivos."""
    nodes: list[gltf.SceneNode] = []
    for piece in room.build_pieces():
        grid = voxels.voxelize(piece.distance, piece.bounds, piece.voxel_size)
        shadow = functools.partial(_shifted_scene_distance, origin=piece.origin)
        if piece.name in room.MOVING_PIECES:
            shadow = functools.partial(
                _own_shadow_distance, origin=piece.origin, piece=piece
            )
        mesh = voxels.build_mesh(
            grid,
            piece,
            sides=piece.sides,
            shadow_distance=shadow,
            far_shadow_reach=room.ROOM_SHADOW_REACH,
        )
        decals = (
            skill_logos.build_logo_decals(piece.origin)
            if piece.name == "skill_cubes"
            else ()
        )
        nodes.append(
            gltf.SceneNode(piece.name, mesh, translation=piece.origin, decals=decals)
        )
    return nodes


def build_room(path: Path) -> None:
    """Escribe en path el cuarto completo en cubitos."""
    gltf.write_scene_glb(path, build_room_nodes())


def _build_limb_mesh(
    limb: avatar.Limb,
    whole: pieces.Piece,
    grid: voxels.VoxelGrid,
) -> voxels.Mesh:
    """Arma la malla de una parte del avatar, con su articulación en el (0, 0, 0).

    Lo que se ve con el avatar quieto sale con el color y la sombra del avatar entero,
    para que las partes juntas se vean como una sola figura. Lo que solo asoma cuando
    la parte se mueve lleva la sombra de la parte sola.
    """
    piece = pieces.Piece(
        limb.name, limb.parts, whole.voxel_size, limb.sides, anchor=whole.origin
    )
    own_grid = voxels.voxelize(piece.distance, whole.bounds, whole.voxel_size)
    shown = voxels.build_mesh(
        grid,
        whole,
        sides=limb.sides,
        shadow_distance=functools.partial(
            _own_shadow_distance, origin=whole.origin, piece=whole
        ),
        far_shadow_reach=room.ROOM_SHADOW_REACH,
        only=own_grid.filled,
    )
    hidden = voxels.build_mesh(own_grid, piece, sides=limb.sides, covered_by=grid)
    mesh = voxels.merge_meshes((shown, hidden))
    to_joint = np.asarray(whole.origin) - np.asarray(limb.joint)
    return dataclasses.replace(mesh, positions=mesh.positions + to_joint)


def build_avatar_nodes() -> list[gltf.SceneNode]:
    """Arma un nodo por cada parte del avatar, todas de la misma grilla de cubitos."""
    whole = avatar.build_avatar()
    grid = voxels.voxelize(whole.distance, whole.bounds, whole.voxel_size)
    return [
        gltf.SceneNode(
            limb.name, _build_limb_mesh(limb, whole, grid), translation=limb.joint
        )
        for limb in avatar.build_limbs()
    ]


def build_avatar(path: Path) -> None:
    """Escribe en path el avatar en cubitos."""
    gltf.write_scene_glb(path, build_avatar_nodes())


def build_stella_nodes() -> list[gltf.SceneNode]:
    """Arma un nodo por cada pieza de Stella, ya con su tamaño en el cuarto.

    Las piezas van en línea, no de pie: quien las pone en su sitio es la página.
    """
    scale = stella_parts.ROOM_SCALE
    return [
        gltf.SceneNode(
            part.name,
            part.mesh,
            translation=(
                part.joint[0] * scale,
                part.joint[1] * scale,
                part.joint[2] * scale,
            ),
            scale=scale,
        )
        for part in stella_parts.build_parts(make_voxel_stella(), VOXEL_SIZE_CM)
    ]


def build_stella(path: Path) -> None:
    """Escribe en path a Stella en cubitos, partida en las piezas que se mueven."""
    gltf.write_scene_glb(path, build_stella_nodes())


def count_triangles(path: Path) -> int:
    """Cuenta los triángulos de un .glb, sumando los de todas sus piezas."""
    model = pygltflib.GLTF2().load(str(path))
    return sum(
        model.accessors[primitive.indices].count // 3
        for mesh in model.meshes
        for primitive in mesh.primitives
    )


def describe(path: Path, seconds: float) -> str:
    """Resume un modelo: triángulos, peso, peso con gzip y lo que tardó en armarse."""
    data = path.read_bytes()
    compressed = gzip.compress(data, compresslevel=6)
    triangles = f"{count_triangles(path):,}".replace(",", " ")
    return (
        f"{path.name}: {triangles} triángulos · {len(data) / 1024:.0f} KB · "
        f"{len(compressed) / 1024:.0f} KB con gzip · {seconds:.1f} s"
    )


def main(argv: list[str] | None = None) -> int:
    """Arma a Stella, el cuarto y el avatar en cubitos y resume cada archivo."""
    parser = argparse.ArgumentParser(
        description="Arma a Stella, el cuarto y el avatar en cubitos."
    )
    parser.add_argument(
        "--out",
        type=Path,
        required=True,
        help="carpeta donde se escriben los archivos .glb",
    )
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    for file_name, builder in (
        (VOXEL_FILE_NAME, build_voxel_stella),
        (ROOM_FILE_NAME, build_room),
        (AVATAR_FILE_NAME, build_avatar),
        (STELLA_FILE_NAME, build_stella),
    ):
        path = args.out / file_name
        started = time.perf_counter()
        builder(path)
        print(describe(path, time.perf_counter() - started))
    return 0


if __name__ == "__main__":
    sys.exit(main())
