"""Escribe una malla como modelo 3D en formato .glb (glTF binario), con pygltflib.

El archivo lleva solo posiciones, colores y triángulos: sin normales, porque Three.js
las calcula planas cuando faltan, que es justo lo que piden los cubitos. Los colores van
en luz lineal y con 16 bits por canal: con 8 bits, los tonos oscuros de Stella (el
antifaz, la nariz) saldrían en escalones.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pygltflib

from scene import voxels

# glTF mide en metros; las figuras de scene/ están en centímetros.
METERS_PER_CM = 0.01


@dataclass(frozen=True)
class Decal:
    """Una imagen PNG pegada sobre un nodo: una malla plana con su textura."""

    name: str  # nombre del material, la imagen y la textura
    positions: np.ndarray  # (n, 3) en cm, en coordenadas del nodo
    uvs: np.ndarray  # (n, 2); (0, 0) es la esquina de arriba a la izquierda del PNG
    light: np.ndarray  # (n,) de 0 a 1: multiplica a la textura en cada vértice
    triangles: np.ndarray  # (m, 3) índices de positions
    png: bytes  # el archivo PNG tal cual


@dataclass(frozen=True)
class SceneNode:
    """Un nodo de la escena: su malla en cm y dónde va colocada."""

    name: str
    mesh: voxels.Mesh
    translation: tuple[float, float, float] = (0.0, 0.0, 0.0)
    turn_y_degrees: float = 0.0
    scale: float = 1.0
    decals: tuple[Decal, ...] = ()


def write_glb(
    path: Path,
    mesh: voxels.Mesh,
    *,
    roughness: float = 0.85,
    name: str = "stella",
) -> int:
    """Escribe la malla en path y devuelve cuántos bytes ocupa el archivo."""
    positions = (mesh.positions * METERS_PER_CM).astype(np.float32)
    vertex_count = len(positions)
    channels = np.clip(np.round(mesh.colors * 65535), 0, 65535).astype(np.uint16)
    # Cuatro canales (con alfa) y no tres: cada color debe empezar en un múltiplo de
    # 4 bytes, y tres canales de 2 bytes ocupan 6.
    opaque = np.full((vertex_count, 1), 65535, dtype=np.uint16)
    colors = np.hstack([channels, opaque])
    index_type: type[np.uint16] | type[np.uint32]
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


def write_scene_glb(
    path: Path | str,
    nodes: Sequence[SceneNode],
    *,
    roughness: float = 0.85,
) -> int:
    """Escribe una escena con varios nodos en path y devuelve sus bytes."""
    gltf_nodes = []
    gltf_meshes = []
    materials = [
        pygltflib.Material(
            name="cubitos",
            pbrMetallicRoughness=pygltflib.PbrMetallicRoughness(
                baseColorFactor=[1.0, 1.0, 1.0, 1.0],
                metallicFactor=0.0,
                roughnessFactor=roughness,
            ),
        )
    ]
    textures: list[pygltflib.Texture] = []
    images: list[pygltflib.Image] = []
    accessors: list[pygltflib.Accessor] = []
    buffer_views: list[pygltflib.BufferView] = []
    chunks = []
    byte_offset = 0

    def add_view(raw: bytes, target: int | None) -> int:
        nonlocal byte_offset
        index = len(buffer_views)
        buffer_views.append(
            pygltflib.BufferView(
                buffer=0,
                byteOffset=byte_offset,
                byteLength=len(raw),
                target=target,
            )
        )
        padding = b"\x00" * (-len(raw) % 4)
        chunks.append(raw)
        if padding:
            chunks.append(padding)
        byte_offset += len(raw) + len(padding)
        return index

    for mesh_index, node in enumerate(nodes):
        positions, colors, triangles = _deduplicate_mesh(node.mesh)
        vertex_count = len(positions)
        index_type: type[np.uint16] | type[np.uint32]
        if vertex_count <= 65535:
            index_type, index_component = np.uint16, pygltflib.UNSIGNED_SHORT
        else:
            index_type, index_component = np.uint32, pygltflib.UNSIGNED_INT
        indices = triangles.astype(index_type).reshape(-1)

        parts = (
            (indices.tobytes(), pygltflib.ELEMENT_ARRAY_BUFFER),
            (positions.tobytes(), pygltflib.ARRAY_BUFFER),
            (colors.tobytes(), pygltflib.ARRAY_BUFFER),
        )
        view_indices = [add_view(raw, target) for raw, target in parts]

        first_accessor = len(accessors)
        accessors.extend(
            [
                pygltflib.Accessor(
                    bufferView=view_indices[0],
                    componentType=index_component,
                    count=len(indices),
                    type=pygltflib.SCALAR,
                ),
                pygltflib.Accessor(
                    bufferView=view_indices[1],
                    componentType=pygltflib.FLOAT,
                    count=vertex_count,
                    type=pygltflib.VEC3,
                    min=positions.min(axis=0).tolist(),
                    max=positions.max(axis=0).tolist(),
                ),
                pygltflib.Accessor(
                    bufferView=view_indices[2],
                    componentType=pygltflib.UNSIGNED_SHORT,
                    normalized=True,
                    count=vertex_count,
                    type=pygltflib.VEC4,
                ),
            ]
        )
        primitives = [
            pygltflib.Primitive(
                attributes=pygltflib.Attributes(
                    POSITION=first_accessor + 1,
                    COLOR_0=first_accessor + 2,
                ),
                indices=first_accessor,
                material=0,
            )
        ]

        for decal in node.decals:
            positions = np.ascontiguousarray(
                np.asarray(decal.positions) * METERS_PER_CM,
                dtype=np.float32,
            )
            uvs = np.ascontiguousarray(decal.uvs, dtype=np.float32)
            vertex_count = len(positions)
            light = np.asarray(decal.light)
            shade = np.clip(np.round(light * 65535), 0, 65535).astype(np.uint16)
            colors = np.empty((vertex_count, 4), dtype=np.uint16)
            colors[:, :3] = shade[:, None]
            colors[:, 3] = 65535
            if vertex_count <= 65535:
                index_type, index_component = np.uint16, pygltflib.UNSIGNED_SHORT
            else:
                index_type, index_component = np.uint32, pygltflib.UNSIGNED_INT
            indices = np.ascontiguousarray(decal.triangles, dtype=index_type)
            indices = indices.reshape(-1)

            decal_parts = (
                (indices.tobytes(), pygltflib.ELEMENT_ARRAY_BUFFER),
                (positions.tobytes(), pygltflib.ARRAY_BUFFER),
                (uvs.tobytes(), pygltflib.ARRAY_BUFFER),
                (colors.tobytes(), pygltflib.ARRAY_BUFFER),
                (decal.png, None),
            )
            view_indices = [add_view(raw, target) for raw, target in decal_parts]
            first_accessor = len(accessors)
            accessors.extend(
                [
                    pygltflib.Accessor(
                        bufferView=view_indices[0],
                        componentType=index_component,
                        count=len(indices),
                        type=pygltflib.SCALAR,
                    ),
                    pygltflib.Accessor(
                        bufferView=view_indices[1],
                        componentType=pygltflib.FLOAT,
                        count=vertex_count,
                        type=pygltflib.VEC3,
                        min=positions.min(axis=0).tolist(),
                        max=positions.max(axis=0).tolist(),
                    ),
                    pygltflib.Accessor(
                        bufferView=view_indices[2],
                        componentType=pygltflib.FLOAT,
                        count=vertex_count,
                        type=pygltflib.VEC2,
                    ),
                    pygltflib.Accessor(
                        bufferView=view_indices[3],
                        componentType=pygltflib.UNSIGNED_SHORT,
                        normalized=True,
                        count=vertex_count,
                        type=pygltflib.VEC4,
                    ),
                ]
            )
            image_index = len(images)
            images.append(
                pygltflib.Image(
                    name=decal.name,
                    mimeType="image/png",
                    bufferView=view_indices[4],
                )
            )
            texture_index = len(textures)
            textures.append(
                pygltflib.Texture(
                    name=decal.name,
                    sampler=0,
                    source=image_index,
                )
            )
            material_index = len(materials)
            materials.append(
                pygltflib.Material(
                    name=decal.name,
                    alphaMode=pygltflib.BLEND,
                    pbrMetallicRoughness=pygltflib.PbrMetallicRoughness(
                        baseColorFactor=[1.0, 1.0, 1.0, 1.0],
                        baseColorTexture=pygltflib.TextureInfo(index=texture_index),
                        metallicFactor=0.0,
                        roughnessFactor=roughness,
                    ),
                )
            )
            primitives.append(
                pygltflib.Primitive(
                    attributes=pygltflib.Attributes(
                        POSITION=first_accessor + 1,
                        TEXCOORD_0=first_accessor + 2,
                        COLOR_0=first_accessor + 3,
                    ),
                    indices=first_accessor,
                    material=material_index,
                )
            )

        gltf_meshes.append(pygltflib.Mesh(name=node.name, primitives=primitives))
        translation = [float(value * METERS_PER_CM) for value in node.translation]
        half_turn = math.radians(node.turn_y_degrees) / 2
        gltf_nodes.append(
            pygltflib.Node(
                mesh=mesh_index,
                name=node.name,
                translation=translation,
                rotation=[0.0, math.sin(half_turn), 0.0, math.cos(half_turn)],
                scale=[float(node.scale)] * 3,
            )
        )

    blob = b"".join(chunks)
    decal_fields = {}
    if images:
        decal_fields = {
            "samplers": [
                pygltflib.Sampler(
                    magFilter=pygltflib.LINEAR,
                    minFilter=pygltflib.LINEAR_MIPMAP_LINEAR,
                    wrapS=pygltflib.CLAMP_TO_EDGE,
                    wrapT=pygltflib.CLAMP_TO_EDGE,
                )
            ],
            "textures": textures,
            "images": images,
        }
    gltf = pygltflib.GLTF2(
        asset=pygltflib.Asset(generator="diorama/scene/gltf.py"),
        scene=0,
        scenes=[pygltflib.Scene(nodes=list(range(len(gltf_nodes))))],
        nodes=gltf_nodes,
        meshes=gltf_meshes,
        materials=materials,
        accessors=accessors,
        bufferViews=buffer_views,
        buffers=[pygltflib.Buffer(byteLength=len(blob))],
        **decal_fields,
    )
    gltf.set_binary_blob(blob)
    gltf.save_binary(str(path))
    return Path(path).stat().st_size


def _deduplicate_mesh(mesh: voxels.Mesh) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Junta vértices con igual posición (a 1e-4 cm) y mismo color en uint16."""
    channels = np.clip(np.round(mesh.colors * 65535), 0, 65535).astype(np.uint16)
    rounded = np.round(mesh.positions.astype(np.float64) * 1e4).astype(np.int64)
    keys = np.hstack([rounded, channels.astype(np.int64)])
    _, unique_indices, inverse = np.unique(
        keys, axis=0, return_index=True, return_inverse=True
    )
    inverse = inverse.reshape(-1)
    positions = (mesh.positions[unique_indices] * METERS_PER_CM).astype(np.float32)
    opaque = np.full((len(positions), 1), 65535, dtype=np.uint16)
    colors = np.hstack([channels[unique_indices], opaque])
    triangles = inverse[mesh.triangles]
    return positions, colors, triangles
