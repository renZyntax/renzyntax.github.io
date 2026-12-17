"""Arma los modelos 3D a partir de scene/ y los escribe como archivos .glb.

Por ahora arma a Stella en cubitos, con numpy y pygltflib: el estilo que él eligió en
la Fase 4 (2026-12-16).

Uso: .venv/bin/python build_scene.py --out CARPETA
"""

import argparse
import gzip
import sys
import time
from pathlib import Path

import pygltflib

from scene import gltf, stella, voxels

# Con cubitos de 0.8 cm las orejas pierden su curva; con 0.6 cm se nota.
VOXEL_SIZE_CM = 0.6
VOXEL_FILE_NAME = "stella-voxels.glb"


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
    """Arma a Stella en cubitos y resume cómo salió."""
    parser = argparse.ArgumentParser(description="Arma a Stella en cubitos.")
    parser.add_argument(
        "--out", type=Path, required=True, help="carpeta donde se escribe el .glb"
    )
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / VOXEL_FILE_NAME
    started = time.perf_counter()
    build_voxel_stella(path)
    print(describe(path, time.perf_counter() - started))
    return 0


if __name__ == "__main__":
    sys.exit(main())
