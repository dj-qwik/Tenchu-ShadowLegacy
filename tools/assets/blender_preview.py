# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Render a quick turnaround preview of a glTF/GLB in Blender (headless).

  blender -b --factory-startup -P tools/assets/blender_preview.py -- <in.glb> <out.png> [views] [action]

Imports the file, frames it, and renders `views` (default 4) side by side into one PNG (EEVEE,
sun + sky light): turntable angles, or, when `action` (name or index) is given, that animation
at evenly spaced frames from one camera. Prints a JSON line with object/vertex/triangle/
material/armature/action counts for automated checks.
"""
import json
import math
import sys

import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
src, out = argv[0], argv[1]
views = int(argv[2]) if len(argv) > 2 else 4
action = argv[3] if len(argv) > 3 else None

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src)
meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
deps = bpy.context.evaluated_depsgraph_get()
pts = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
centre, size = (lo + hi) / 2, max((hi - lo).length, 1e-3)
stats = {"objects": len(meshes),
         "vertices": sum(len(o.data.vertices) for o in meshes),
         "triangles": sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in meshes),
         "materials": len(bpy.data.materials), "armatures": sum(1 for o in bpy.context.scene.objects if o.type == "ARMATURE"),
         "actions": len(bpy.data.actions), "size_m": [round(v, 3) for v in (hi - lo)]}
print("PREVIEW_STATS " + json.dumps(stats))

scene = bpy.context.scene
scene.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in {e.identifier for e in
    bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items} else "BLENDER_EEVEE"
scene.render.resolution_x, scene.render.resolution_y = 400, 500
scene.render.film_transparent = False
scene.world = bpy.data.worlds.new("w") if not scene.world else scene.world
scene.world.use_nodes = True
scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.35, 0.37, 0.42, 1.0)
scene.world.node_tree.nodes["Background"].inputs[1].default_value = 1.2
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
sun.data.energy = 3.0
sun.rotation_euler = (math.radians(50), 0, math.radians(30))
scene.collection.objects.link(sun)
scene.view_settings.view_transform = "Standard"
cam_data = bpy.data.cameras.new("cam")
cam_data.lens = 50
cam = bpy.data.objects.new("cam", cam_data)
scene.collection.objects.link(cam)
scene.camera = cam
import tempfile, os
tiles = []
act, arm = None, next((o for o in scene.objects if o.type == "ARMATURE"), None)
if action is not None and arm is not None and bpy.data.actions:
    acts = list(bpy.data.actions)
    act = acts[int(action)] if action.isdigit() else next((x for x in acts if x.name.startswith(action)), acts[0])
    arm.animation_data_create()
    arm.animation_data.action = act
    if hasattr(arm.animation_data, "action_slot") and act.slots:
        arm.animation_data.action_slot = act.slots[0]
    f0, f1 = act.frame_range
    print("PREVIEW_ACTION " + json.dumps({"name": act.name, "frames": [f0, f1]}))
for k in range(views):
    a = 2 * math.pi * k / views
    if act is not None:
        a = math.radians(35)
        scene.frame_set(int(round(act.frame_range[0] + (act.frame_range[1] - act.frame_range[0]) * k / max(1, views - 1))))
    d = size * 1.6
    cam.location = centre + Vector((math.sin(a) * d, -math.cos(a) * d, size * 0.15))
    cam.rotation_euler = (centre - cam.location).to_track_quat("-Z", "Y").to_euler()
    f = os.path.join(tempfile.gettempdir(), f"sl_prev_{k}.png")
    scene.render.filepath = f
    bpy.ops.render.render(write_still=True)
    tiles.append(f)
imgs = [bpy.data.images.load(t) for t in tiles]
w, h = imgs[0].size
sheet = bpy.data.images.new("sheet", w * views, h)
px = [0.0] * (w * views * h * 4)
for k, im in enumerate(imgs):
    src_px = list(im.pixels)
    for y in range(h):
        row = src_px[y * w * 4:(y + 1) * w * 4]
        o = (y * w * views + k * w) * 4
        px[o:o + w * 4] = row
sheet.pixels = px
sheet.filepath_raw = out
sheet.file_format = "PNG"
sheet.save()
