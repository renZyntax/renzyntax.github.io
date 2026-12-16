"""Escribe una malla como modelo 3D en formato .glb (glTF binario), con pygltflib.

El archivo lleva solo posiciones, colores y triángulos: sin normales, porque Three.js
las calcula planas cuando faltan, que es justo lo que piden los cubitos. Los colores van
en luz lineal y con 16 bits por canal: con 8 bits, los tonos oscuros de Stella (el
antifaz, la nariz) saldrían en escalones.
"""

import numpy as np
import pygltflib

# glTF mide en metros; las figuras de scene/ están en centímetros.
METERS_PER_CM = 0.01


def write_glb(path, mesh, *, roughness=0.85, name="stella"):
    """Escribe la malla en path y devuelve cuántos bytes ocupa el archivo."""
    positions = (mesh.positions * METERS_PER_CM).astype(np.float32)
    vertex_count = len(positions)
    channels = np.clip(np.round(mesh.colors * 65535), 0, 65535).astype(np.uint16)
    # Cuatro canales (con alfa) y no tres: cada color debe empezar en un múltiplo de
    # 4 bytes, y tres canales de 2 bytes ocupan 6.
    opaque = np.full((vertex_count, 1), 65535, dtype=np.uint16)
    colors = np.hstack([channels, opaque])
    if vertex_count <= 65535:
        index_type, index_component = np.uint16, pygltflib.UNSIGNED_SHORT
    else:
        index_type, index_component = np.uint32, pygltflib.UNSIGNED_INT
    indices = mesh.triangles.astype(index_type).reshape(-1)

    parts = [indices.tobytes(), positions.tobytes(), colors.tobytes()]
    offsets, blob = [], b""
    for part in parts:
        offsets.append(len(blob))
        blob += part + b"\x00" * (-len(part) % 4)

    gltf = pygltflib.GLTF2(
        asset=pygltflib.Asset(generator="diorama/scene/gltf.py"),
        scene=0,
        scenes=[pygltflib.Scene(nodes=[0])],
        nodes=[pygltflib.Node(mesh=0, name=name)],
        meshes=[
            pygltflib.Mesh(
                name=name,
                primitives=[
                    pygltflib.Primitive(
                        attributes=pygltflib.Attributes(POSITION=1, COLOR_0=2),
                        indices=0,
                        material=0,
                    )
                ],
            )
        ],
        materials=[
            pygltflib.Material(
                name="piel",
                pbrMetallicRoughness=pygltflib.PbrMetallicRoughness(
                    baseColorFactor=[1.0, 1.0, 1.0, 1.0],
                    metallicFactor=0.0,
                    roughnessFactor=roughness,
                ),
            )
        ],
        accessors=[
            pygltflib.Accessor(
                bufferView=0,
                componentType=index_component,
                count=len(indices),
                type=pygltflib.SCALAR,
            ),
            pygltflib.Accessor(
                bufferView=1,
                componentType=pygltflib.FLOAT,
                count=vertex_count,
                type=pygltflib.VEC3,
                min=positions.min(axis=0).tolist(),
                max=positions.max(axis=0).tolist(),
            ),
            pygltflib.Accessor(
                bufferView=2,
                componentType=pygltflib.UNSIGNED_SHORT,
                normalized=True,
                count=vertex_count,
                type=pygltflib.VEC4,
            ),
        ],
        bufferViews=[
            pygltflib.BufferView(
                buffer=0,
                byteOffset=offsets[0],
                byteLength=len(parts[0]),
                target=pygltflib.ELEMENT_ARRAY_BUFFER,
            ),
            pygltflib.BufferView(
                buffer=0,
                byteOffset=offsets[1],
                byteLength=len(parts[1]),
                target=pygltflib.ARRAY_BUFFER,
            ),
            pygltflib.BufferView(
                buffer=0,
                byteOffset=offsets[2],
                byteLength=len(parts[2]),
                target=pygltflib.ARRAY_BUFFER,
            ),
        ],
        buffers=[pygltflib.Buffer(byteLength=len(blob))],
    )
    gltf.set_binary_blob(blob)
    gltf.save_binary(str(path))
    return path.stat().st_size
