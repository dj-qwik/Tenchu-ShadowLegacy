# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Build a modern character with MPFB in Blender, fitted to a Tenchu skeleton, and write it as an
SLM4 (skinned mesh with its own images; the host renderer draws it). Phase 6 R6g,
docs/phase6/R6G_MODERN_CHARACTERS.md. Run by tools/assets/t1_modern.py:

  blender -b -P tools/assets/blender_modern.py -- <job.json>

job.json: {"rig": {"parts": [{"pivot": [x, y, z] (PS1 units, y down), "parent": k}, ...],
           "height": mm}, "fingerprint": [...], "out": "file.slm", "preview": "file.png" (optional),
           "character": {...} (macro, skin, hair, eyebrows, outfit colours; see modern_characters.json)}

Steps: MPFB human (body, skin, eyes, eyebrows, hair) with its "game_engine" rig -> procedural outfit
from the body's own surface (gi, trousers, sleeves, mask, tabi; generated cloth and chain-mail
images with normal maps) -> the rig fitted onto the game's joint pivots (uniform scale, then each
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
arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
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


# ---------------------------------------------------------------------------------- outfit
def shell(name, keep, offset, mat, smooth=2, tile=8.0):
    """A garment from the body's own surface: the faces whose vertices all pass `keep`, pushed
    out along the normals by `offset` (m), smoothed; it keeps the body's bone weights."""
    body = human
    dup = body.copy()
    dup.data = body.data.copy()
    dup.name = name
    bpy.context.scene.collection.objects.link(dup)
    for m in list(dup.modifiers):
        if m.type == "MASK":
            dup.modifiers.remove(m)
    bm = bmesh.new()
    bm.from_mesh(dup.data)
    bm.verts.ensure_lookup_table()
    helper = {g.index for g in dup.vertex_groups if g.name in ("HelperGeometry", "JointCubes")}
    dl = bm.verts.layers.deform.active
    kill = []
    for v in bm.verts:
        helper_w = any(gi in helper for gi in v[dl].keys()) if dl else False
        if helper_w or not keep(v.index):
            kill.append(v)
    bmesh.ops.delete(bm, geom=kill, context="VERTS")
    for _ in range(smooth):
        bmesh.ops.smooth_vert(bm, verts=bm.verts, factor=0.5, use_axis_x=True, use_axis_y=True, use_axis_z=True)
    bm.normal_update()
    for v in bm.verts:
        v.co += v.normal * offset
    uvl = bm.loops.layers.uv.active
    if uvl is not None:                      # the body's UVs, tiled: cloth weave at a real scale
        for f in bm.faces:
            for lp in f.loops:
                lp[uvl].uv = lp[uvl].uv * tile
    bm.to_mesh(dup.data)
    bm.free()
    dup.data.materials.clear()
    dup.data.materials.append(mat)
    return dup


out = CH.get("outfit", {})
gi_col, mail_col = out.get("gi", [0.11, 0.11, 0.13]), out.get("mail", [0.55, 0.56, 0.6])
pants_col, mask_col = out.get("pants", gi_col), out.get("mask", [0.07, 0.07, 0.08])
m_gi = material("gi", fabric("gi", gi_col, 1), 0.85, 0.0)
m_pants = material("pants", fabric("pants", pants_col, 2), 0.85, 0.0)
m_mail = material("mail", chainmail("mail", mail_col), 0.45, 0.85)
m_mask = material("mask", fabric("mask", mask_col, 3), 0.8, 0.0)
m_tabi = material("tabi", fabric("tabi", out.get("tabi", [0.09, 0.09, 0.1]), 4), 0.8, 0.0)
co = np.array([v.co for v in human.data.vertices])
torso = bone_weight_mask(human, {"pelvis", "spine_01", "spine_02", "spine_03", "clavicle_l", "clavicle_r"})
upper = bone_weight_mask(human, {"upperarm_l", "upperarm_r"})
lower = bone_weight_mask(human, {"lowerarm_l", "lowerarm_r"})
legs = bone_weight_mask(human, {"thigh_l", "thigh_r", "calf_l", "calf_r"})
feet = bone_weight_mask(human, {"foot_l", "foot_r", "ball_l", "ball_r"})
headw = bone_weight_mask(human, {"head", "neck_01"})
zmin, zmax = co[:, 2].min(), co[:, 2].max()
hgt = zmax - zmin
nose_z = zmin + hgt * 0.915
head_y = float(np.median(co[headw > 0.6, 1])) if (headw > 0.6).any() else 0.0   # face is towards -y
shell("gi", lambda i: torso[i] + upper[i] > 0.5 or (headw[i] > 0.3 and co[i, 2] < zmin + hgt * 0.86), 0.012, m_gi)
shell("sleeves", lambda i: lower[i] > 0.5 and co[i, 2] > zmin + hgt * 0.52, 0.010, m_mail)
shell("pants", lambda i: legs[i] > 0.4 and co[i, 2] > zmin + hgt * 0.07, 0.022, m_pants, smooth=4)
shell("tabi", lambda i: feet[i] > 0.4 or (legs[i] > 0.4 and co[i, 2] <= zmin + hgt * 0.09), 0.004, m_tabi)
shell("mask", lambda i: headw[i] > 0.6 and co[i, 2] < nose_z and co[i, 1] < head_y, 0.004, m_mask, tile=4.0)

# ---------------------------------------------------------------------------------- fit
parts = JOB["rig"]["parts"]
piv = [ps1_to_bl(p["pivot"]) for p in parts]
meshes = [o for o in bpy.data.objects if o.type == "MESH"]
dg = bpy.context.evaluated_depsgraph_get()
cur_h = max((o.matrix_world @ v.co).z for o in [human] for v in o.evaluated_get(dg).to_mesh().vertices)
human.evaluated_get(dg).to_mesh_clear()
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
    if "sl_rough" in (mat or {}):
        return float(mat["sl_rough"]), float(mat["sl_metal"]), 1
    if "eye" in n and "brow" not in n and "lash" not in n:
        return 0.15, 0.0, 1
    if any(k in n for k in ("hair", "brow", "lash", "short", "long", "bob", "pony")):
        return 0.6, 0.0, 2
    return 0.55, 0.0, 1          # skin


mats, ranges = [], {}
pinv = [(-piv[k]) for k in range(len(parts))]
for ob in [o for o in bpy.data.objects if o.type == "MESH"]:
    eval_ob = ob.evaluated_get(dg)
    me = eval_ob.to_mesh()
    me.calc_loop_triangles()
    uvl = me.uv_layers.active.data if me.uv_layers.active else None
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
    MW = ob.matrix_world
    NM = MW.to_3x3().inverted().transposed()
    cn = me.corner_normals
    for tri in me.loop_triangles:
        mat = ob.material_slots[tri.material_index].material if ob.material_slots else None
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
            nx, ny, nz = nw.x, -nw.z, nw.y
            u, v = (uvl[li].uv[0], 1.0 - uvl[li].uv[1]) if uvl else (0.0, 0.0)
            js = wts[vi] + [(0, 0.0)] * (4 - len(wts[vi]))
            q = [int(round(255 * w)) for _, w in js]
            q[q.index(max(q))] += 255 - sum(q)
            buf += struct.pack("<8f4B4B", x, y, z, nx, ny, nz, u, v, *[p for p, _ in js], *q)
    eval_ob.to_mesh_clear()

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

if JOB.get("preview"):
    sc = bpy.context.scene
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
    for nm, mt in (("gi", m_gi), ("pants", m_pants), ("mail", m_mail), ("mask", m_mask), ("tabi", m_tabi)):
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
        for uvob in bpy.data.objects:
            pass
    cd = bpy.data.cameras.new("c"); cd.lens = 70
    cam = bpy.data.objects.new("c", cd); sc.collection.objects.link(cam); sc.camera = cam
    hz = JOB["rig"]["height"] * 0.001
    for i, ang in enumerate((0, 150)):
        a = math.radians(ang)
        cam.location = (6.0 * math.sin(a), -6.0 * math.cos(a), hz * 0.55)
        cam.rotation_euler = (Vector((0, 0, hz * 0.52)) - cam.location).to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = JOB["preview"] + f"_{i}.png"
        bpy.ops.render.render(write_still=True)
    cam.location = (0, -1.4, hz * 0.93)
    cam.rotation_euler = (Vector((0, 0, hz * 0.92)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    sc.render.filepath = JOB["preview"] + "_2.png"
    bpy.ops.render.render(write_still=True)
