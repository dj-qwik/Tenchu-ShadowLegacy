# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Procedural test character for the replacement pipeline (Blender, headless). Original geometry:
no game mesh or texture is used, only the joint positions of a rig (e.g. an extracted
character's armature), so the replacement path can be tested with an asset of our own.

  blender -b --factory-startup -P tools/assets/blender_mannequin.py -- <rig.glb> <out.glb> [skin bones]

skin bones: comma list coloured as skin (default part13,part14: Tenchu 1's hands; Tenchu 2's are
part05,part11). For every bone: a smooth capsule from its joint towards its child joint (or a short stub for
end bones), a sphere for the head (bone part02), coloured per body region, weighted 100% to the
bone. Exported as a skinned GLB (joints keep their part names).
"""
import json
import math
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

argv = sys.argv[sys.argv.index("--") + 1:]
src, out = argv[0], argv[1]
SKIN = tuple((argv[2] if len(argv) > 2 else "part13,part14").split(","))
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src)
for o in [o for o in bpy.context.scene.objects if o.type == "MESH"]:
    bpy.data.objects.remove(o)
for a in list(bpy.data.actions):
    bpy.data.actions.remove(a)
arm = next(o for o in bpy.context.scene.objects if o.type == "ARMATURE")

COLOURS = {"part00": (0.10, 0.11, 0.16), "part01": (0.12, 0.13, 0.20), "part02": (0.80, 0.66, 0.55)}


def colour(name):
    return COLOURS.get(name, (0.16, 0.17, 0.24) if name not in SKIN else (0.75, 0.62, 0.52))


def mat(name, rgb):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.8
    return m


bm = bmesh.new()
objs = []
for bone in arm.data.bones:
    head = arm.matrix_world @ bone.head_local
    kids = [c for c in bone.children]
    tail = (arm.matrix_world @ kids[0].head_local) if kids else head + (arm.matrix_world.to_3x3() @ (bone.tail_local - bone.head_local)).normalized() * 0.08
    length = max((tail - head).length, 0.04)
    radius = 0.13 if bone.name == "part02" else max(0.035, min(0.11, length * 0.28))
    me = bpy.data.meshes.new(f"m_{bone.name}")
    ob = bpy.data.objects.new(f"proc_{bone.name}", me)
    bpy.context.scene.collection.objects.link(ob)
    b2 = bmesh.new()
    if bone.name == "part02":
        bmesh.ops.create_uvsphere(b2, u_segments=24, v_segments=16, radius=radius)
        bmesh.ops.translate(b2, verts=b2.verts, vec=Vector((0, 0, radius * 0.9)))
        rot = Matrix.Identity(4)
    else:
        bmesh.ops.create_uvsphere(b2, u_segments=16, v_segments=12, radius=radius)
        for v in b2.verts:                      # stretch the sphere into a capsule along +Z
            v.co.z = v.co.z * 0.5 + (length / 2 if v.co.z > 0 else -length / 2) * 0.9 + length / 2
        d = (tail - head).normalized()
        rot = d.to_track_quat("Z", "Y").to_matrix().to_4x4()
    b2.to_mesh(me)
    b2.free()
    ob.matrix_world = Matrix.Translation(head) @ rot
    ob.data.materials.append(mat(f"proc_{bone.name}", colour(bone.name)))
    for p in me.polygons:
        p.use_smooth = True
    vg = ob.vertex_groups.new(name=bone.name)
    vg.add(list(range(len(me.vertices))), 1.0, "REPLACE")
    objs.append(ob)
bm.free()
bpy.ops.object.select_all(action="DESELECT")
for o in objs:
    o.select_set(True)
bpy.context.view_layer.objects.active = objs[0]
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
bpy.ops.object.join()
body = bpy.context.view_layer.objects.active
body.name = "mannequin"
body.parent = arm
mod = body.modifiers.new("armature", "ARMATURE")
mod.object = arm
bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", export_skins=True, export_animations=False)
print("MANNEQUIN_STATS " + json.dumps({"bones": len(arm.data.bones),
                                       "triangles": sum(len(p.vertices) - 2 for p in body.data.polygons)}))
