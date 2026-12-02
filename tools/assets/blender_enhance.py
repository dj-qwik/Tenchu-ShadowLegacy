# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Automated geometry enhancement of an extracted rigged character (Blender, headless).

  blender -b --factory-startup -P tools/assets/blender_enhance.py -- <in.glb> <out.glb> [levels]
  blender -b --factory-startup -P tools/assets/blender_enhance.py -- <jobs.json> [levels]   (batch)

For each bone's part (vertex group): weld the PS1 triangles (they arrive unwelded, one vertex per
corner), mark the original creases as sharp where faces meet at > 50 degrees, smooth shading,
then Catmull-Clark subdivision (default 1 level) with UVs kept on their seams. Parts stay
rigid (100% to their bone), so the result can replace the original per part in the game.
Materials (named tex_<TSB>_<CBA> by the extractor) and their images are kept, so the game's own
textures still apply. Prints a JSON line with triangle counts before/after.
"""
import json
import sys

import bmesh
import bpy

argv = sys.argv[sys.argv.index("--") + 1:]


def enhance(src, out, levels):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=src)
    arm = next(o for o in bpy.context.scene.objects if o.type == "ARMATURE")
    mesh = next(o for o in bpy.context.scene.objects if o.type == "MESH")
    tris_before = sum(len(p.vertices) - 2 for p in mesh.data.polygons)
    for a in bpy.data.actions:                      # pose-independent: rest pose only
        bpy.data.actions.remove(a)

    parts = []
    for vg in mesh.vertex_groups:
        dup = mesh.copy()
        dup.data = mesh.data.copy()
        dup.name = f"enh_{vg.name}"
        bpy.context.scene.collection.objects.link(dup)
        bm = bmesh.new()
        bm.from_mesh(dup.data)
        dl = bm.verts.layers.deform.active
        kill = [v for v in bm.verts if dl is None or v[dl].get(vg.index, 0.0) < 0.5]
        bmesh.ops.delete(bm, geom=kill, context="VERTS")
        if not bm.verts:
            bm.free()
            bpy.data.objects.remove(dup)
            continue
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0005)
        for e in bm.edges:
            if len(e.link_faces) == 2 and e.calc_face_angle(0.0) > 0.87:
                e.smooth = False
        for f in bm.faces:
            f.smooth = True
        bm.to_mesh(dup.data)
        bm.free()
        sub = dup.modifiers.new("subd", "SUBSURF")
        sub.levels = sub.render_levels = levels
        sub.uv_smooth = "PRESERVE_BOUNDARIES"
        bpy.context.view_layer.objects.active = dup
        for m in list(dup.modifiers):
            if m.type != "ARMATURE":
                bpy.ops.object.modifier_apply(modifier=m.name)
        parts.append(dup)

    bpy.data.objects.remove(mesh)
    bpy.ops.object.select_all(action="DESELECT")
    for p in parts:
        p.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.join()
    enh = bpy.context.view_layer.objects.active
    enh.name = "enhanced"
    if not any(m.type == "ARMATURE" for m in enh.modifiers):
        am = enh.modifiers.new("armature", "ARMATURE")
        am.object = arm
    enh.parent = arm
    tris_after = sum(len(p.vertices) - 2 for p in enh.data.polygons)
    bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", export_skins=True, export_animations=False,
                              export_apply=False)
    print("ENHANCE_STATS " + json.dumps({"parts": len(parts), "triangles_before": tris_before,
                                         "triangles_after": tris_after, "levels": levels}))


if argv[0].lower().endswith('.json'):            # batch: [[in, out], ...]
    jobs = json.loads(open(argv[0], encoding='utf-8').read())
    lv = int(argv[1]) if len(argv) > 1 else 1
    for s, o in jobs:
        try:
            enhance(s, o, lv)
        except Exception as e:  # keep going; the caller checks which outputs exist
            print('ENHANCE_FAILED ' + json.dumps({'in': s, 'error': str(e)}))
else:
    enhance(argv[0], argv[1], int(argv[2]) if len(argv) > 2 else 1)
