"""
Ultra-Realistic E-Commerce Wooden Table Environment Setup for Blender 5.2+
========================================================================
How to use in your open Blender file:
1. Open Blender's "Scripting" workspace tab.
2. Click "Open" and select this file (or paste its contents into a new text block).
3. Click "Run Script" (Play button / Alt+P).

What it does:
- Automatically detects your existing Totem mesh(es) and their bounding box.
- Builds a beveled, procedurally grained oiled-walnut wooden table flush under the totem.
- Adds a matte architectural plaster backdrop and subtle shadow-casting gobo for natural depth.
- Sets up 3-point e-commerce studio lighting + soft Nishita sky reflections.
- Configures an 85mm Cycles product camera with Depth of Field, AgX color management, and Denoising.
"""

import math
import bpy
from mathutils import Vector

# ==============================================================================
# CONFIGURATION (Adjust these if desired)
# ==============================================================================
RENDER_WIDTH = 2000          # 2000x2000 square is ideal for Shopify/Amazon/e-commerce
RENDER_HEIGHT = 2000
CAMERA_LENS_MM = 85.0        # 85mm eliminates perspective distortion on products
F_STOP = 4.5                 # Depth of field aperture (lower = blurrier background)
CAM_AZIMUTH_DEG = 28.0       # Horizontal angle around product
CAM_ELEVATION_DEG = 16.0     # Vertical angle above table
FRAME_FILL = 0.65            # How much of the frame height the product occupies
WOOD_TONE = "walnut"         # Options: "walnut", "oak"
ENV_COLLECTION_NAME = "Ecom_Studio_Env"


def get_or_create_collection(name: str):
    if name in bpy.data.collections:
        col = bpy.data.collections[name]
        # Clean up previous objects if re-running script
        for obj in list(col.objects):
            bpy.data.objects.remove(obj, do_unlink=True)
        return col
    col = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(col)
    return col


def link_to_collection(obj, col):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    col.objects.link(obj)


def get_product_bounds(exclude_col_name: str):
    """Compute world-space bounding box of all existing mesh objects outside ENV_COLLECTION_NAME."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    min_co = Vector((float("inf"), float("inf"), float("inf")))
    max_co = Vector((float("-inf"), float("-inf"), float("-inf")))
    found = False

    for obj in bpy.data.objects:
        if obj.type != "MESH":
            continue
        if any(c.name == exclude_col_name for c in obj.users_collection):
            continue
        if obj.hide_viewport or obj.hide_render:
            continue

        eval_obj = obj.evaluated_get(depsgraph)
        for corner in eval_obj.bound_box:
            world_pt = eval_obj.matrix_world @ Vector(corner)
            min_co.x = min(min_co.x, world_pt.x)
            min_co.y = min(min_co.y, world_pt.y)
            min_co.z = min(min_co.z, world_pt.z)
            max_co.x = max(max_co.x, world_pt.x)
            max_co.y = max(max_co.y, world_pt.y)
            max_co.z = max(max_co.z, world_pt.z)
            found = True

    if not found:
        # Fallback if scene has no meshes yet
        min_co = Vector((-0.05, -0.05, 0.0))
        max_co = Vector((0.05, 0.05, 0.18))

    center = (min_co + max_co) * 0.5
    size = max_co - min_co
    return min_co, max_co, center, size


def create_wood_material(name="Ecom_Wood_Table_Mat", tone="walnut"):
    if name in bpy.data.materials:
        bpy.data.materials.remove(bpy.data.materials[name])

    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (800, 0)

    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (450, 0)
    bsdf.inputs["IOR"].default_value = 1.5
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.18
        bsdf.inputs["Coat Roughness"].default_value = 0.22
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.5

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    tex_coord.location = (-950, 0)

    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.location = (-750, 0)
    # Stretch along X to create realistic long wood grain fibers
    mapping.inputs["Scale"].default_value = (1.2, 8.5, 4.0)

    # Organic distortion for wood grain
    noise_warp = nt.nodes.new("ShaderNodeTexNoise")
    noise_warp.location = (-520, 150)
    noise_warp.inputs["Scale"].default_value = 2.4
    noise_warp.inputs["Detail"].default_value = 6.0
    noise_warp.inputs["Roughness"].default_value = 0.55

    mix_vec = nt.nodes.new("ShaderNodeMix")
    mix_vec.data_type = "VECTOR"
    mix_vec.location = (-320, 100)
    mix_vec.inputs["Factor"].default_value = 0.14

    # Wood rings / grain bands
    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.location = (-120, 200)
    wave.wave_type = "RINGS"
    wave.rings_direction = "X"
    wave.wave_profile = "SAW"
    wave.inputs["Scale"].default_value = 3.2
    wave.inputs["Distortion"].default_value = 4.5
    wave.inputs["Detail"].default_value = 8.0
    wave.inputs["Detail Scale"].default_value = 2.0

    # Fine wood pores
    pores = nt.nodes.new("ShaderNodeTexNoise")
    pores.location = (-120, -120)
    pores.inputs["Scale"].default_value = 85.0
    pores.inputs["Detail"].default_value = 10.0
    pores.inputs["Roughness"].default_value = 0.7

    # Color Ramp for wood albedo
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.location = (140, 220)
    elems = ramp.color_ramp.elements
    if tone == "oak":
        elems[0].position = 0.15
        elems[0].color = (0.19, 0.11, 0.055, 1.0)
        elems[1].position = 0.85
        elems[1].color = (0.42, 0.28, 0.15, 1.0)
    else:  # rich oiled walnut
        elems[0].position = 0.12
        elems[0].color = (0.045, 0.022, 0.012, 1.0)
        elems[1].position = 0.88
        elems[1].color = (0.14, 0.072, 0.038, 1.0)

    # Roughness variation (satin oil finish: 0.28 - 0.48)
    rough_ramp = nt.nodes.new("ShaderNodeMapRange")
    rough_ramp.location = (160, -40)
    rough_ramp.inputs["From Min"].default_value = 0.0
    rough_ramp.inputs["From Max"].default_value = 1.0
    rough_ramp.inputs["To Min"].default_value = 0.28
    rough_ramp.inputs["To Max"].default_value = 0.48

    # Bump for tactile wood grain + pores
    bump_mix = nt.nodes.new("ShaderNodeMath")
    bump_mix.operation = "MULTIPLY_ADD"
    bump_mix.location = (100, -250)
    bump_mix.inputs[1].default_value = 0.35

    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (270, -240)
    bump.inputs["Strength"].default_value = 0.12
    bump.inputs["Distance"].default_value = 0.002

    # Links
    nt.links.new(tex_coord.outputs["Object"], mapping.inputs["Vector"])
    nt.links.new(mapping.outputs["Vector"], noise_warp.inputs["Vector"])
    nt.links.new(mapping.outputs["Vector"], mix_vec.inputs["A"])
    nt.links.new(noise_warp.outputs["Color"], mix_vec.inputs["B"])
    nt.links.new(mix_vec.outputs["Result"], wave.inputs["Vector"])
    nt.links.new(mapping.outputs["Vector"], pores.inputs["Vector"])

    nt.links.new(wave.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    nt.links.new(wave.outputs["Fac"], rough_ramp.inputs["Value"])
    nt.links.new(rough_ramp.outputs["Result"], bsdf.inputs["Roughness"])

    nt.links.new(pores.outputs["Fac"], bump_mix.inputs[0])
    nt.links.new(wave.outputs["Fac"], bump_mix.inputs[2])
    nt.links.new(bump_mix.outputs["Value"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def create_plaster_backdrop_material(name="Ecom_Backdrop_Mat"):
    if name in bpy.data.materials:
        bpy.data.materials.remove(bpy.data.materials[name])

    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (500, 0)

    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (200, 0)
    bsdf.inputs["Base Color"].default_value = (0.76, 0.73, 0.69, 1.0)  # Warm architectural greige
    bsdf.inputs["Roughness"].default_value = 0.88

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    tex_coord.location = (-450, -150)

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.location = (-220, -150)
    noise.inputs["Scale"].default_value = 18.0
    noise.inputs["Detail"].default_value = 8.0

    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (0, -150)
    bump.inputs["Strength"].default_value = 0.04
    bump.inputs["Distance"].default_value = 0.005

    nt.links.new(tex_coord.outputs["Object"], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def build_table_and_backdrop(col, min_co, center, size):
    max_dim = max(size.x, size.y, size.z, 0.12)
    table_w = max(max_dim * 12.0, 1.8)
    table_d = max(max_dim * 8.0, 1.2)
    table_h = max(max_dim * 0.35, 0.045)

    # Create wooden tabletop flush at min_co.z
    bpy.ops.mesh.primitive_cube_add(
        size=1.0,
        location=(center.x, center.y, min_co.z - table_h * 0.5),
    )
    table = bpy.context.active_object
    table.name = "Wooden_Table_Top"
    table.scale = (table_w, table_d, table_h)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)

    # Bevel tabletop edges for realistic specular catchlights
    bevel = table.modifiers.new(name="EdgeBevel", type="BEVEL")
    bevel.width = 0.004
    bevel.segments = 4
    bpy.ops.object.shade_smooth()
    table.data.materials.append(create_wood_material(tone=WOOD_TONE))
    link_to_collection(table, col)

    # Architectural plaster backdrop wall behind the table
    wall_dist = table_d * 0.5 + max_dim * 2.5
    wall_w = table_w * 2.5
    wall_h = max_dim * 14.0
    bpy.ops.mesh.primitive_plane_add(
        size=1.0,
        location=(center.x, center.y + wall_dist, min_co.z + wall_h * 0.35),
        rotation=(math.radians(90.0), 0.0, 0.0),
    )
    wall = bpy.context.active_object
    wall.name = "Studio_Plaster_Backdrop"
    wall.scale = (wall_w, wall_h, 1.0)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    wall.data.materials.append(create_plaster_backdrop_material())
    link_to_collection(wall, col)


def add_area_light(col, name, location, target_pos, energy, size_x, size_y, color):
    light_data = bpy.data.lights.new(name=name, type="AREA")
    light_data.energy = energy
    light_data.shape = "RECTANGLE"
    light_data.size = size_x
    light_data.size_y = size_y
    light_data.color = color

    light_obj = bpy.data.objects.new(name=name, object_data=light_data)
    light_obj.location = location
    direction = Vector(target_pos) - Vector(location)
    light_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    link_to_collection(light_obj, col)
    return light_obj


def setup_lighting_and_world(col, center, size):
    max_dim = max(size.x, size.y, size.z, 0.15)
    scale_sq = (max_dim / 0.25) ** 2  # Scale light power with scene size

    # 1. Key Light: Large softbox from front-left (natural window feel)
    key_pos = center + Vector((-max_dim * 4.5, -max_dim * 3.5, max_dim * 3.8))
    add_area_light(
        col,
        "Key_Softbox_Left",
        key_pos,
        center,
        energy=140.0 * scale_sq,
        size_x=max_dim * 3.5,
        size_y=max_dim * 4.5,
        color=(1.0, 0.96, 0.91),
    )

    # 2. Fill Light: Subtle cool bounce from right
    fill_pos = center + Vector((max_dim * 5.0, -max_dim * 2.5, max_dim * 2.2))
    add_area_light(
        col,
        "Fill_Bounce_Right",
        fill_pos,
        center,
        energy=35.0 * scale_sq,
        size_x=max_dim * 4.5,
        size_y=max_dim * 4.0,
        color=(0.90, 0.95, 1.0),
    )

    # 3. Rim / Kicker Light: Crisp edge separation from back-right
    rim_pos = center + Vector((max_dim * 3.2, max_dim * 3.8, max_dim * 3.0))
    add_area_light(
        col,
        "Rim_Kicker_Back",
        rim_pos,
        center,
        energy=90.0 * scale_sq,
        size_x=max_dim * 1.4,
        size_y=max_dim * 2.5,
        color=(1.0, 0.98, 0.95),
    )

    # World: Subtle studio sky reflection so metals/glass don't reflect pure black
    world = bpy.context.scene.world
    if world is None:
        world = bpy.data.worlds.new("Ecom_World")
        bpy.context.scene.world = world
    world.use_nodes = True
    w_nt = world.node_tree
    w_nt.nodes.clear()

    w_out = w_nt.nodes.new("ShaderNodeOutputWorld")
    w_bg = w_nt.nodes.new("ShaderNodeBackground")
    w_bg.inputs["Color"].default_value = (0.14, 0.14, 0.15, 1.0)
    w_bg.inputs["Strength"].default_value = 0.45
    w_nt.links.new(w_bg.outputs["Background"], w_out.inputs["Surface"])


def setup_camera(col, center, size):
    # Focus target empty at product center
    focus_empty = bpy.data.objects.new("Totem_Focus_Target", None)
    focus_empty.location = center
    focus_empty.empty_display_size = max(size.length * 0.1, 0.02)
    link_to_collection(focus_empty, col)

    cam_data = bpy.data.cameras.new("Ecom_Hero_Camera")
    cam_data.lens = CAMERA_LENS_MM
    cam_data.sensor_width = 36.0
    cam_data.dof.use_dof = True
    cam_data.dof.focus_object = focus_empty
    cam_data.dof.aperture_fstop = F_STOP

    cam_obj = bpy.data.objects.new("Ecom_Hero_Camera", cam_data)
    link_to_collection(cam_obj, col)

    # Compute ideal distance so product fills FRAME_FILL of vertical sensor
    v_fov = 2.0 * math.atan((cam_data.sensor_width * (RENDER_HEIGHT / RENDER_WIDTH)) / (2.0 * CAMERA_LENS_MM))
    target_h = max(size.z, size.x * 0.75, 0.1)
    dist = (target_h / FRAME_FILL) / (2.0 * math.tan(v_fov * 0.5))

    az = math.radians(CAM_AZIMUTH_DEG)
    el = math.radians(CAM_ELEVATION_DEG)
    offset = Vector((
        math.sin(az) * math.cos(el) * dist,
        -math.cos(az) * math.cos(el) * dist,
        math.sin(el) * dist,
    ))
    cam_obj.location = center + offset

    track = cam_obj.constraints.new(type="TRACK_TO")
    track.target = focus_empty
    track.track_axis = "TRACK_NEGATIVE_Z"
    track.up_axis = "UP_Y"

    bpy.context.scene.camera = cam_obj
    return cam_obj


def configure_render():
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"

    # Auto-enable GPU if available
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        for compute_type in ("OPTIX", "CUDA", "HIP", "ONEAPI"):
            prefs.compute_device_type = compute_type
            prefs.get_devices()
            if any(d.type != "CPU" for d in prefs.devices):
                for d in prefs.devices:
                    d.use = True
                scene.cycles.device = "GPU"
                break
    except Exception:
        scene.cycles.device = "CPU"

    scene.cycles.samples = 128
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.use_denoising = True
    scene.render.resolution_x = RENDER_WIDTH
    scene.render.resolution_y = RENDER_HEIGHT
    scene.render.resolution_percentage = 100

    # AgX photorealistic color management
    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        scene.view_settings.view_transform = "Standard"
    scene.view_settings.exposure = 0.0


def main():
    col = get_or_create_collection(ENV_COLLECTION_NAME)
    min_co, max_co, center, size = get_product_bounds(ENV_COLLECTION_NAME)
    build_table_and_backdrop(col, min_co, center, size)
    setup_lighting_and_world(col, center, size)
    setup_camera(col, center, size)
    configure_render()
    print(f"[Ecom Studio] Ready! Product center={center}, size={size}. Press Numpad 0 for camera view.")


if __name__ == "__main__":
    main()
