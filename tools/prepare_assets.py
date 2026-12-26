import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Quaternion, Vector

LINDA_PARENT_MAP = {
    "00_linda_bone": None,
    "00_linda_pinggul": "00_linda_bone",
    "00_linda_perut": "00_linda_pinggul",
    "00_linda_dada": "00_linda_perut",
    "00_linda_dada_kanan": "00_linda_dada",
    "00_linda_dada_kiri": "00_linda_dada",
    "00_linda_leher": "00_linda_dada",
    "00_linda_kepala": "00_linda_leher",
    "00_linda_pangkal_rahang": "00_linda_kepala",
    "00_linda_rahang": "00_linda_pangkal_rahang",
    "00_linda_rambut_depan": "00_linda_kepala",
    "00_linda_Rambut_kiri1": "00_linda_kepala",
    "00_linda_rambut_kiri2": "00_linda_Rambut_kiri1",
    "00_linda_kuncir1": "00_linda_kepala",
    "00_linda_kuncir2": "00_linda_kuncir1",
    "00_linda_tas1": "00_linda_dada",
    "00_linda_tas2": "00_linda_tas1",
    "00_linda_tas3": "00_linda_tas2",
}
for _b in ("alis", "kedip", "pipi", "mulut"):
    for _s in ("kanan", "kiri"):
        LINDA_PARENT_MAP[f"00_linda_{_b}_{_s}"] = "00_linda_kepala"
LINDA_PARENT_MAP["00_linda_bibir_atas"] = "00_linda_kepala"
for _i in range(1, 5):
    _p = "00_linda_kepala" if _i == 1 else f"00_linda_rambut_kanan{_i - 1}"
    LINDA_PARENT_MAP[f"00_linda_rambut_kanan{_i}"] = _p
for _s in ("kiri", "kanan"):
    LINDA_PARENT_MAP.update({
        f"00_linda_paha_{_s}": "00_linda_pinggul",
        f"00_linda_betis_{_s}": f"00_linda_paha_{_s}",
        f"00_linda_kaki_{_s}": f"00_linda_betis_{_s}",
        f"00_linda_tumit_{_s}": f"00_linda_kaki_{_s}",
        f"00_linda_bahu_{_s}": "00_linda_dada",
        f"00_linda_bisep_{_s}": f"00_linda_bahu_{_s}",
        f"00_linda_bisep_{_s}_twist": f"00_linda_bisep_{_s}",
        f"00_linda_trisep_{_s}": f"00_linda_bisep_{_s}",
        f"00_linda_tangan_{_s}_twist": f"00_linda_trisep_{_s}",
        f"00_linda_tangan_{_s}": f"00_linda_trisep_{_s}",
    })
    for _f in ("jempol", "telunjuk", "jari_tengah", "jari_manis", "kelingking"):
        LINDA_PARENT_MAP[f"00_linda_{_f}_{_s}1"] = f"00_linda_tangan_{_s}"
        LINDA_PARENT_MAP[f"00_linda_{_f}_{_s}2"] = f"00_linda_{_f}_{_s}1"
        LINDA_PARENT_MAP[f"00_linda_{_f}_{_s}3"] = f"00_linda_{_f}_{_s}2"

LINDA_KEEP_RENAME = {
    "00_linda_kostum_seragam_mesh": "Linda_Body",
    "00_linda_wajah_mesh": "Linda_Face",
    "00_linda_rambut_mesh": "Linda_Hair",
    "00_linda_mata_kanan_mesh": "Linda_Eye_R",
    "00_linda_mata_kiri_mesh": "Linda_Eye_L",
    "00_linda_gigi_atas_mesh": "Linda_Teeth_Upper",
    "00_linda_gigi_bawah_mesh": "Linda_Teeth_Lower",
    "00_linda_tas_mesh": "Linda_Tas_Equipped",
}
PRIMARY_TAIL_CHILD = {
    "00_linda_bone": "00_linda_pinggul",
    "00_linda_pinggul": "00_linda_perut",
    "00_linda_perut": "00_linda_dada",
    "00_linda_dada": "00_linda_leher",
    "00_linda_leher": "00_linda_kepala",
    "00_linda_pangkal_rahang": "00_linda_rahang",
    "00_linda_tas1": "00_linda_tas2",
    "00_linda_tas2": "00_linda_tas3",
    "00_linda_rambut_kanan1": "00_linda_rambut_kanan2",
    "00_linda_rambut_kanan2": "00_linda_rambut_kanan3",
    "00_linda_rambut_kanan3": "00_linda_rambut_kanan4",
    "00_linda_Rambut_kiri1": "00_linda_rambut_kiri2",
    "00_linda_kuncir1": "00_linda_kuncir2",
}
for _s in ("kiri", "kanan"):
    PRIMARY_TAIL_CHILD[f"00_linda_paha_{_s}"] = f"00_linda_betis_{_s}"
    PRIMARY_TAIL_CHILD[f"00_linda_betis_{_s}"] = f"00_linda_kaki_{_s}"
    PRIMARY_TAIL_CHILD[f"00_linda_kaki_{_s}"] = f"00_linda_tumit_{_s}"
    PRIMARY_TAIL_CHILD[f"00_linda_bahu_{_s}"] = f"00_linda_bisep_{_s}"
    PRIMARY_TAIL_CHILD[f"00_linda_bisep_{_s}"] = f"00_linda_trisep_{_s}"
    PRIMARY_TAIL_CHILD[f"00_linda_trisep_{_s}"] = f"00_linda_tangan_{_s}"
    for _f in ("jempol", "telunjuk", "jari_tengah", "jari_manis", "kelingking"):
        PRIMARY_TAIL_CHILD[f"00_linda_{_f}_{_s}1"] = f"00_linda_{_f}_{_s}2"
        PRIMARY_TAIL_CHILD[f"00_linda_{_f}_{_s}2"] = f"00_linda_{_f}_{_s}3"


def filter_gltf_kwargs(desired: dict) -> dict:
    valid = set(bpy.ops.export_scene.gltf.get_rna_type().properties.keys())
    return {k: v for k, v in desired.items() if k in valid}


def world_bbox_blender(obj):
    corners = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    mn = Vector((min(v.x for v in corners), min(v.y for v in corners), min(v.z for v in corners)))
    mx = Vector((max(v.x for v in corners), max(v.y for v in corners), max(v.z for v in corners)))
    return mn, mx


def bbox_b2g(mn: Vector, mx: Vector):
    gmin = [round(mn.x, 4), round(mn.z, 4), round(-mx.y, 4)]
    gmax = [round(mx.x, 4), round(mx.z, 4), round(-mn.y, 4)]
    return gmin, gmax


def find_principled_bsdf(mat):
    if not mat or not getattr(mat, "use_nodes", False) or not mat.node_tree:
        return None
    for n in mat.node_tree.nodes:
        if n.type == "BSDF_PRINCIPLED":
            return n
    return None


def force_opaque(mat, double_sided: bool = False):
    bsdf = find_principled_bsdf(mat)
    if bsdf and (alpha_in := bsdf.inputs.get("Alpha")):
        for lk in list(alpha_in.links):
            mat.node_tree.links.remove(lk)
        alpha_in.default_value = 1.0
    mat.use_backface_culling = not double_sided
    if hasattr(mat, "blend_method"):
        try:
            mat.blend_method = "OPAQUE"
        except Exception:
            pass
def wrap_alpha_mask(mat, cutoff: float):
    bsdf = find_principled_bsdf(mat)
    if not bsdf or not (alpha_in := bsdf.inputs.get("Alpha")):
        return "no_bsdf_or_alpha"
    nt = mat.node_tree
    if alpha_in.is_linked:
        src = alpha_in.links[0].from_socket
        if src.node.type == "MATH" and src.node.operation == "GREATER_THAN":
            src.node.inputs[1].default_value = cutoff
            mat.use_backface_culling = False
            return f"updated_mask({cutoff})"
        nt.links.remove(alpha_in.links[0])
        m = nt.nodes.new("ShaderNodeMath")
        m.operation, m.inputs[1].default_value = "GREATER_THAN", cutoff
        nt.links.new(src, m.inputs[0])
        nt.links.new(m.outputs[0], alpha_in)
        res = f"wrapped_mask({src.node.name}->{cutoff})"
    else:
        bc_in = bsdf.inputs.get("Base Color")
        if not (bc_in and bc_in.is_linked and bc_in.links[0].from_node.type == "TEX_IMAGE"):
            return "unlinked_no_tex"
        tex = bc_in.links[0].from_node
        m = nt.nodes.new("ShaderNodeMath")
        m.operation, m.inputs[1].default_value = "GREATER_THAN", cutoff
        nt.links.new(tex.outputs["Alpha"], m.inputs[0])
        nt.links.new(m.outputs[0], alpha_in)
        res = f"linked_bc_alpha({cutoff})"
    mat.use_backface_culling = False
    if hasattr(mat, "blend_method"):
        try:
            mat.blend_method = "CLIP"
        except Exception:
            pass
    return res


def downscale_image_safe(img, max_dim: int, tmp_dir: Path) -> str:
    from PIL import Image
    w, h = img.size[0], img.size[1]
    if w <= 0 or h <= 0 or max(w, h) <= max_dim:
        return f"{img.name}: keep {w}x{h}"
    src = Path(bpy.path.abspath(img.filepath)) if img.filepath else None
    if not src or not src.is_file():
        return f"{img.name}: skip missing"
    sc = max_dim / float(max(w, h))
    nw, nh = max(4, int(round(w * sc))), max(4, int(round(h * sc)))
    cs = img.colorspace_settings.name
    tmp_dir.mkdir(parents=True, exist_ok=True)
    fn = img.name.replace("/", "_").replace("\\", "_")
    out_p = tmp_dir / (fn if fn.lower().endswith(".png") else fn + ".png")
    resamp = getattr(Image, "Resampling", Image).LANCZOS
    with Image.open(src) as pim:
        pim.resize((nw, nh), resamp).save(out_p, "PNG")
    img.filepath_raw = img.filepath = str(out_p)
    img.reload()
    img.colorspace_settings.name = cs
    img.pack()
    return f"{img.name}: {w}x{h}->{nw}x{nh}"



def png_has_alpha_stats(img) -> str:
    try:
        if img.channels < 4 or img.size[0] == 0:
            return f"ch={img.channels}"
        al = list(img.pixels[:])[3::4]
        return f"ch={img.channels}, amin={min(al):.3f}, amax={max(al):.3f}"
    except Exception as e:
        return f"err={e}"
def export_static_pickup(src_obj, out_glb: Path, log: list) -> dict:
    dup = src_obj.copy()
    dup.data = src_obj.data.copy()
    dup.name = out_glb.stem
    bpy.context.scene.collection.objects.link(dup)
    for md in list(dup.modifiers):
        dup.modifiers.remove(md)
    dup.vertex_groups.clear()
    bpy.ops.object.select_all(action="DESELECT")
    dup.select_set(True)
    bpy.context.view_layer.objects.active = dup
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    mn, mx = world_bbox_blender(dup)
    off = Vector((-(mn.x + mx.x) * 0.5, -(mn.y + mx.y) * 0.5, -mn.z))
    for v in dup.data.vertices:
        v.co += off
    dup.data.update()
    gmin, gmax = bbox_b2g(*world_bbox_blender(dup))
    dims = [round(gmax[i] - gmin[i], 4) for i in range(3)]
    kw = filter_gltf_kwargs({
        "filepath": str(out_glb), "export_format": "GLB", "use_selection": True,
        "export_yup": True, "export_apply": True, "export_texcoords": True,
        "export_normals": True, "export_materials": "EXPORT", "export_animations": False,
    })
    bpy.ops.export_scene.gltf(**kw)
    log.append(f"  Pickup {out_glb.name}: {out_glb.stat().st_size // 1024} KB, dims={dims}")
    md_data = dup.data
    bpy.data.objects.remove(dup, do_unlink=True)
    bpy.data.meshes.remove(md_data, do_unlink=True)
    return {"file": out_glb.name, "dims_gltf": dims, "bbox_gltf": {"min": gmin, "max": gmax}}


def collect_vg_stats(objs: list) -> dict:
    stats = {}
    for obj in objs:
        vg_names = {vg.index: vg.name for vg in obj.vertex_groups}
        for v in obj.data.vertices:
            co = obj.matrix_world @ v.co
            for g in v.groups:
                nm = vg_names.get(g.group)
                if not nm or g.weight <= 1e-5:
                    continue
                st = stats.setdefault(nm, {"sum": 0.0, "wpos": Vector((0, 0, 0)), "verts": {}, "count": 0})
                w = float(g.weight)
                st["sum"] += w
                st["wpos"] += co * w
                st["count"] += 1
                st["verts"][(obj.name, v.index)] = (w, co)
    return {
        k: {"sum": s["sum"], "count": s["count"], "verts": s["verts"], "centroid": s["wpos"] / s["sum"]}
        for k, s in stats.items() if s["sum"] > 0
    }


def overlap_centroid(vg_stats: dict, a: str, b: str):
    sa, sb = vg_stats.get(a), vg_stats.get(b)
    if not sa or not sb:
        return None, 0
    common = sa["verts"].keys() & sb["verts"].keys()
    if not common:
        return None, 0
    ws = sum(min(sa["verts"][k][0], sb["verts"][k][0]) for k in common)
    if ws <= 1e-6:
        return None, 0
    pt = sum((sa["verts"][k][1] * min(sa["verts"][k][0], sb["verts"][k][0]) for k in common), Vector((0, 0, 0)))
    return pt / ws, len(common)
def add_rigid_vg(obj, bone_name: str):
    obj.vertex_groups.clear()
    vg = obj.vertex_groups.new(name=bone_name)
    idx = list(range(len(obj.data.vertices)))
    if idx:
        vg.add(idx, 1.0, "REPLACE")


def set_bone_world_deltas(arm_obj, rest_rots: dict, deltas: dict, locs: dict = None):
    locs = locs or {}
    applied = {}
    for b in arm_obj.data.bones:
        pb = arm_obj.pose.bones[b.name]
        pb.rotation_mode = "QUATERNION"
        rq = rest_rots[b.name]
        qp = applied.get(b.parent.name if b.parent else None, Quaternion((1, 0, 0, 0)))
        qd = deltas.get(b.name, qp)
        pb.rotation_quaternion = (rq.inverted() @ (qp.inverted() @ qd) @ rq).normalized()
        pb.location = ((qp @ rq).inverted().to_matrix() @ Vector(locs[b.name])) if b.name in locs else Vector((0, 0, 0))
        applied[b.name] = qd


def qx(a: float) -> Quaternion:
    return Quaternion((1.0, 0.0, 0.0), a)


def qy(a: float) -> Quaternion:
    return Quaternion((0.0, 1.0, 0.0), a)


def qz(a: float) -> Quaternion:
    return Quaternion((0.0, 0.0, 1.0), a)


def make_pose_action(arm_obj, rest_rots: dict, name: str, nframes: int, eval_fn) -> dict:
    act = bpy.data.actions.new(name=name)
    ad = arm_obj.animation_data
    ad.action = act
    for f in range(1, nframes + 1):
        t = (f - 1) / float(max(1, nframes - 1))
        deltas, locs = eval_fn(t)
        set_bone_world_deltas(arm_obj, rest_rots, deltas, locs)
        for pb in arm_obj.pose.bones:
            if pb.name in deltas or pb.name in locs:
                pb.keyframe_insert(data_path="rotation_quaternion", frame=f)
            if pb.name in locs:
                pb.keyframe_insert(data_path="location", frame=f)
    tr = ad.nla_tracks.new()
    tr.name, tr.mute = name, False
    st = tr.strips.new(name=name, start=1, action=act)
    st.name, st.blend_type = name, "REPLACE"
    ad.action = None
    return {"name": name, "frames": nframes, "duration_sec": round((nframes - 1) / 24.0, 3)}


def build_base_arms(dl: float = 1.24, dr: float = -1.24, ef: float = 0.22) -> dict:
    ql, qr = qy(dl), qy(dr)
    tl, tr = qx(-ef) @ ql, qx(-ef) @ qr
    return {
        "00_linda_bisep_kiri": ql, "00_linda_bisep_kiri_twist": ql,
        "00_linda_trisep_kiri": tl, "00_linda_tangan_kiri_twist": tl, "00_linda_tangan_kiri": tl,
        "00_linda_bisep_kanan": qr, "00_linda_bisep_kanan_twist": qr,
        "00_linda_trisep_kanan": tr, "00_linda_tangan_kanan_twist": tr, "00_linda_tangan_kanan": tr,
    }
def propagate_idle_fingers(d: dict):
    for side, sgn in (("kiri", 1.0), ("kanan", -1.0)):
        hq = d.get(f"00_linda_tangan_{side}", Quaternion((1, 0, 0, 0)))
        for fg, c in (("jempol", 0.16), ("telunjuk", 0.20), ("jari_tengah", 0.26), ("jari_manis", 0.30), ("kelingking", 0.34)):
            q1 = qy(sgn * c * 0.5) @ hq
            q2 = qy(sgn * c * 0.8) @ q1
            q3 = qy(sgn * c * 0.6) @ q2
            d[f"00_linda_{fg}_{side}1"], d[f"00_linda_{fg}_{side}2"], d[f"00_linda_{fg}_{side}3"] = q1, q2, q3


def make_linda_anims(arm_obj, rest_rots: dict) -> list:
    def eval_idle(t: float):
        ph = t * 2.0 * math.pi
        d = build_base_arms(1.24, -1.24, 0.22)
        br, sw = math.sin(ph) * 0.018, math.sin(ph * 0.5) * 0.012
        d["00_linda_perut"] = qx(br * 0.4) @ qy(sw * 0.5)
        d["00_linda_dada"] = qx(br) @ qy(sw)
        d["00_linda_leher"] = qx(-br * 0.3) @ qz(math.sin(ph) * 0.025)
        d["00_linda_kepala"] = qx(math.sin(ph - 0.4) * 0.02) @ qz(math.sin(ph * 0.5) * 0.04)
        hs = math.sin(ph - 0.8) * 0.035
        d["00_linda_kuncir1"] = qx(hs) @ qy(sw * 0.8)
        d["00_linda_kuncir2"] = qx(hs * 1.4) @ qy(sw * 1.2)
        d["00_linda_rambut_kanan2"], d["00_linda_rambut_kiri2"] = qy(hs * 0.4), qy(-hs * 0.4)
        d["00_linda_tas1"] = qx(br * 0.5) @ qy(sw * 0.7)
        d["00_linda_tas2"] = qx(br * 0.8) @ qy(sw)
        locs = {"00_linda_pinggul": (0.0, 0.0, math.sin(ph) * 0.006)}
        blink = max(0.0, 1.0 - abs(t - 0.82) / 0.06)
        if blink > 0.01:
            locs["00_linda_kedip_kiri"] = locs["00_linda_kedip_kanan"] = (0.0, 0.0, -0.011 * blink)
        propagate_idle_fingers(d)
        return d, locs

    def eval_walk(t: float):
        ph = t * 2.0 * math.pi
        s, c = math.sin(ph), math.cos(ph)
        d = build_base_arms(1.26, -1.26, 0.28)
        hy = s * 0.07
        d["00_linda_pinggul"] = qz(hy) @ qy(c * 0.025)
        d["00_linda_perut"] = qx(0.03) @ qz(-hy * 0.5)
        d["00_linda_dada"] = qx(0.04) @ qz(-hy * 1.1)
        d["00_linda_leher"] = qz(hy * 0.4)
        d["00_linda_kepala"] = qx(-0.02 + math.sin(ph * 2.0) * 0.012) @ qz(hy * 0.2)
        tl, tr = -s * 0.42, s * 0.42
        kl = max(0.0, -c) * 0.62 + max(0.0, s) * 0.08
        kr = max(0.0, c) * 0.62 + max(0.0, -s) * 0.08
        d["00_linda_paha_kiri"], d["00_linda_paha_kanan"] = qx(tl), qx(tr)
        d["00_linda_betis_kiri"] = qx(kl) @ d["00_linda_paha_kiri"]
        d["00_linda_betis_kanan"] = qx(kr) @ d["00_linda_paha_kanan"]
        d["00_linda_kaki_kiri"] = qx(-tl * 0.45 - kl * 0.4) @ d["00_linda_betis_kiri"]
        d["00_linda_kaki_kanan"] = qx(-tr * 0.45 - kr * 0.4) @ d["00_linda_betis_kanan"]
        d["00_linda_bisep_kiri"] = qx(s * 0.30) @ d["00_linda_bisep_kiri"]
        d["00_linda_trisep_kiri"] = d["00_linda_tangan_kiri"] = qx(s * 0.30 - 0.14) @ d["00_linda_trisep_kiri"]
        d["00_linda_bisep_kanan"] = qx(-s * 0.30) @ d["00_linda_bisep_kanan"]
        d["00_linda_trisep_kanan"] = d["00_linda_tangan_kanan"] = qx(-s * 0.30 - 0.14) @ d["00_linda_trisep_kanan"]
        d["00_linda_kuncir1"] = qx(0.08 + math.sin(ph * 2.0 - 0.7) * 0.08)
        d["00_linda_kuncir2"] = qx(0.10 + math.sin(ph * 2.0 - 1.2) * 0.12)
        d["00_linda_tas1"] = qx(0.03 + s * 0.06) @ qy(c * 0.05)
        d["00_linda_tas2"] = qx(0.05 + s * 0.09) @ qy(c * 0.07)
        propagate_idle_fingers(d)
        return d, {"00_linda_pinggul": (0.0, 0.0, -abs(s) * 0.028 + 0.014)}
    def eval_run(t: float):
        ph = t * 2.0 * math.pi
        s, c = math.sin(ph), math.cos(ph)
        d = build_base_arms(1.18, -1.18, 0.92)
        hy = s * 0.12
        d["00_linda_pinggul"] = qx(0.12) @ qz(hy)
        d["00_linda_perut"] = qx(0.18) @ qz(-hy * 0.6)
        d["00_linda_dada"] = qx(0.22) @ qz(-hy * 1.2)
        d["00_linda_leher"] = qx(0.08) @ qz(hy * 0.4)
        d["00_linda_kepala"] = qx(-0.08) @ qz(hy * 0.2)
        tl, tr = -s * 0.74, s * 0.74
        kl = max(0.0, -c) * 1.15 + max(0.0, s) * 0.18
        kr = max(0.0, c) * 1.15 + max(0.0, -s) * 0.18
        d["00_linda_paha_kiri"], d["00_linda_paha_kanan"] = qx(tl), qx(tr)
        d["00_linda_betis_kiri"] = qx(kl) @ d["00_linda_paha_kiri"]
        d["00_linda_betis_kanan"] = qx(kr) @ d["00_linda_paha_kanan"]
        d["00_linda_kaki_kiri"] = qx(-tl * 0.35 - kl * 0.35) @ d["00_linda_betis_kiri"]
        d["00_linda_kaki_kanan"] = qx(-tr * 0.35 - kr * 0.35) @ d["00_linda_betis_kanan"]
        d["00_linda_bisep_kiri"] = qx(s * 0.62) @ d["00_linda_bisep_kiri"]
        d["00_linda_trisep_kiri"] = d["00_linda_tangan_kiri"] = qx(s * 0.62 - 0.35) @ d["00_linda_trisep_kiri"]
        d["00_linda_bisep_kanan"] = qx(-s * 0.62) @ d["00_linda_bisep_kanan"]
        d["00_linda_trisep_kanan"] = d["00_linda_tangan_kanan"] = qx(-s * 0.62 - 0.35) @ d["00_linda_trisep_kanan"]
        d["00_linda_kuncir1"] = qx(0.32 + math.sin(ph * 2.0 - 0.6) * 0.14)
        d["00_linda_kuncir2"] = qx(0.42 + math.sin(ph * 2.0 - 1.1) * 0.18)
        d["00_linda_tas1"] = qx(0.14 + s * 0.12) @ qy(c * 0.08)
        d["00_linda_tas2"] = qx(0.22 + s * 0.16) @ qy(c * 0.12)
        propagate_idle_fingers(d)
        return d, {"00_linda_pinggul": (0.0, 0.0, abs(s) * 0.055 - 0.025)}

    def eval_interact(t: float):
        def sm(a, b, x):
            u = max(0.0, min(1.0, (x - a) / max(1e-5, b - a)))
            return u * u * (3.0 - 2.0 * u)
        rc = sm(0.0, 0.38, t) * (1.0 - sm(0.48, 0.85, t))
        eq = sm(0.38, 0.65, t) * (1.0 - sm(0.75, 1.0, t))
        d = build_base_arms(1.24, -1.24, 0.22)
        ln = 0.28 * rc + 0.06 * eq
        d["00_linda_pinggul"] = qx(ln * 0.25) @ qz(-0.18 * rc)
        d["00_linda_perut"] = qx(ln * 0.55) @ qz(-0.12 * rc)
        d["00_linda_dada"] = qx(ln) @ qz(-0.15 * rc + 0.10 * eq)
        d["00_linda_kepala"] = qx(0.22 * rc + 0.15 * eq)
        d["00_linda_paha_kiri"], d["00_linda_paha_kanan"] = qx(-0.18 * rc), qx(-0.10 * rc)
        d["00_linda_betis_kiri"] = qx(0.32 * rc) @ d["00_linda_paha_kiri"]
        d["00_linda_betis_kanan"] = qx(0.22 * rc) @ d["00_linda_paha_kanan"]
        d["00_linda_bisep_kanan"] = qx(-1.05 * rc - 0.65 * eq) @ qy(0.18 * eq) @ d["00_linda_bisep_kanan"]
        d["00_linda_trisep_kanan"] = d["00_linda_tangan_kanan"] = qx(-0.20 * rc - 0.85 * eq) @ d["00_linda_bisep_kanan"]
        d["00_linda_bisep_kiri"] = qx(-0.70 * eq) @ qy(-0.20 * eq) @ d["00_linda_bisep_kiri"]
        d["00_linda_trisep_kiri"] = d["00_linda_tangan_kiri"] = qx(-0.90 * eq) @ d["00_linda_bisep_kiri"]
        propagate_idle_fingers(d)
        return d, {"00_linda_pinggul": (0.0, 0.0, -0.07 * rc)}

    anims = [
        make_pose_action(arm_obj, rest_rots, "Idle", 58, eval_idle),
        make_pose_action(arm_obj, rest_rots, "Walk", 25, eval_walk),
        make_pose_action(arm_obj, rest_rots, "Run", 17, eval_run),
        make_pose_action(arm_obj, rest_rots, "Interact", 34, eval_interact),
    ]
    for pb in arm_obj.pose.bones:
        pb.rotation_quaternion, pb.location = (1, 0, 0, 0), (0, 0, 0)
    return anims
def build_linda_armature(kept_objs: list, log: list):
    vg_stats = collect_vg_stats([o for o in kept_objs if o.vertex_groups])
    log.append(f"  Active VGroups: {len(vg_stats)} / {len(LINDA_PARENT_MAP)}")
    zero = [b for b in LINDA_PARENT_MAP if b not in vg_stats]
    if zero:
        log.append(f"  [WARN] Empty VGroups: {zero}")
    heads = {}
    for bn, pn in LINDA_PARENT_MAP.items():
        if bn == "00_linda_bone":
            heads[bn] = Vector((0.0, 0.0, 0.0))
        elif bn == "00_linda_pinggul":
            heads[bn] = vg_stats[bn]["centroid"].copy() if bn in vg_stats else Vector((0.0, 0.0, 0.90))
        else:
            pos, cnt = overlap_centroid(vg_stats, pn, bn) if pn and pn != "00_linda_bone" else (None, 0)
            if pos is not None and cnt >= 2:
                heads[bn] = pos
            elif bn in vg_stats:
                heads[bn] = vg_stats[bn]["centroid"].copy()
            else:
                heads[bn] = heads.get(pn, Vector((0.0, 0.0, 1.0))) + Vector((0.0, 0.0, 0.03))
    face_obj = bpy.data.objects.get("Linda_Face")
    head_top_z = world_bbox_blender(face_obj)[1].z if face_obj else 1.745
    arm_data = bpy.data.armatures.new("Linda_Armature_Data")
    arm_obj = bpy.data.objects.new("Linda_Armature", arm_data)
    bpy.context.scene.collection.objects.link(arm_obj)
    bpy.ops.object.select_all(action="DESELECT")
    arm_obj.select_set(True)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")
    eb = {bn: arm_data.edit_bones.new(bn) for bn in LINDA_PARENT_MAP}
    for bn, pn in LINDA_PARENT_MAP.items():
        eb[bn].head, eb[bn].use_connect = heads[bn].copy(), False
        if pn:
            eb[bn].parent = eb[pn]
        tc = PRIMARY_TAIL_CHILD.get(bn)
        if bn == "00_linda_bone":
            eb[bn].tail = Vector((0.0, 0.0, 0.14))
        elif bn == "00_linda_kepala":
            eb[bn].tail = Vector((eb[bn].head.x, eb[bn].head.y, max(eb[bn].head.z + 0.12, head_top_z)))
        elif tc and tc in heads:
            eb[bn].tail = heads[tc].copy()
        else:
            ph = heads.get(pn) if pn else None
            dv = (eb[bn].head - ph).normalized() if (ph is not None and (eb[bn].head - ph).length > 1e-4) else Vector((0, 0, 1))
            ml = 0.02 if any(k in bn for k in ("alis", "kedip", "pipi", "bibir", "mulut", "rahang")) else 0.045
            eb[bn].tail = eb[bn].head + dv * ml
        if (eb[bn].tail - eb[bn].head).length < 0.015:
            eb[bn].tail = eb[bn].head + Vector((0.0, 0.0, 0.025))
        if eb[bn].length > 1e-5:
            eb[bn].align_roll(Vector((0, -1, 0)) if abs(eb[bn].z_axis.y) < 0.99 else Vector((1, 0, 0)))
    bpy.ops.object.mode_set(mode="OBJECT")
    for en, tb in (("Linda_Eye_R", "00_linda_kepala"), ("Linda_Eye_L", "00_linda_kepala"), ("Linda_Teeth_Upper", "00_linda_kepala"), ("Linda_Teeth_Lower", "00_linda_rahang")):
        if eo := bpy.data.objects.get(en):
            add_rigid_vg(eo, tb)
    for o in kept_objs:
        mw = o.matrix_world.copy()
        o.parent, o.matrix_world = arm_obj, mw
        o.modifiers.new(name="Armature", type="ARMATURE").object = arm_obj
    return arm_obj, head_top_z
def process_linda(blend_path: Path, built_dir: Path, log: list) -> dict:
    log.append("=== 1. PROCESS LINDA ===")
    bpy.ops.wm.open_mainfile(filepath=str(blend_path), load_ui=False, use_scripts=False)
    bpy.context.scene.render.fps = 24
    pickup_meta = {}
    if hp := bpy.data.objects.get("00_linda_hp_mesh"):
        pickup_meta["hp"] = export_static_pickup(hp, built_dir / "pickup_hp.glb", log)
    if tas := bpy.data.objects.get("00_linda_tas_mesh"):
        pickup_meta["tas"] = export_static_pickup(tas, built_dir / "pickup_tas.glb", log)
    for o in list(bpy.data.objects):
        if o.name not in LINDA_KEEP_RENAME:
            bpy.data.objects.remove(o, do_unlink=True)
    kept = []
    for old_n, new_n in LINDA_KEEP_RENAME.items():
        if o := bpy.data.objects.get(old_n):
            o.name, o.data.name = new_n, new_n + "_Mesh"
            for md in list(o.modifiers):
                o.modifiers.remove(md)
            kept.append(o)
    bpy.ops.object.select_all(action="DESELECT")
    for o in kept:
        o.select_set(True)
    bpy.context.view_layer.objects.active = kept[0]
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    for rn in ("00_linda_3rd_rambut_a.png", "00_linda_3rd_rambut_rgb.png"):
        if rim := bpy.data.images.get(rn):
            log.append(f"  Img {rn}: {list(rim.size)}, {png_has_alpha_stats(rim)}")
    for mat in bpy.data.materials:
        if mat.name == "00_linda_3rd_rambut_a":
            log.append(f"  Mat {mat.name}: MASK ({wrap_alpha_mask(mat, 0.35)})")
        else:
            force_opaque(mat, double_sided=(mat.name == "00_linda_3rd_kostum_seragam_a"))
    tmp_dir = Path("/tmp/linda_tex_scaled")
    for im in bpy.data.images:
        if im.source == "FILE" and im.size[0] > 0:
            if im.name == "19_mata_n.png":
                log.append("  Tex " + downscale_image_safe(im, 256, tmp_dir))
            elif im.name.endswith("_n.png") and max(im.size[0], im.size[1]) > 512:
                log.append("  Tex " + downscale_image_safe(im, 512, tmp_dir))
    arm_obj, head_top_z = build_linda_armature(kept, log)
    for jn in ("00_linda_pinggul", "00_linda_dada", "00_linda_kepala", "00_linda_bahu_kiri", "00_linda_paha_kiri", "00_linda_tas1"):
        if jn in arm_obj.data.bones:
            h = arm_obj.data.bones[jn].head_local
            log.append(f"  Joint {jn}: ({h.x:.3f},{h.y:.3f},{h.z:.3f})")
    rest_rots = {b.name: b.matrix_local.to_quaternion().normalized() for b in arm_obj.data.bones}
    arm_obj.animation_data_create()
    anims = make_linda_anims(arm_obj, rest_rots)
    bpy.ops.object.select_all(action="DESELECT")
    arm_obj.select_set(True)
    for o in kept:
        o.select_set(True)
    bpy.context.view_layer.objects.active = arm_obj
    out_glb = built_dir / "linda_seragam.glb"
    kw = filter_gltf_kwargs({
        "filepath": str(out_glb), "export_format": "GLB", "use_selection": True, "export_yup": True,
        "export_apply": False, "export_texcoords": True, "export_normals": True, "export_skins": True,
        "export_all_influences": False, "export_materials": "EXPORT", "export_animations": True,
        "export_animation_mode": "NLA_TRACKS", "export_nla_strips": True, "export_def_bones": False, "export_force_sampling": True,
    })
    bpy.ops.export_scene.gltf(**kw)
    log.append(f"  Exported {out_glb.name}: {out_glb.stat().st_size / (1024 * 1024):.2f} MB")
    return {
        "file": out_glb.name, "height_m": round(head_top_z, 4), "facing_gltf": "+Z",
        "bone_count": len(LINDA_PARENT_MAP), "parent_map": LINDA_PARENT_MAP, "meshes": sorted(o.name for o in kept),
        "optional_equipped_mesh": "Linda_Tas_Equipped", "hand_socket_bone": "00_linda_tangan_kanan",
        "head_bone": "00_linda_kepala", "jaw_bone": "00_linda_rahang", "eyelid_bones": ["00_linda_kedip_kiri", "00_linda_kedip_kanan"],
        "animations": anims, "pickups": pickup_meta,
    }
def merge_category(objs: list, merged_name: str, log: list) -> int:
    el = [o for o in objs if len(o.data.color_attributes) <= 1 and o.matrix_world.determinant() > 0.0]
    if len(el) <= 1:
        return 0
    for o in el:
        if len(o.data.uv_layers) >= 1:
            o.data.uv_layers[0].name = "UVMap"
        if len(o.data.color_attributes) == 1:
            o.data.color_attributes[0].name = "Col"
        if o.data.users > 1:
            o.data = o.data.copy()
    bpy.ops.object.select_all(action="DESELECT")
    for o in el:
        o.select_set(True)
    bpy.context.view_layer.objects.active = el[0]
    bpy.ops.object.join()
    bpy.context.view_layer.objects.active.name = merged_name
    log.append(f"  Merged {len(el)} -> {merged_name}")
    return len(el) - 1


def process_konbini(scene_glb: Path, built_dir: Path, log: list) -> dict:
    log.append("\n=== 2. PROCESS KONBINI STAGE ===")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(scene_glb))
    meshes = [o for o in bpy.data.objects if o.type == "MESH" and o.data]
    solid_pf = (
        "MOD_Building_", "MOD_Wall_", "PROP_Cooler_", "PROP_Shelf_", "PROP_Counter_",
        "PROP_KeiVan_", "PROP_Sedan_", "PROP_VendingMachine_", "PROP_PayphoneBooth_",
        "PROP_UtilityPole", "PROP_BusStop_", "PROP_ATM_", "PROP_Freezer_", "PROP_MetalRack_",
        "PROP_CopyMachine", "PROP_CoffeeStation", "PROP_MicrowaveTable", "PROP_TobaccoRack",
    )
    colliders, doors, sidewalks, tris_b = [], [], [], 0
    all_min, all_max = Vector((1e9, 1e9, 1e9)), Vector((-1e9, -1e9, -1e9))
    for o in meshes:
        o.data.calc_loop_triangles()
        tris_b += len(o.data.loop_triangles)
        cn = o.name[3:] if o.name.startswith("DS_") else o.name
        mn, mx = world_bbox_blender(o)
        all_min = Vector((min(all_min.x, mn.x), min(all_min.y, mn.y), min(all_min.z, mn.z)))
        all_max = Vector((max(all_max.x, mx.x), max(all_max.y, mx.y), max(all_max.z, mx.z)))
        gmin, gmax = bbox_b2g(mn, mx)
        if cn.startswith("MOD_Door_"):
            doors.append({"name": o.name, "min": gmin, "max": gmax})
        elif cn.startswith(("MOD_Floor_Sidewalk", "MOD_Floor_KonbiniTile")):
            sidewalks.append([round(gmin[0], 3), round(gmin[2], 3), round(gmax[0], 3), round(gmax[2], 3), round(gmax[1], 3)])
        elif any(cn.startswith(p) for p in solid_pf) and not cn.startswith(("MOD_Wall_AutoDoorFrame", "MOD_Wall_BackroomDoorway")):
            colliders.append({"name": o.name, "min": gmin, "max": gmax})
    for mat in bpy.data.materials:
        if mat.name in {"M_PineTree", "M_ChainFence"}:
            log.append(f"  Mat {mat.name}: MASK ({wrap_alpha_mask(mat, 0.5)})")
        elif mat.name in {"M_StoreGlass", "M_BoothGlass", "M_WetPuddle"}:
            mat.use_backface_culling = False
        else:
            force_opaque(mat, double_sided=False)
    buckets = {}
    for o in meshes:
        cn = o.name[3:] if o.name.startswith("DS_") else o.name
        cat = next((k for p, k in (("MOD_Floor_", "Floor"), ("MOD_Ceiling_", "Ceiling"), ("MOD_Roof_", "Roof"), ("MOD_Wall_", "Wall"), ("PROP_GuardRail_", "GuardRail")) if cn.startswith(p)), None)
        if cat:
            buckets.setdefault((cat, len(o.data.color_attributes), len(o.data.uv_layers)), []).append(o)
    saved = sum(merge_category(g, f"Merged_{k[0]}_c{k[1]}_u{k[2]}", log) for k, g in sorted(buckets.items()))
    after = [o for o in bpy.data.objects if o.type == "MESH" and o.data]
    tris_a = 0
    for o in after:
        o.data.calc_loop_triangles()
        tris_a += len(o.data.loop_triangles)
    log.append(f"  Meshes: {len(meshes)} -> {len(after)} (saved {saved}), tris: {tris_b:,} -> {tris_a:,}")
    out_glb = built_dir / "konbini_stage.glb"
    kw = filter_gltf_kwargs({
        "filepath": str(out_glb), "export_format": "GLB", "use_selection": False,
        "export_yup": True, "export_apply": False, "export_texcoords": True,
        "export_normals": True, "export_materials": "EXPORT", "export_animations": False,
    })
    bpy.ops.export_scene.gltf(**kw)
    log.append(f"  Exported {out_glb.name}: {out_glb.stat().st_size / (1024 * 1024):.2f} MB")
    def is_free(x, z, r=0.45):
        return not any(c["min"][1] <= 1.7 and c["max"][1] >= 0.05 and x + r > c["min"][0] and x - r < c["max"][0] and z + r > c["min"][2] and z - r < c["max"][2] for c in colliders)
    def floor_y(x, z):
        return next((ry for x0, z0, x1, z1, ry in sidewalks if x0 <= x <= x1 and z0 <= z <= z1), 0.0)
    spawn = next(([cx, round(floor_y(cx, cz), 3), cz] for cx, cz in ((1.0, 2.5), (0.0, 3.2), (-2.0, 3.0), (2.5, 3.5), (0.0, 5.0)) if is_free(cx, cz, 0.55)), [0.0, 0.0, 3.0])
    tas_pos = next(([round(tx, 3), round(floor_y(tx, tz), 3), round(tz, 3)] for tx, tz in ((spawn[0] + 1.5, spawn[2] - 0.8), (spawn[0] - 1.6, spawn[2] - 0.6), (spawn[0] + 2.2, spawn[2])) if is_free(tx, tz, 0.35)), [round(spawn[0] + 1.4, 3), spawn[1], round(spawn[2] - 0.8, 3)])
    hp_pos = [round(tas_pos[0] - 0.45, 3), round(tas_pos[1], 3), round(tas_pos[2] + 0.15, 3)]
    gmin_w, gmax_w = bbox_b2g(all_min, all_max)
    return {
        "file": out_glb.name, "world_bbox_gltf": {"min": gmin_w, "max": gmax_w},
        "mesh_count_before": len(meshes), "mesh_count_after": len(after), "triangles": tris_a,
        "spawn_point_gltf": spawn, "pickup_tas_pos_gltf": tas_pos, "pickup_hp_pos_gltf": hp_pos,
        "doors": doors, "colliders": colliders, "sidewalk_rects": sidewalks,
    }


def main():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    extract_root, built_dir, report_txt = Path(args[0]), Path(args[1]), Path(args[2])
    built_dir.mkdir(parents=True, exist_ok=True)
    report_txt.parent.mkdir(parents=True, exist_ok=True)
    log = [f"# Asset Prep Report (Blender {bpy.app.version_string})", ""]
    lindas, scenes = sorted(extract_root.rglob("*lnda*.blend")), sorted(extract_root.rglob("*DemoScene.glb"))
    if not lindas or not scenes:
        raise FileNotFoundError("File Linda .blend atau Konbini DemoScene.glb tidak ditemukan")
    (built_dir / "rig_manifest.json").write_text(json.dumps(process_linda(lindas[0], built_dir, log), indent=2, ensure_ascii=False), encoding="utf-8")
    (built_dir / "stage_colliders.json").write_text(json.dumps(process_konbini(scenes[0], built_dir, log), indent=2, ensure_ascii=False), encoding="utf-8")
    log.append("\n=== 3. OUTPUT FILES ===")
    for p in sorted(built_dir.iterdir()):
        log.append(f"  {p.name}: {p.stat().st_size / 1024:.1f} KB")
    report_txt.write_text("\n".join(log) + "\n", encoding="utf-8")
    print(f"Done -> {built_dir}")


if __name__ == "__main__":
    main()
