# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Automated geometry enhancement of an extracted rigged character (Blender, headless).

  blender -b --factory-startup -P tools/assets/blender_enhance.py -- <in.glb> <out.glb> [levels]
  blender -b --factory-startup -P tools/assets/blender_enhance.py -- <jobs.json> [levels]   (batch)

For each bone's part (vertex group): weld the PS1 triangles (they arrive unwelded, one vertex per
corner), mark the original creases as sharp where faces meet at > 50 degrees, smooth shading,
then Catmull-Clark subdivision (default 1 level) with UVs kept on their seams. Subdivision alone
shrinks every closed part towards its middle (thin necks with the head on a sliver, balloon
thighs, gaps at the joints; user report 2026-12-03), so the control points are first moved,
over a few rounds, until the subdivided surface passes through the original vertices again
(--fit=N rounds, default 6; 0 = plain subdivision). Designed hard edges (two textures meeting
at a sharp angle, or folds over 80 degrees) are creased so they stay crisp (--crease=0: off).
Texture coordinates are interpolated linearly (not smoothed). Tenchu 1 humans keep their head as
the game made it (--keep-head=0: smooth it too), so painted faces keep their expression.
Parts stay
rigid (100% to their bone), so the result can replace the original per part in the game.
Continuous meshes (Tenchu 2: faces bridge the parts at the joints) are enhanced whole instead,
so the joints stay closed; each new vertex then follows its strongest joint. They are fitted the
same way (their limbs thinned too, 2026-12-03).
Optional --budget=N decimates the result to at most N x the original's triangles (default 0:
off). The renderer and Smooth motion's frame generation pay per triangle (2026-12-01: a 6x
Tenchu 2 Rikimaru took presented frames from ~157/s to ~100/s, ~132/s at 2x), but the user
preferred the full subdivision: decimation made the characters look faceted (2026-12-02).
Materials (named tex_<TSB>_<CBA> by the extractor) and their images are kept, so the game's own
textures still apply. Prints a JSON line with triangle counts before/after.
"""
import json
import sys

import bmesh
import bpy

argv = sys.argv[sys.argv.index("--") + 1:]


def dominant(v):
    return max(v.groups, key=lambda g: g.weight).group if v.groups else -1


def continuous(mesh):
    """Tenchu 2's characters are one mesh whose faces bridge parts at the joints; Tenchu 1's
    parts are separate. More than 5% bridging faces = continuous."""
    vs = mesh.data.vertices
    bridging = sum(1 for p in mesh.data.polygons if len({dominant(vs[i]) for i in p.vertices}) > 1)
    return bridging > 0.05 * max(1, len(mesh.data.polygons))


BUDGET = float(next((a.split("=", 1)[1] for a in argv if a.startswith("--budget=")), "0"))
FIT = int(next((a.split("=", 1)[1] for a in argv if a.startswith("--fit=")), "6"))
CREASE = float(next((a.split("=", 1)[1] for a in argv if a.startswith("--crease=")), "1"))
# Tenchu 1 humans (15-part rig, part02 = head, tools/assets/t1_rig.json): the head keeps its
# original triangles. Faces are painted on flat panels; rounding the head bent them, folding eye
# and brow corners down (Hanbe's angry look turned sad, user report 2026-12-03), and new points
# between texels got rounded texture coordinates. --keep-head=0: smooth heads too.
KEEP_HEAD = next((a.split("=", 1)[1] for a in argv if a.startswith("--keep-head=")), "1") != "0"


def mark_creases(bm):
    """Designed hard edges stay crisp under subdivision (full crease): where two textures meet at
    a sharp angle (> 50 degrees, e.g. a face panel against its hair; user report 2026-12-03:
    rounded, Hanbe's flat face became a puffy, oversized one) and any fold sharper than 80 degrees.
    Smooth runs of one texture (limbs, 6 to 8 sides, 45-60 degrees apart) are still rounded."""
    if CREASE <= 0:
        return
    layer = bm.edges.layers.float.get("crease_edge") or bm.edges.layers.float.new("crease_edge")
    for e in bm.edges:
        if len(e.link_faces) != 2:
            continue
        ang = e.calc_face_angle(0.0)
        f0, f1 = e.link_faces
        if (ang > 0.87 and f0.material_index != f1.material_index) or ang > 1.40:
            e[layer] = CREASE


def fit_subdivision(ob, sub):
    """Move the control vertices so the subdivided surface goes through the original vertex
    positions (Blender's subdivision result lists the original vertices first): each round adds
    the remaining offset of every original vertex. Returns [mean error before, after] (model units)."""
    me = ob.data
    n = len(me.vertices)
    orig = [v.co.copy() for v in me.vertices]
    ctrl = [c.copy() for c in orig]
    errs = []
    for it in range(FIT + 1):
        for v, c in zip(me.vertices, ctrl):
            v.co = c
        me.update()
        dg = bpy.context.evaluated_depsgraph_get()
        ev = ob.evaluated_get(dg)
        em = ev.to_mesh()
        if len(em.vertices) < n:
            ev.to_mesh_clear()
            break
        d = [orig[i] - em.vertices[i].co for i in range(n)]
        ev.to_mesh_clear()
        errs.append(sum(x.length for x in d) / max(1, n))
        if it == FIT:
            break
        for i in range(n):
            ctrl[i] += d[i]
    if len(errs) > 1 and errs[-1] > errs[0]:      # did not converge: plain subdivision
        for v, c in zip(me.vertices, orig):
            v.co = c
        me.update()
    return [errs[0], errs[-1]] if errs else [0.0, 0.0]


def budget_decimate(ob, tris_before):
    """Keep the result within BUDGET x the original's triangles (Smooth motion's frame
    generation and the renderer pay per triangle: a 6x character cost more than the whole
    rest of a Tenchu 2 scene). Collapse decimation keeps the subdivided silhouette, UV seams
    and the skin weights."""
    tris = sum(len(p.vertices) - 2 for p in ob.data.polygons)
    target = BUDGET * tris_before
    if BUDGET <= 0 or tris <= target:
        return
    dec = ob.modifiers.new("budget", "DECIMATE")
    dec.decimate_type = "COLLAPSE"
    dec.ratio = target / tris
    dec.use_collapse_triangulate = True
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.modifier_apply(modifier=dec.name)


def enhance_continuous(mesh, arm, out, levels, tris_before):
    """Whole mesh: weld, sharp creases, smooth shading, subdivision; the skin weights are
    interpolated by the subdivision (the converter then follows each vertex's strongest joint,
    as the game does)."""
    bm = bmesh.new()
    bm.from_mesh(mesh.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0005)
    for e in bm.edges:
        if len(e.link_faces) == 2 and e.calc_face_angle(0.0) > 0.87:
            e.smooth = False
    mark_creases(bm)
    for f in bm.faces:
        f.smooth = True
    bm.to_mesh(mesh.data)
    bm.free()
    sub = mesh.modifiers.new("subd", "SUBSURF")
    sub.levels = sub.render_levels = levels
    sub.uv_smooth = "NONE"   # texture follows the original layout (smoothed UVs drifted faces, 2026-12-03)
    bpy.context.view_layer.objects.active = mesh
    fit = [0.0, 0.0]
    if FIT > 0:                                     # thinner limbs otherwise (as Tenchu 1's parts)
        for m in mesh.modifiers:
            if m.type == "ARMATURE":
                m.show_viewport = False
        fit = fit_subdivision(mesh, sub)
        for m in mesh.modifiers:
            m.show_viewport = True
    bpy.ops.object.modifier_apply(modifier=sub.name)
    budget_decimate(mesh, tris_before)
    mesh.name = "enhanced"
    tris_after = sum(len(p.vertices) - 2 for p in mesh.data.polygons)
    bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", export_skins=True, export_animations=False,
                              export_apply=False)
    print("ENHANCE_STATS " + json.dumps({"mode": "continuous", "triangles_before": tris_before,
                                         "triangles_after": tris_after, "levels": levels,
                                         "fit_error_mm": [round(1000 * fit[0], 2), round(1000 * fit[1], 2)]}))


def enhance(src, out, levels):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=src)
    arm = next(o for o in bpy.context.scene.objects if o.type == "ARMATURE")
    mesh = next(o for o in bpy.context.scene.objects if o.type == "MESH")
    tris_before = sum(len(p.vertices) - 2 for p in mesh.data.polygons)
    for a in bpy.data.actions:                      # pose-independent: rest pose only
        bpy.data.actions.remove(a)
    if continuous(mesh):
        return enhance_continuous(mesh, arm, out, levels, tris_before)

    parts = []
    fits = []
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
        mark_creases(bm)
        for f in bm.faces:
            f.smooth = True
        bm.to_mesh(dup.data)
        bm.free()
        part_tris = sum(len(p.vertices) - 2 for p in dup.data.polygons)
        if KEEP_HEAD and len(mesh.vertex_groups) == 15 and vg.name in ("part02", "Head"):
            parts.append(dup)                       # the head as the game made it (see KEEP_HEAD)
            continue
        sub = dup.modifiers.new("subd", "SUBSURF")
        sub.levels = sub.render_levels = levels
        sub.uv_smooth = "NONE"   # texture follows the original layout (smoothed UVs drifted faces, 2026-12-03)
        bpy.context.view_layer.objects.active = dup
        if FIT > 0:
            for m in dup.modifiers:                 # rest pose: the fit works in the part's own shape
                if m.type == "ARMATURE":
                    m.show_viewport = False
            fits.append(fit_subdivision(dup, sub))
            for m in dup.modifiers:
                m.show_viewport = True
        for m in list(dup.modifiers):
            if m.type != "ARMATURE":
                bpy.ops.object.modifier_apply(modifier=m.name)
        budget_decimate(dup, part_tris)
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
                                         "triangles_after": tris_after, "levels": levels,
                                         "fit_error_mm": [round(1000 * sum(f[0] for f in fits) / max(1, len(fits)), 2),
                                                          round(1000 * sum(f[1] for f in fits) / max(1, len(fits)), 2)]}))


pos = [a for a in argv if not a.startswith("--")]
if pos[0].lower().endswith('.json'):            # batch: [[in, out], ...]
    jobs = json.loads(open(pos[0], encoding='utf-8').read())
    lv = int(pos[1]) if len(pos) > 1 else 1
    for s, o in jobs:
        try:
            enhance(s, o, lv)
        except Exception as e:  # keep going; the caller checks which outputs exist
            print('ENHANCE_FAILED ' + json.dumps({'in': s, 'error': str(e)}))
else:
    enhance(pos[0], pos[1], int(pos[2]) if len(pos) > 2 else 1)
