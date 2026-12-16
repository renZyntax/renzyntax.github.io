"""Arma en Blender la muestra lisa de Stella y la escribe como .glb.

Corre dentro de Blender, que trae su propio Python con numpy. build_scene.py lo llama
así:

    Blender --background --factory-startup --python-exit-code 1 \\
        --python scene/blender_smooth.py -- SALIDA.glb

La malla sale de scene/surface.py, con la función de stella.py, y Blender la simplifica
a unos 16 000 triángulos. Después la abre en islas sobre una textura, que
scene/texture.py pinta con el color y la sombra de cada punto de la piel; la normal de
cada vértice también sale de la función. Los ojos van aparte y brillan, con la pupila
como otra pieza encima.
"""

import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scene import sdf, stella, surface, texture  # noqa: E402

# Lado de la rejilla, en cm: con 0.15 cm el párpado y la nariz conservan su forma
# antes de simplificar.
CELL_SIZE_CM = 0.15
TARGET_TRIANGLES = 16_000
# glTF mide en metros; las figuras de scene/ están en centímetros.
METERS_PER_CM = 0.01
# La textura del cuerpo. Sus islas se cortan donde la malla dobla más de 66° y se
# separan un 0.5 % del ancho, unos 5 píxeles.
TEXTURE_SIZE = 1024
JPEG_QUALITY = 85
UV_ANGLE_LIMIT_DEGREES = 66.0
UV_MARGIN = 0.005
# Hasta dónde llega el casquete del ojo, en grados desde su frente: tapa toda la
# abertura. Y cuántos anillos y segmentos lleva.
EYE_CAP_DEGREES = 80.0
EYE_RINGS = 10
EYE_SEGMENTS = 36
# La pupila va apenas por fuera del ojo, para que no se mezclen, y sigue un poco bajo
# el párpado, para que no quede un hueco en su borde.
PUPIL_LIFT_CM = 0.02
PUPIL_UNDER_LID_CM = 0.15
PUPIL_ROWS = 12
# La sombra del ojo solo mira cerca: lo que lo tapa es el párpado.
EYE_SHADOW_REACH_CM = 0.8
# Brillo: la piel es mate; el ojo y la pupila llevan una capa lisa encima, como la
# córnea.
SKIN_ROUGHNESS = 0.85
EYE_ROUGHNESS = 0.4
COAT_ROUGHNESS = 0.04


def main():
    """Arma la muestra y la escribe en la ruta que viene después de `--`."""
    output = Path(sys.argv[sys.argv.index("--") + 1])
    model = stella.Stella(has_eyeballs=False)
    clear_scene()

    positions, triangles = surface.surface_nets(
        model.distance, stella.BOUNDS, CELL_SIZE_CM
    )
    print(f"Malla lisa: {len(triangles)} triángulos")
    body = add_object("stella", positions, triangles)
    simplify(body, TARGET_TRIANGLES)
    unwrap(body)
    positions, triangles, uvs = read_geometry(body.data)
    print(f"Simplificada: {len(triangles)} triángulos")
    normals = surface.normals(model.distance, positions)
    pixels = texture.paint(model, positions, normals, triangles, uvs, TEXTURE_SIZE)
    skin = make_material("piel", image=make_image("piel", pixels))
    body.data.materials.append(skin)
    paint(body.data, normals)

    add_eyes(model)
    export(output)


def clear_scene():
    """Quita lo que trae la escena de inicio de Blender: el cubo, la luz y la cámara."""
    for collection in (
        bpy.data.objects,
        bpy.data.meshes,
        bpy.data.materials,
        bpy.data.lights,
        bpy.data.cameras,
    ):
        for item in list(collection):
            collection.remove(item)


def add_object(name, positions, triangles, material=None):
    """Crea un objeto con esa malla (posiciones en cm) y lo pone en la escena."""
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata((positions * METERS_PER_CM).tolist(), [], triangles.tolist())
    if material is not None:
        mesh.materials.append(material)
    mesh.update()
    item = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(item)
    return item


def simplify(item, target_triangles):
    """Deja la malla en unos target_triangles triángulos, igual a los dos lados."""
    modifier = item.modifiers.new("simplificar", "DECIMATE")
    modifier.decimate_type = "COLLAPSE"
    modifier.ratio = target_triangles / len(item.data.polygons)
    modifier.use_collapse_triangulate = True
    modifier.use_symmetry = True
    modifier.symmetry_axis = "X"
    evaluated = item.evaluated_get(bpy.context.evaluated_depsgraph_get())
    simplified = bpy.data.meshes.new_from_object(evaluated)
    item.modifiers.remove(modifier)
    dense = item.data
    item.data = simplified
    bpy.data.meshes.remove(dense)
    simplified.name = item.name


def unwrap(item):
    """Abre la malla en islas sobre el plano de la textura (Smart UV Project)."""
    bpy.context.view_layer.objects.active = item
    item.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(
        angle_limit=float(np.radians(UV_ANGLE_LIMIT_DEGREES)),
        margin_method="FRACTION",
        island_margin=UV_MARGIN,
    )
    bpy.ops.object.mode_set(mode="OBJECT")


def read_geometry(mesh):
    """Posiciones (cm), triángulos y coordenadas de textura de sus tres esquinas."""
    flat = np.empty(len(mesh.vertices) * 3, dtype=np.float32)
    mesh.vertices.foreach_get("co", flat)
    positions = flat.reshape(-1, 3).astype(np.float64) / METERS_PER_CM
    mesh.calc_loop_triangles()
    count = len(mesh.loop_triangles)
    triangles = np.empty(count * 3, dtype=np.int32)
    mesh.loop_triangles.foreach_get("vertices", triangles)
    loops = np.empty(count * 3, dtype=np.int32)
    mesh.loop_triangles.foreach_get("loops", loops)
    loop_uvs = np.empty(len(mesh.loops) * 2, dtype=np.float32)
    mesh.uv_layers.active.data.foreach_get("uv", loop_uvs)
    uvs = loop_uvs.reshape(-1, 2)[loops].reshape(count, 3, 2).astype(np.float64)
    return positions, triangles.reshape(-1, 3), uvs


def paint(mesh, normals, colors=None):
    """Le pone a cada vértice su normal y, si se dan, su color en luz lineal."""
    mesh.shade_smooth()
    if colors is not None:
        attribute = mesh.color_attributes.new("Color", "FLOAT_COLOR", "POINT")
        opaque = np.ones((len(colors), 1))
        rgba = np.hstack([colors, opaque]).astype(np.float32)
        attribute.data.foreach_set("color", rgba.ravel())
    mesh.normals_split_custom_set_from_vertices(normals.tolist())


def make_image(name, pixels):
    """Imagen de Blender con esos píxeles sRGB, de 0 a 1 (la fila 0 es la de abajo)."""
    height, width, _ = pixels.shape
    image = bpy.data.images.new(name, width, height, alpha=False)
    rgba = np.concatenate([pixels, np.ones((height, width, 1))], axis=-1)
    image.pixels.foreach_set(rgba.astype(np.float32).ravel())
    return image


def make_material(
    name, *, roughness=SKIN_ROUGHNESS, coat=False, image=None, color=None
):
    """Material de Blender que el exportador pasa a glTF.

    El color sale de image, de color (lineal) o, si no hay ninguno, de cada vértice.
    coat agrega la capa lisa que hace brillar.
    """
    material = bpy.data.materials.new(name)
    nodes = material.node_tree.nodes
    links = material.node_tree.links
    shader = nodes["Principled BSDF"]
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Metallic"].default_value = 0.0
    if coat:
        shader.inputs["Coat Weight"].default_value = 1.0
        shader.inputs["Coat Roughness"].default_value = COAT_ROUGHNESS
    if image is not None:
        image_node = nodes.new("ShaderNodeTexImage")
        image_node.image = image
        links.new(image_node.outputs["Color"], shader.inputs["Base Color"])
    elif color is not None:
        shader.inputs["Base Color"].default_value = (*color, 1.0)
    else:
        vertex_color = nodes.new("ShaderNodeVertexColor")
        vertex_color.layer_name = "Color"
        links.new(vertex_color.outputs["Color"], shader.inputs["Base Color"])
    return material


def add_eyes(model):
    """Agrega los dos ojos, pintados con el iris, y sus pupilas encima."""
    eyes = model.eyes()
    eye_parts = [
        surface.sphere_cap(
            eye.center, eye.turn, eye.radius, EYE_CAP_DEGREES, EYE_RINGS, EYE_SEGMENTS
        )
        for eye in eyes
    ]
    pupil_parts = [
        surface.slit_on_sphere(
            eye.center,
            eye.turn,
            eye.radius + PUPIL_LIFT_CM,
            model.pupil_width / 2,
            stella.PUPIL_HALF_HEIGHT,
            stella.LID_EDGE + PUPIL_UNDER_LID_CM,
            PUPIL_ROWS,
        )
        for eye in eyes
    ]
    centers = [eye.center for eye in eyes]

    positions, triangles, normals = _join(eye_parts, centers)
    colors = surface.shade(
        model.distance,
        positions,
        normals,
        model.iris_color(positions),
        reach=EYE_SHADOW_REACH_CM,
    )
    eye_material = make_material("ojo", roughness=EYE_ROUGHNESS, coat=True)
    paint(add_object("ojos", positions, triangles, eye_material).data, normals, colors)

    positions, triangles, normals = _join(pupil_parts, centers)
    pupil_material = make_material(
        "pupila",
        roughness=EYE_ROUGHNESS,
        coat=True,
        color=tuple(sdf.srgb_to_linear(stella.PUPIL_COLOR)),
    )
    paint(add_object("pupilas", positions, triangles, pupil_material).data, normals)


def _join(parts, centers):
    """Une piezas en una sola malla, con la normal de su esfera en cada vértice."""
    positions, triangles, normals = [], [], []
    offset = 0
    for (part_positions, part_triangles), center in zip(parts, centers, strict=True):
        positions.append(part_positions)
        triangles.append(part_triangles + offset)
        normals.append(sdf.normalize(part_positions - center))
        offset += len(part_positions)
    return np.concatenate(positions), np.concatenate(triangles), np.concatenate(normals)


def export(output):
    """Escribe la escena como .glb, sin cambiar los ejes: ya va con Y hacia arriba."""
    output.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=str(output),
        export_format="GLB",
        export_yup=False,
        export_normals=True,
        export_texcoords=True,
        export_tangents=False,
        export_materials="EXPORT",
        export_vertex_color="MATERIAL",
        export_image_format="JPEG",
        export_jpeg_quality=JPEG_QUALITY,
        export_cameras=False,
        export_lights=False,
        export_animations=False,
        export_extras=False,
    )


if __name__ == "__main__":
    main()
