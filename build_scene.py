"""Arma los modelos 3D a partir de scene/ y los escribe como archivos .glb.

Por ahora arma las dos muestras de Stella de la Fase 4, para elegir el estilo:

- en cubitos, aquí mismo, con numpy y pygltflib;
- lisa, con scene/blender_smooth.py, que corre dentro de Blender.

Uso: .venv/bin/python build_scene.py --out CARPETA [--only voxels|smooth]
"""

import argparse
import gzip
import subprocess
import sys
import time
from pathlib import Path

import pygltflib

from scene import gltf, stella, voxels

ROOT_DIR = Path(__file__).resolve().parent
BLENDER_PATH = Path("/Applications/Blender.app/Contents/MacOS/Blender")
BLENDER_SCRIPT = ROOT_DIR / "scene" / "blender_smooth.py"

# Con cubitos de 0.8 cm las orejas pierden su curva; con 0.6 cm se nota.
VOXEL_SIZE_CM = 0.6
VOXEL_FILE_NAME = "stella-voxels.glb"
SMOOTH_FILE_NAME = "stella-smooth.glb"
STYLES = ("voxels", "smooth")
# Líneas de la salida de Blender que se muestran si algo falla.
BLENDER_LOG_LINES = 25


class BlenderError(Exception):
    """Blender no está instalado o no pudo armar la muestra lisa."""


def build_voxel_stella(path: Path) -> None:
    """Escribe en path la muestra en cubitos."""
    # La oreja, de dos cubitos de grosor para que la lámina curva no quede con huecos;
    # la pupila, una rendija de un cubito de ancho, y sin el ámbar, que pintaría el ojo
    # de amarillo.
    model = stella.Stella(
        ear_thickness=2 * VOXEL_SIZE_CM,
        pupil_width=VOXEL_SIZE_CM,
        pupil_height=stella.SLIT_HEIGHT,
        has_amber=False,
    )
    grid = voxels.voxelize(model.distance, stella.BOUNDS, VOXEL_SIZE_CM)
    gltf.write_glb(path, voxels.build_mesh(grid, model))


def build_smooth_stella(path: Path, blender: Path = BLENDER_PATH) -> None:
    """Escribe en path la muestra lisa: corre scene/blender_smooth.py en Blender."""
    if not blender.exists():
        raise BlenderError(
            f"No encontré Blender en {blender}. Instálalo con "
            "`brew install --cask blender` o arma solo los cubitos con --only voxels."
        )
    # Se borra el modelo anterior para no confundirlo con uno nuevo si Blender falla.
    path.unlink(missing_ok=True)
    command = [
        str(blender),
        "--background",
        "--factory-startup",
        # Sin esto, Blender termina bien aunque el script de Python falle.
        "--python-exit-code",
        "1",
        "--python",
        str(BLENDER_SCRIPT),
        "--",
        str(path),
    ]
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.returncode != 0 or not path.exists():
        log = (result.stdout + result.stderr).strip().splitlines()
        raise BlenderError(
            "Blender no pudo armar la muestra lisa. Lo último que dijo:\n"
            + "\n".join(log[-BLENDER_LOG_LINES:])
        )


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
    """Arma las muestras pedidas; devuelve 1 si la lisa no se pudo armar."""
    parser = argparse.ArgumentParser(description="Arma las muestras de Stella.")
    parser.add_argument(
        "--out", type=Path, required=True, help="carpeta donde se escriben los .glb"
    )
    parser.add_argument(
        "--only", choices=STYLES, help="arma solo una de las dos muestras"
    )
    args = parser.parse_args(argv)
    builders = {
        "voxels": (VOXEL_FILE_NAME, build_voxel_stella),
        "smooth": (SMOOTH_FILE_NAME, build_smooth_stella),
    }
    args.out.mkdir(parents=True, exist_ok=True)
    for style in [args.only] if args.only else STYLES:
        file_name, build = builders[style]
        path = args.out / file_name
        started = time.perf_counter()
        try:
            build(path)
        except BlenderError as error:
            print(error, file=sys.stderr)
            return 1
        print(describe(path, time.perf_counter() - started))
    return 0


if __name__ == "__main__":
    sys.exit(main())
