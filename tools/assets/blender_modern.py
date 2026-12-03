# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Build a modern character with MPFB in Blender, fitted to a Tenchu skeleton, and write it as an
SLM4 (skinned mesh with its own images; the host renderer draws it). Phase 6 R6g,
docs/phase6/R6G_MODERN_CHARACTERS.md. Run by tools/assets/t1_modern.py:

  blender -b -P tools/assets/blender_modern.py -- <job.json>

job.json: {"rig": {"parts": [{"pivot": [x, y, z] (PS1 units, y down), "parent": k}, ...],
           "height": mm}, "fingerprint": [...], "out": "file.slm", "preview": "file.png" (optional),
           "character": {...} (macro, skin, hair, eyebrows, clothes, outfit colours; see
           modern_characters.json)}

Steps: MPFB human (body, skin, eyes, eyebrows, hair) with its "game_engine" rig -> outfit: the
authored MakeHuman clothes listed under "clothes" (MPFB refits them to the body and hides the skin
under them; we keep the skin around the eyes and draw them opaque), or, with none listed, a
procedural outfit from the body's own surface (generated cloth and chain-mail images with normal
maps) -> the rig fitted onto the game's joint pivots (uniform scale, then each
bone placed, turned and stretched so its joints sit on the game's) -> that pose baked as the rest
pose -> bone weights merged into the game's 15 parts (up to 4 per vertex) -> SLM4 (inverse binds:
the game's pivots; tools/assets/gltf_to_slm.py convert_v4 documents the layout).
MPFB (GPL-3.0-or-later) runs only on the player's PC; its system assets are CC0.
"""
import bpy
import bmesh
import json
import math
import os
import struct
import sys
import tempfile

import numpy as np
from mathutils import Matrix, Vector

argv = sys.argv[sys.argv.index("--") + 1:]
JOB = json.load(open(argv[0], encoding="utf-8"))
CH = JOB["character"]


def dyn(pkg, key):
    for name, mod in sys.modules.items():
        if name.endswith(pkg):
            return getattr(mod, key)
    raise ImportError(pkg)


HumanService = dyn("mpfb.services.humanservice", "HumanService")
AssetService = dyn("mpfb.services.assetservice", "AssetService")

# game_engine rig bone -> Tenchu 1 part (tools/assets/t1_rig.json numbering)
BONE_PART = {"Root": 0, "pelvis": 0, "spine_01": 1, "spine_02": 1, "spine_03": 1, "clavicle_l": 1, "clavicle_r": 1,
             "neck_01": 2, "head": 2, "upperarm_r": 3, "lowerarm_r": 4, "upperarm_l": 5, "lowerarm_l": 6,
             "thigh_r": 7, "calf_r": 8, "foot_r": 9, "ball_r": 9, "thigh_l": 10, "calf_l": 11, "foot_l": 12, "ball_l": 12,
             "hand_r": 13, "hand_l": 14}
for side, part in (("r", 13), ("l", 14)):
    for f in ("index", "middle", "ring", "pinky", "thumb"):
        for n in (1, 2, 3):
            BONE_PART[f"{f}_0{n}_{side}"] = part


def ps1_to_bl(p):
    return Vector((p[0] * 0.001, p[2] * 0.001, -p[1] * 0.001))


def bl_to_ps1(v):
    return (v.x * 1000.0, -v.z * 1000.0, v.y * 1000.0)


# ---------------------------------------------------------------------------------- textures
def save_png(name, rgba):
    h, w, _ = rgba.shape
    img = bpy.data.images.new(name, w, h, alpha=True)
    img.pixels.foreach_set(np.ascontiguousarray(rgba[::-1]).astype(np.float32).ravel())
    path = os.path.join(tempfile.gettempdir(), f"sl_{name}.png")
    img.filepath_raw = path
    img.file_format = "PNG"
    img.save()
    return img, path


def normal_from_height(hgt, strength):
    gy, gx = np.gradient(hgt)
    n = np.dstack((-gx * strength, gy * strength, np.ones_like(hgt)))
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    return np.dstack((n * 0.5 + 0.5, np.ones_like(hgt)))


def fabric(name, rgb, seed, n=512):
    """Woven cotton: fine plain weave, slub threads and soft mottling; colour and normal map."""
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[0:n, 0:n].astype(np.float32)
    k = 2 * math.pi * 64 / n
    warp, weft = np.sin(x * k), np.sin(y * k)
    weave = 0.5 + 0.25 * np.where(np.sin(x * k / 2) * np.sin(y * k / 2) > 0, warp, weft)
    slub = rng.normal(0, 1, (n // 8, n // 8)).repeat(8, 0).repeat(8, 1) * 0.06
    mottle = np.real(np.fft.ifft2(np.fft.fft2(rng.normal(0, 1, (n, n))) * np.exp(-((np.fft.fftfreq(n)[:, None] ** 2 + np.fft.fftfreq(n)[None, :] ** 2) * 1200))))
    mottle = (mottle - mottle.mean()) / (mottle.std() + 1e-6) * 0.07
    hgt = weave + slub + mottle
    lum = 0.82 + 0.25 * (hgt - hgt.mean())
    col = np.dstack([np.clip(lum * c, 0, 1) for c in rgb] + [np.ones_like(lum)])
    return save_png(name, col), save_png(name + "_n", normal_from_height(hgt, 3.0))


def chainmail(name, rgb, n=512):
    """Riveted ring mail: overlapping rings in staggered rows over a dark under-layer."""
    y, x = np.mgrid[0:n, 0:n].astype(np.float32)
    s = 16.0
    hgt = np.zeros((n, n), np.float32)
    for oy, ox in ((0, 0), (s / 2, s / 2)):
        cx = (x - ox) % s - s / 2
        cy = (y - oy) % s - s / 2
        r = np.sqrt(cx * cx + cy * cy)
        ring = np.clip(1.0 - np.abs(r - s * 0.32) / (s * 0.09), 0, 1)
        hgt = np.maximum(hgt, ring)
    lum = 0.15 + 0.85 * hgt
    col = np.dstack([np.clip(lum * c, 0, 1) for c in rgb] + [np.ones_like(lum)])
    return save_png(name, col), save_png(name + "_n", normal_from_height(hgt, 4.0))


def material(name, img_pair, rough, metal):
    m = bpy.data.materials.new(name)
    m["sl_images"] = [img_pair[0][1], img_pair[1][1]]
    m["sl_rough"], m["sl_metal"] = rough, metal
    return m


# ---------------------------------------------------------------------------------- human
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)
macro = dict({"gender": 1.0, "age": 0.5, "muscle": 0.5, "weight": 0.5, "proportions": 0.5, "height": 0.5,
              "cupsize": 0.5, "firmness": 0.5, "race": {"asian": 1.0, "caucasian": 0.0, "african": 0.0}}, **CH.get("macro", {}))
human = HumanService.create_human(macro_detail_dict=macro)
HumanService.add_builtin_rig(human, "game_engine")


def find(frag, sub):
    p = AssetService.find_asset_absolute_path(frag, sub)
    if not p:
        raise SystemExit(f"MPFB asset not found: {sub}/{frag}")
    return p


HumanService.set_character_skin(find(CH.get("skin", "young_asian_male/young_asian_male.mhmat"), "skins"), human)
for frag, sub, kind in ((CH.get("eyes", "high-poly/high-poly.mhclo"), "eyes", "Eyes"),
                        (CH.get("eyebrows", "eyebrow006/eyebrow006.mhclo"), "eyebrows", "Eyebrows"),
                        (CH.get("hair", "short02/short02.mhclo"), "hair", "Hair")):
    if frag:
        HumanService.add_mhclo_asset(find(frag, sub), human, asset_type=kind)
for frag in CH.get("clothes", []):           # authored MakeHuman clothes (they refit to the body)
    HumanService.add_mhclo_asset(find(frag, "clothes"), human, asset_type="Clothes")
    # MPFB hides the skin under a garment ("Delete.<name>" group). Keep the skin around the eyes:
    # a mask's eye slit would otherwise show bare eyeballs without lids. The rest of the face stays
    # hidden (the nose would poke through the mask).
    grp = human.vertex_groups.get("Delete." + os.path.basename(frag).rsplit(".", 1)[0].replace(" ", "_"))
    head = human.vertex_groups.get("head")
    eyes = [o for o in bpy.data.objects if o.type == "MESH" and "eye" in o.name.lower()
            and not any(k in o.name.lower() for k in ("brow", "lash"))]
    if grp is not None and head is not None and eyes:
        ez = [(o.matrix_world @ v.co).z for o in eyes for v in o.data.vertices]
        lo, hi = min(ez) - 0.012, max(ez) + 0.025
        keep = [v.index for v in human.data.vertices
                if lo < (human.matrix_world @ v.co).z < hi
                and any(g.group == head.index and g.weight > 0.05 for g in v.groups)]
        grp.remove(keep)
# authored clothes are drawn opaque in game (no blend flag): show them the same way in the preview
for ob in [o for o in bpy.data.objects if o.type == "MESH"]:
    if not any(k in ob.name.lower() for k in [os.path.basename(f).rsplit(".", 1)[0].lower() for f in CH.get("clothes", [])]):
        continue
    for mt in ob.data.materials:
        if mt is None or not mt.node_tree:
            continue
        trees = [mt.node_tree] + [n.node_tree for n in mt.node_tree.nodes if n.type == "GROUP" and n.node_tree]
        for t in trees:
            for n in t.nodes:
                s = n.inputs.get("Alpha")
                if s is not None and n.type == "BSDF_PRINCIPLED":
                    for ln in list(s.links):
                        t.links.remove(ln)
                    s.default_value = 1.0
arm =next(o for o in bpy.data.objects if o.type == "ARMATURE")
dg = bpy.context.evaluated_depsgraph_get()


def bone_weight_mask(mesh_obj, bones):
    """Per vertex: summed weight of the named bones' groups."""
    idx = {g.index for g in mesh_obj.vertex_groups if g.name in bones}
    w = np.zeros(len(mesh_obj.data.vertices), np.float32)
    for v in mesh_obj.data.vertices:
        for g in v.groups:
            if g.group in idx:
                w[v.index] += g.weight
    return w


# ---------------------------------------------------------------------------------- fit
parts = JOB["rig"]["parts"]
piv = [ps1_to_bl(p["pivot"]) for p in parts]
meshes = [o for o in bpy.data.objects if o.type == "MESH"]
# height of the whole body: clothes' delete masks (hidden skin, e.g. the top of the head under a
# hood) must not shorten it
dmods = [m for m in human.modifiers if m.type == "MASK" and m.name.startswith("Delete.") and m.show_viewport]
for m in dmods:
    m.show_viewport = False
dg = bpy.context.evaluated_depsgraph_get()
cur_h = max((o.matrix_world @ v.co).z for o in [human] for v in o.evaluated_get(dg).to_mesh().vertices)
human.evaluated_get(dg).to_mesh_clear()
for m in dmods:
    m.show_viewport = True
scale = JOB["rig"]["height"] * 0.001 / max(cur_h, 1e-3)
arm.scale = (scale, scale, scale)
bpy.context.view_layer.update()
for b in arm.data.bones:
    b.inherit_scale = "NONE"
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode="POSE")
P = arm.pose.bones
W = arm.matrix_world


def head(name):
    return W @ P[name].head


def place(name, head_to=None, tail_to=None):
    """Move (if given and the bone is not connected), turn and stretch a pose bone so its head
    and tail land on the targets (world space)."""
    pb = P[name]
    M = W @ pb.matrix
    if head_to is not None and not pb.bone.use_connect:
        M = Matrix.Translation(head_to - M.to_translation()) @ M
    if tail_to is not None:
        h = M.to_translation()
        cur = (W @ pb.tail) - (W @ pb.head)
        d = tail_to - h
        if cur.length > 1e-6 and d.length > 1e-6:
            q = cur.normalized().rotation_difference(d.normalized())
            M = Matrix.Translation(h) @ q.to_matrix().to_4x4() @ Matrix.Translation(-h) @ M
            M = M @ Matrix.Scale(d.length / cur.length, 4, (0, 1, 0))
    pb.matrix = W.inverted() @ M
    bpy.context.view_layer.update()


place("pelvis", head_to=piv[0])
# spine chain spine_01..03 + neck_01: from the chest pivot to the head pivot
place("spine_01", head_to=piv[1])
chain = ["spine_01", "spine_02", "spine_03"]
a, z = head("spine_01"), head("neck_01")
tgt = piv[2]
q = (z - a).normalized().rotation_difference((tgt - a).normalized())
s = (tgt - a).length / max((z - a).length, 1e-6)
pb = P["spine_01"]
M = W @ pb.matrix
M = Matrix.Translation(a) @ q.to_matrix().to_4x4() @ Matrix.Translation(-a) @ M
pb.matrix = W.inverted() @ M
bpy.context.view_layer.update()
for nm in chain:
    pbn = P[nm]
    M = W @ pbn.matrix
    pbn.matrix = W.inverted() @ (M @ Matrix.Scale(s, 4, (0, 1, 0)))
    bpy.context.view_layer.update()
for side, (sh, el, wr, hip, kn, an) in (("r", (3, 4, 13, 7, 8, 9)), ("l", (5, 6, 14, 10, 11, 12))):
    place(f"clavicle_{side}", tail_to=piv[sh])
    place(f"upperarm_{side}", head_to=piv[sh], tail_to=piv[el])
    place(f"lowerarm_{side}", head_to=piv[el], tail_to=piv[wr])
    place(f"hand_{side}", head_to=piv[wr])
    place(f"thigh_{side}", head_to=piv[hip], tail_to=piv[kn])
    place(f"calf_{side}", head_to=piv[kn], tail_to=piv[an])
    place(f"foot_{side}", head_to=piv[an])
place("neck_01", head_to=piv[2])
bpy.ops.object.mode_set(mode="OBJECT")
fit = {nm: round((head(nm) - piv[k]).length * 1000.0, 1) for nm, k in
       (("pelvis", 0), ("spine_01", 1), ("neck_01", 2), ("upperarm_r", 3), ("lowerarm_r", 4), ("hand_r", 13),
        ("upperarm_l", 5), ("lowerarm_l", 6), ("hand_l", 14), ("thigh_r", 7), ("calf_r", 8), ("foot_r", 9),
        ("thigh_l", 10), ("calf_l", 11), ("foot_l", 12))}
print("FIT_MM " + json.dumps(fit))

# ---------------------------------------------------------------------------------- posed body
# Everything below works in the fitted pose (the game's rest pose), in world space.
dg = bpy.context.evaluated_depsgraph_get()


def evaluated_copy(ob, name):
    """A static mesh object of `ob` as evaluated now (pose, masks), with its vertex groups."""
    ev = ob.evaluated_get(dg)
    me = bpy.data.meshes.new_from_object(ev, preserve_all_data_layers=True, depsgraph=dg)
    me.transform(ob.matrix_world)
    st = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(st)
    for g in ob.vertex_groups:
        st.vertex_groups.new(name=g.name)
    return st


body = evaluated_copy(human, "body_static")
bvn = {g.index: g.name for g in body.vertex_groups}
NB = len(body.data.vertices)
bone_w = [dict() for _ in range(NB)]
part_w = np.zeros((NB, 16), np.float32)
for v in body.data.vertices:
    for g in v.groups:
        nm = bvn.get(g.group, "")
        bone_w[v.index][nm] = bone_w[v.index].get(nm, 0.0) + g.weight
        p = BONE_PART.get(nm)
        if p is not None:
            part_w[v.index, p] += g.weight
s_ = part_w.sum(1, keepdims=True)
part_w = np.where(s_ > 0, part_w / np.maximum(s_, 1e-9), 0)
part_w[s_[:, 0] == 0, 0] = 1.0
BCO = np.array([v.co[:] for v in body.data.vertices], np.float32)


def region(*bones):
    return np.array([sum(bw.get(b, 0.0) for b in bones) for bw in bone_w], np.float32)


R_TORSO = region("pelvis", "spine_01", "spine_02", "spine_03", "clavicle_l", "clavicle_r")
R_UARM = region("upperarm_l", "upperarm_r")
R_LARM = region("lowerarm_l", "lowerarm_r")
R_HAND = region(*[b for b in BONE_PART if b.startswith(("hand_", "index", "middle", "ring", "pinky", "thumb"))])
R_LEG = region("thigh_l", "thigh_r", "calf_l", "calf_r")
R_FOOT = region("foot_l", "foot_r", "ball_l", "ball_r")
R_HEAD = region("head", "neck_01")
ZMIN, ZMAX = float(BCO[:, 2].min()), float(BCO[:, 2].max())
HGT = ZMAX - ZMIN
z_of = lambda f: ZMIN + HGT * f
WAIST = z_of(0.56)
helper_vert = np.zeros(NB, bool)
for gname in ("HelperGeometry", "JointCubes"):
    gi = body.vertex_groups.get(gname)
    if gi is not None:
        for v in body.data.vertices:
            for g in v.groups:
                if g.group == gi.index and g.weight > 0:
                    helper_vert[v.index] = True
from mathutils.bvhtree import BVHTree
from mathutils.interpolate import poly_3d_calc
bm_body = bmesh.new()
bm_body.from_mesh(body.data)
bmesh.ops.delete(bm_body, geom=[v for v in bm_body.verts if helper_vert[v.index]], context="VERTS")
bm_body.verts.ensure_lookup_table()
keep_idx = [v.index for v in bm_body.verts]                 # after delete: new order
orig_of = np.array([int(i) for i in range(len(bm_body.verts))])
body_clean = bpy.data.meshes.new("body_clean")
bm_body.to_mesh(body_clean)
bm_body.free()
# map body_clean vertices back to body_static by position (helpers removed keeps order of the rest)
clean_ob = bpy.data.objects.new("body_clean", body_clean)
bpy.context.scene.collection.objects.link(clean_ob)
CCO = np.array([v.co[:] for v in body_clean.vertices], np.float32)
nonhelper = np.nonzero(~helper_vert)[0]
CLEAN_TO_BODY = nonhelper if len(nonhelper) == len(CCO) else None
BVH = BVHTree.FromPolygons([v.co for v in body_clean.vertices], [tuple(pl.vertices) for pl in body_clean.polygons])


def transfer_weights(co_list):
    """Per point: the body's part weights at its nearest surface point (barycentric)."""
    out = []
    for co in co_list:
        loc, _n, fi, _d = BVH.find_nearest(Vector(co))
        if fi is None:
            out.append([(0, 1.0)]); continue
        poly = body_clean.polygons[fi]
        vids = list(poly.vertices)
        ws = poly_3d_calc([body_clean.vertices[i].co for i in vids], loc)
        acc = np.zeros(16, np.float32)
        for vi, w in zip(vids, ws):
            bi = CLEAN_TO_BODY[vi] if CLEAN_TO_BODY is not None else vi
            acc += max(w, 0.0) * part_w[bi]
        top = np.argsort(-acc)[:4]
        tot = float(acc[top].sum()) or 1.0
        out.append([(int(p), float(acc[p]) / tot) for p in top if acc[p] > 1e-4] or [(0, 1.0)])
    return out


# ---------------------------------------------------------------------------------- outfit
out = CH.get("outfit", {})
gi_col, mail_col = out.get("gi", [0.10, 0.10, 0.12]), out.get("mail", [0.55, 0.56, 0.60])
pants_col, mask_col = out.get("pants", [0.09, 0.09, 0.11]), out.get("mask", [0.06, 0.06, 0.07])
belt_col, wrap_col = out.get("belt", [0.16, 0.13, 0.11]), out.get("wraps", [0.20, 0.19, 0.17])
guard_col = out.get("guards", [0.12, 0.10, 0.09])


def wrap_tex(name, rgb, n=512):
    """Bound strips: diagonal bands of coarse cloth (kyahan, belt)."""
    y, x = np.mgrid[0:n, 0:n].astype(np.float32)
    band = 0.5 + 0.5 * np.sin((x + y) * 2 * math.pi / 64)
    edge = np.clip(np.abs(((x + y) % 64) - 32) / 32, 0, 1) ** 6
    rng = np.random.default_rng(7)
    hgt = 0.6 * band - 0.5 * edge + rng.normal(0, 0.04, (n, n))
    lum = 0.8 + 0.3 * (hgt - hgt.mean())
    col = np.dstack([np.clip(lum * c, 0, 1) for c in rgb] + [np.ones_like(lum)])
    return save_png(name, col), save_png(name + "_n", normal_from_height(hgt, 2.5))


def leather_tex(name, rgb, n=512):
    rng = np.random.default_rng(11)
    noise = np.real(np.fft.ifft2(np.fft.fft2(rng.normal(0, 1, (n, n))) * np.exp(-((np.fft.fftfreq(n)[:, None] ** 2 + np.fft.fftfreq(n)[None, :] ** 2) * 300))))
    noise = (noise - noise.mean()) / (noise.std() + 1e-6)
    y, x = np.mgrid[0:n, 0:n].astype(np.float32)
    plate = ((np.abs(((y % 128) - 64)) < 56) & (np.abs(((x % 160) - 80)) < 70)).astype(np.float32)
    hgt = 0.15 * noise + 0.6 * plate
    lum = 0.75 + 0.35 * (0.15 * noise) + 0.15 * plate
    col = np.dstack([np.clip(lum * c, 0, 1) for c in rgb] + [np.ones_like(lum)])
    return save_png(name, col), save_png(name + "_n", normal_from_height(hgt, 2.0))


M = {"mail": material("mail", chainmail("mail", mail_col), 0.4, 0.9),
     "gi": material("gi", fabric("gi", gi_col, 1), 0.85, 0.0),
     "pants": material("pants", fabric("pants", pants_col, 2), 0.88, 0.0),
     "mask": material("mask", fabric("mask", mask_col, 3), 0.8, 0.0),
     "tabi": material("tabi", fabric("tabi", out.get("tabi", [0.08, 0.08, 0.09]), 4), 0.8, 0.0),
     "belt": material("belt", wrap_tex("belt", belt_col), 0.75, 0.0),
     "wraps": material("wraps", wrap_tex("wraps", wrap_col), 0.8, 0.0),
     "guards": material("guards", leather_tex("guards", guard_col), 0.5, 0.35)}


def piece(name, keep, offset, mat, smooth=2, tile=8.0, radial=None):
    """A garment cut from the posed body: faces whose vertices pass `keep` (body vertex index),
    smoothed, pushed out along the normals by `offset` (m); radial(co) may add an outward push
    (m) for volume. Returns the object (world space, no modifiers)."""
    bm = bmesh.new()
    bm.from_mesh(body.data)
    bm.verts.ensure_lookup_table()
    kill = [v for v in bm.verts if helper_vert[v.index] or not keep(v.index)]
    bmesh.ops.delete(bm, geom=kill, context="VERTS")
    for _ in range(smooth):
        bmesh.ops.smooth_vert(bm, verts=bm.verts, factor=0.5, use_axis_x=True, use_axis_y=True, use_axis_z=True)
    bm.normal_update()
    for v in bm.verts:
        push = offset + (radial(v.co) if radial else 0.0)
        v.co += v.normal * push
    uvl = bm.loops.layers.uv.active
    if uvl is not None:
        for f in bm.faces:
            for lp in f.loops:
                lp[uvl].uv = lp[uvl].uv * tile
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    me.materials.clear()
    me.materials.append(M[mat])
    for p in me.polygons:
        p.use_smooth = True
        p.material_index = 0
    return ob


def simulate(ob, pin, colliders, frames=36, mass=0.3, bend=0.8):
    """Drape with Blender's cloth solver: `pin(co)` -> pin weight 0..1; gravity and collision with
    the colliders; the result is applied."""
    vg = ob.vertex_groups.new(name="pin")
    for v in ob.data.vertices:
        w = pin(v.co)
        if w > 0:
            vg.add([v.index], w, "REPLACE")
    for c in colliders:
        if not any(m.type == "COLLISION" for m in c.modifiers):
            c.modifiers.new("collision", "COLLISION")
            c.collision.thickness_outer = 0.006
            c.collision.cloth_friction = 8.0
    md = ob.modifiers.new("cloth", "CLOTH")
    st = md.settings
    st.quality = 8
    st.mass = mass
    st.air_damping = 2.0
    st.tension_stiffness = st.compression_stiffness = 12.0
    st.shear_stiffness = 6.0
    st.bending_stiffness = bend
    st.vertex_group_mass = "pin"
    st.pin_stiffness = 1.0
    cs = md.collision_settings
    cs.distance_min = 0.005
    cs.collision_quality = 4
    cs.use_self_collision = False
    sc = bpy.context.scene
    sc.frame_start, sc.frame_end = 1, frames
    md.point_cache.frame_start, md.point_cache.frame_end = 1, frames
    for f in range(1, frames + 1):
        sc.frame_set(f)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    bpy.ops.object.modifier_apply(modifier=md.name)
    ob.select_set(False)
    g = ob.vertex_groups.get("pin")
    if g is not None:
        ob.vertex_groups.remove(g)


def axis_push(co, pairs, amount):
    """Outward push for volume around the nearest limb axis (pairs of joint pivots)."""
    best = None
    for a, b, k in pairs:
        ab = b - a
        t = max(0.0, min(1.0, (co - a).dot(ab) / max(ab.length_squared, 1e-9)))
        d = (co - (a + ab * t)).length
        if best is None or d < best[0]:
            best = (d, t, k)
    return amount(best[1], best[2]) if best else 0.0


LEGS = [(piv[7], piv[8], "thigh"), (piv[8], piv[9], "calf"), (piv[10], piv[11], "thigh"), (piv[11], piv[12], "calf")]
KNEE = (piv[8].z + piv[11].z) / 2
ANKLE = (piv[9].z + piv[12].z) / 2
SHIN = ANKLE + (KNEE - ANKLE) * 0.55

def make_outfit():
    global covered
    # chain-mail shirt over torso and arms to the wrists
    mail = piece("mail", lambda i: (R_TORSO[i] + R_UARM[i] + R_LARM[i] > 0.5 or (R_HEAD[i] > 0.2 and BCO[i, 2] < z_of(0.85)))
                 and R_HAND[i] < 0.3 and BCO[i, 2] > WAIST - 0.06, 0.004, "mail", tile=14.0)
    PROCEDURAL = not CH.get("clothes")          # no authored clothes: generate the outfit
    # baggy trousers: legs and hips, wide at the knee, draped, gathered into the shin wraps
    pants = piece("pants", lambda i: (R_LEG[i] > 0.3 or (R_TORSO[i] > 0.4 and BCO[i, 2] < WAIST + 0.04))
                  and R_FOOT[i] < 0.3 and BCO[i, 2] > ANKLE + 0.03, 0.012, "pants", smooth=3, tile=9.0,
                  radial=lambda co: axis_push(co, LEGS, lambda t, k: (0.055 * math.sin(math.pi * min(1.0, t * 0.9 + 0.1)) if k == "thigh"
                                                                       else 0.045 * max(0.0, 1.0 - t * 1.6))))
    simulate(pants, lambda co: 1.0 if co.z > WAIST - 0.03 or co.z < SHIN - 0.02 else 0.0, [body], frames=40, mass=0.35)
    # sleeveless jacket over the mail, flaring below the belt
    jacket = piece("jacket", lambda i: R_TORSO[i] > 0.55 and R_UARM[i] < 0.25 and BCO[i, 2] > z_of(0.47) and BCO[i, 2] < z_of(0.83),
                   0.016, "gi", smooth=2, tile=9.0, radial=lambda co: 0.03 * max(0.0, (WAIST - co.z) / max(WAIST - z_of(0.47), 1e-3)))
    simulate(jacket, lambda co: 1.0 if co.z > z_of(0.70) else 0.0, [body, pants], frames=36, mass=0.3)
    # belt, shin wraps, forearm guards, tabi, mask
    belt = piece("belt", lambda i: R_TORSO[i] > 0.3 and abs(BCO[i, 2] - WAIST) < 0.045, 0.036, "belt", smooth=3, tile=6.0)
    wraps = piece("wraps", lambda i: R_LEG[i] > 0.5 and ANKLE + 0.02 < BCO[i, 2] < SHIN + 0.02, 0.026, "wraps", smooth=2, tile=6.0)
    guards = piece("guards", lambda i: R_LARM[i] > 0.6 and R_HAND[i] < 0.2, 0.012, "guards", smooth=2, tile=3.0)
    tabi = piece("tabi", lambda i: R_FOOT[i] > 0.4 or (R_LEG[i] > 0.4 and BCO[i, 2] <= ANKLE + 0.04), 0.004, "tabi", tile=6.0)
    nose_z = z_of(0.915)
    mask = piece("mask", lambda i: R_HEAD[i] > 0.55 and BCO[i, 2] < nose_z and BCO[i, 2] > z_of(0.80), 0.006, "mask", smooth=3, tile=5.0)
    GARMENTS = [mail, pants, jacket, belt, wraps, guards, tabi, mask]
    # body skin hidden under the outfit: not exported (fewer triangles, nothing pokes through)
    covered = ((R_TORSO + R_UARM + R_LARM) > 0.5) & (R_HAND < 0.3) & (BCO[:, 2] > WAIST - 0.06) & (BCO[:, 2] < z_of(0.83))
    covered |= (R_LEG > 0.5) & (BCO[:, 2] > ANKLE + 0.05)
    covered |= R_FOOT > 0.6
    return [mail, pants, jacket, belt, wraps, guards, tabi, mask]


covered = np.zeros(NB, bool)
GARMENTS = make_outfit() if CH.get("clothes") is None or not CH.get("clothes") else []
print("OUTFIT " + json.dumps({o.name: len(o.data.polygons) for o in GARMENTS} | {"covered_body_verts": int(covered.sum()), "clothes": CH.get("clothes", [])}))

# ---------------------------------------------------------------------------------- export
def images_of(mat):
    if mat is None:
        return None, None
    if "sl_images" in mat:
        return mat["sl_images"][0], mat["sl_images"][1]
    base = nrm = None
    if mat.node_tree:
        for n in mat.node_tree.nodes:
            imgs = []
            if n.type == "TEX_IMAGE" and n.image:
                imgs.append(n.image)
            if n.type == "GROUP" and n.node_tree:
                imgs += [m.image for m in n.node_tree.nodes if m.type == "TEX_IMAGE" and m.image]
            for im in imgs:
                p = bpy.path.abspath(im.filepath)
                low = os.path.basename(p).lower()
                if not os.path.isfile(p):
                    continue
                if "normal" in low or low.endswith("_n.png"):
                    nrm = nrm or p
                elif base is None and not any(k in low for k in ("bump", "spec", "rough", "ao", "sss", "displ")):
                    base = p
    return base, nrm


def mat_kind(mat):
    n = (mat.name if mat else "").lower()
    if mat is not None and "sl_rough" in mat:
        return float(mat["sl_rough"]), float(mat["sl_metal"]), 1
    if "eye" in n and "brow" not in n and "lash" not in n:
        return 0.15, 0.0, 1
    if any(k in n for k in ("hair", "brow", "lash", "short", "long", "bob", "pony", "braid", "afro")):
        return 0.6, 0.0, 2
    return 0.55, 0.0, 1          # skin


mats, ranges = [], {}


def emit(ob, me, weights_of, skip_poly=None, world=True):
    me.calc_loop_triangles()
    uvl = me.uv_layers.active.data if me.uv_layers.active else None
    MW = ob.matrix_world if world else Matrix.Identity(4)
    NM = MW.to_3x3().inverted().transposed()
    cn = me.corner_normals
    for tri in me.loop_triangles:
        if skip_poly is not None and skip_poly(tri):
            continue
        mat = me.materials[tri.material_index] if len(me.materials) else None
        key = (ob.name, mat.name if mat else "")
        if key not in ranges:
            base, nrm = images_of(mat)
            rough, metal, alpha = mat_kind(mat)
            mats.append({"base": base, "nrm": nrm, "rough": rough, "metal": metal, "alpha": alpha})
            ranges[key] = (len(mats) - 1, bytearray())
        buf = ranges[key][1]
        for li in tri.loops:
            vi = me.loops[li].vertex_index
            pw = MW @ me.vertices[vi].co
            nw = (NM @ cn[li].vector).normalized()
            x, y, z = bl_to_ps1(pw)
            u, v = (uvl[li].uv[0], 1.0 - uvl[li].uv[1]) if uvl else (0.0, 0.0)
            ws = weights_of(vi)
            js = ws + [(0, 0.0)] * (4 - len(ws))
            q = [int(round(255 * w)) for _, w in js]
            q[q.index(max(q))] += 255 - sum(q)
            buf += struct.pack("<8f4B4B", x, y, z, nw.x, -nw.z, nw.y, u, v, *[p for p, _ in js], *q)


# MPFB meshes (body minus covered skin, eyes, eyebrows, hair), as evaluated in the pose
for ob in [o for o in bpy.data.objects if o.type == "MESH" and o.parent == arm]:
    eval_ob = ob.evaluated_get(dg)
    me = eval_ob.to_mesh()
    vg = {g.index: g.name for g in ob.vertex_groups}
    wts = []
    for v in me.vertices:
        acc = {}
        for g in v.groups:
            part = BONE_PART.get(vg.get(g.group, ""))
            if part is not None and g.weight > 0:
                acc[part] = acc.get(part, 0.0) + g.weight
        top = sorted(acc.items(), key=lambda t: -t[1])[:4] or [(0, 1.0)]
        tot = sum(w for _, w in top)
        wts.append([(p, w / tot) for p, w in top])
    skip = None
    if ob is human and len(me.vertices) == NB:
        skip = lambda tri, me=me: all(covered[me.loops[li].vertex_index] for li in tri.loops)
    elif ob is human:          # mask modifier changed the count: match by position
        pos = {tuple(np.round(BCO[i], 5)): i for i in range(NB)}
        cv = [covered[pos.get(tuple(np.round((ob.matrix_world @ v.co)[:], 5)), 0)] for v in me.vertices]
        skip = lambda tri, me=me, cv=cv: all(cv[me.loops[li].vertex_index] for li in tri.loops)
    emit(ob, me, lambda vi, w=wts: w[vi], skip)
    eval_ob.to_mesh_clear()
for g in GARMENTS:
    tw = transfer_weights([v.co[:] for v in g.data.vertices])
    emit(g, g.data, lambda vi, w=tw: w[vi])

fp = JOB["fingerprint"]
npart = len(parts)
blob = bytearray(b"SLM4" + struct.pack("<I", npart) + struct.pack(f"<{npart}H", *fp))
if npart & 1:
    blob += b"\0\0"
for k in range(npart):
    x, y, zz = parts[k]["pivot"]
    blob += struct.pack("<12f", 1, 0, 0, -x, 0, 1, 0, -y, 0, 0, 1, -zz)
blob += struct.pack("<I", len(mats))
for m in mats:
    b = open(m["base"], "rb").read() if m["base"] else b""
    n = open(m["nrm"], "rb").read() if m["nrm"] else b""
    flags = (1 if b else 0) | (2 if m["alpha"] == 2 else 0) | (4 if n else 0)
    blob += struct.pack("<I4f2f", flags, 1, 1, 1, 1, m["rough"], m["metal"]) + struct.pack("<I", len(b)) + b + struct.pack("<I", len(n)) + n
blob += struct.pack("<I", len(ranges))
ntri = 0
for mi, data in ranges.values():
    blob += struct.pack("<II", mi, len(data) // 40) + data
    ntri += len(data) // 120
open(JOB["out"], "wb").write(bytes(blob))
print("MODERN_STATS " + json.dumps({"materials": len(mats), "ranges": len(ranges), "triangles": ntri,
                                     "bytes": len(blob), "scale": round(scale, 4)}))

# ---------------------------------------------------------------------------------- preview
if JOB.get("preview"):
    sc = bpy.context.scene
    for o in (body, clean_ob):
        o.hide_render = True
    human.hide_render = False
    # the exported body hides covered skin: do the same here with a mask on a copy of the group
    # (procedural outfits only; with authored clothes MPFB's own delete mask already does it and
    # the evaluated body's vertex numbers no longer match the base mesh)
    if covered.any() and len(human.data.vertices) == NB:
        vgc = human.vertex_groups.new(name="sl_visible")
        for i in range(NB):
            if not covered[i]:
                vgc.add([i], 1.0, "REPLACE")
        mk = human.modifiers.new("sl_mask", "MASK"); mk.vertex_group = "sl_visible"
    sc.render.engine = "BLENDER_EEVEE_NEXT"
    sc.render.resolution_x, sc.render.resolution_y = 1200, 1200
    w = bpy.data.worlds.new("w"); w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (0.2, 0.22, 0.26, 1)
    w.node_tree.nodes["Background"].inputs[1].default_value = 0.5
    sc.world = w
    for loc, e in (((3, -4, 4), 900), ((-4, -2, 3), 300), ((0, 5, 4), 500)):
        ld = bpy.data.lights.new("l", "AREA"); ld.energy = e; ld.size = 3
        lo = bpy.data.objects.new("l", ld); sc.collection.objects.link(lo); lo.location = loc
        lo.rotation_euler = (Vector((0, 0, 1)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    for mt in M.values():
        mt.use_nodes = True
        nt = mt.node_tree
        bsdf = nt.nodes.get("Principled BSDF")
        tex = nt.nodes.new("ShaderNodeTexImage"); tex.image = bpy.data.images.load(mt["sl_images"][0])
        nm_tex = nt.nodes.new("ShaderNodeTexImage"); nm_tex.image = bpy.data.images.load(mt["sl_images"][1])
        nm_tex.image.colorspace_settings.name = "Non-Color"
        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nt.links.new(tex.outputs[0], bsdf.inputs["Base Color"])
        nt.links.new(nm_tex.outputs[0], nmap.inputs["Color"])
        nt.links.new(nmap.outputs[0], bsdf.inputs["Normal"])
        bsdf.inputs["Roughness"].default_value = mt["sl_rough"]
        bsdf.inputs["Metallic"].default_value = mt["sl_metal"]
    cd = bpy.data.cameras.new("c"); cd.lens = 70
    cam = bpy.data.objects.new("c", cd); sc.collection.objects.link(cam); sc.camera = cam
    hz = HGT
    for i, ang in enumerate((0, 150)):
        a = math.radians(ang)
        cam.location = (6.0 * math.sin(a), -6.0 * math.cos(a), ZMIN + hz * 0.55)
        cam.rotation_euler = (Vector((0, 0, ZMIN + hz * 0.52)) - cam.location).to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = JOB["preview"] + f"_{i}.png"
        bpy.ops.render.render(write_still=True)
    cam.location = (0, -1.4, ZMIN + hz * 0.93)
    cam.rotation_euler = (Vector((0, 0, ZMIN + hz * 0.92)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    sc.render.filepath = JOB["preview"] + "_2.png"
    bpy.ops.render.render(write_still=True)
