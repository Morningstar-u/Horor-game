import json
import struct
import sys
from pathlib import Path


def png_info(data: bytes) -> dict:
    info = {"format": "unknown", "w": None, "h": None, "color_type": None, "has_alpha": False}
    if len(data) < 26 or data[:8] != b"\x89PNG\r\n\x1a\n":
        return info
    if data[12:16] == b"IHDR":
        w, h, bit_d, ctype = struct.unpack(">IIBB", data[16:26])
        has_trns = False
        pos = 8
        while pos + 8 <= len(data):
            clen = struct.unpack(">I", data[pos : pos + 4])[0]
            ctype_b = data[pos + 4 : pos + 8]
            if ctype_b == b"tRNS":
                has_trns = True
                break
            if ctype_b in (b"IDAT", b"IEND"):
                break
            pos += 12 + clen
        info = {
            "format": "PNG",
            "w": w,
            "h": h,
            "bit_depth": bit_d,
            "color_type": ctype,
            "has_tRNS": has_trns,
            "has_alpha": ctype in (4, 6) or has_trns,
        }
    return info


def quat_rot(q, v):
    qx, qy, qz, qw = q
    vx, vy, vz = v
    ix = qw * vx + qy * vz - qz * vy
    iy = qw * vy + qz * vx - qx * vz
    iz = qw * vz + qx * vy - qy * vx
    iw = -qx * vx - qy * vy - qz * vz
    return [
        ix * qw + iw * -qx + iy * -qz - iz * -qy,
        iy * qw + iw * -qy + iz * -qx - ix * -qz,
        iz * qw + iw * -qz + ix * -qy - iy * -qx,
    ]


def mat4_mul(a, b):
    # column-major 4x4
    out = [0.0] * 16
    for c in range(4):
        for r in range(4):
            out[c * 4 + r] = sum(a[k * 4 + r] * b[c * 4 + k] for k in range(4))
    return out


def node_local_mat(nd):
    if "matrix" in nd:
        return list(nd["matrix"])
    t = nd.get("translation", [0.0, 0.0, 0.0])
    r = nd.get("rotation", [0.0, 0.0, 0.0, 1.0])
    s = nd.get("scale", [1.0, 1.0, 1.0])
    x, y, z, w = r
    sx, sy, sz = s
    return [
        (1 - 2 * (y * y + z * z)) * sx, 2 * (x * y + z * w) * sx, 2 * (x * z - y * w) * sx, 0.0,
        2 * (x * y - z * w) * sy, (1 - 2 * (x * x + z * z)) * sy, 2 * (y * z + x * w) * sy, 0.0,
        2 * (x * z + y * w) * sz, 2 * (y * z - x * w) * sz, (1 - 2 * (x * x + y * y)) * sz, 0.0,
        t[0], t[1], t[2], 1.0,
    ]


def transform_pt(m, p):
    x, y, z = p
    return [
        m[0] * x + m[4] * y + m[8] * z + m[12],
        m[1] * x + m[5] * y + m[9] * z + m[13],
        m[2] * x + m[6] * y + m[10] * z + m[14],
    ]


def parse_glb_raw(path: Path):
    raw = path.read_bytes()
    jlen = struct.unpack_from("<I", raw, 12)[0]
    gltf = json.loads(raw[20 : 20 + jlen].decode("utf-8").strip("\x00 "))
    boff = 20 + jlen
    bdata = b""
    if boff + 8 <= len(raw):
        blen, btype = struct.unpack_from("<II", raw, boff)
        if btype == 0x004E4942:
            bdata = raw[boff + 8 : boff + 8 + blen]
    return gltf, bdata


def inspect_ghost_glb(path: Path) -> list:
    out = [f"=== DEEP GLB: {path.name} ==="]
    gltf, bdata = parse_glb_raw(path)
    nodes = gltf.get("nodes", [])
    meshes = gltf.get("meshes", [])
    mats = gltf.get("materials", [])
    texs = gltf.get("textures", [])
    imgs = gltf.get("images", [])
    bvs = gltf.get("bufferViews", [])
    accs = gltf.get("accessors", [])

    parent_map = {}
    for i, nd in enumerate(nodes):
        for ch in nd.get("children", []):
            parent_map[ch] = i

    def world_mat(idx):
        chain = []
        cur = idx
        while cur is not None:
            chain.append(cur)
            cur = parent_map.get(cur)
        m = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]
        for nid in reversed(chain):
            m = mat4_mul(m, node_local_mat(nodes[nid]))
        return m

    out.append("-- Images --")
    for i, im in enumerate(imgs):
        bv_i = im.get("bufferView")
        pi = {}
        if bv_i is not None and bv_i < len(bvs):
            bv = bvs[bv_i]
            s = bv.get("byteOffset", 0)
            l = bv.get("byteLength", 0)
            pi = png_info(bdata[s : s + l])
        out.append(f"  img[{i}] name={im.get('name')} mime={im.get('mimeType')} {pi}")

    out.append("-- Materials --")
    for i, mt in enumerate(mats):
        pbr = mt.get("pbrMetallicRoughness", {})
        bct = pbr.get("baseColorTexture", {})
        t_idx = bct.get("index")
        src_img = texs[t_idx].get("source") if t_idx is not None and t_idx < len(texs) else None
        out.append(
            f"  mat[{i}] name={mt.get('name')} alpha={mt.get('alphaMode','OPAQUE')} "
            f"ds={mt.get('doubleSided')} bcf={pbr.get('baseColorFactor')} "
            f"baseColorImg={src_img}"
        )

    out.append("-- Nodes & World BBox --")
    all_pts = []
    for i, nd in enumerate(nodes):
        mi = nd.get("mesh")
        if mi is None:
            continue
        wm = world_mat(i)
        m = meshes[mi]
        out.append(f"  node[{i}] name={nd.get('name')} mesh={m.get('name')}")
        for pi, pr in enumerate(m.get("primitives", [])):
            pos_i = pr.get("attributes", {}).get("POSITION")
            mat_i = pr.get("material")
            mat_n = mats[mat_i].get("name") if mat_i is not None and mat_i < len(mats) else None
            if pos_i is not None and pos_i < len(accs):
                mn, mx = accs[pos_i].get("min"), accs[pos_i].get("max")
                if mn and mx:
                    corners = [
                        transform_pt(wm, [x, y, z])
                        for x in (mn[0], mx[0])
                        for y in (mn[1], mx[1])
                        for z in (mn[2], mx[2])
                    ]
                    all_pts.extend(corners)
                    wmin = [round(min(p[k] for p in corners), 4) for k in range(3)]
                    wmax = [round(max(p[k] for p in corners), 4) for k in range(3)]
                    wdim = [round(wmax[k] - wmin[k], 4) for k in range(3)]
                    out.append(f"    prim[{pi}] mat={mat_n} world_min={wmin} world_max={wmax} dims={wdim}")
    if all_pts:
        gmin = [round(min(p[k] for p in all_pts), 4) for k in range(3)]
        gmax = [round(max(p[k] for p in all_pts), 4) for k in range(3)]
        gdim = [round(gmax[k] - gmin[k], 4) for k in range(3)]
        out.append(f"  TOTAL WORLD BBOX: min={gmin} max={gmax} dims={gdim}")
    return out


def inspect_konbini_scene(path: Path) -> list:
    out = [f"\n=== DEEP GLB SUMMARY: {path.name} ==="]
    gltf, _ = parse_glb_raw(path)
    nodes = gltf.get("nodes", [])
    meshes = gltf.get("meshes", [])
    accs = gltf.get("accessors", [])
    mats = gltf.get("materials", [])
    parent_map = {}
    for i, nd in enumerate(nodes):
        for ch in nd.get("children", []):
            parent_map[ch] = i

    def world_mat(idx):
        chain = []
        cur = idx
        while cur is not None:
            chain.append(cur)
            cur = parent_map.get(cur)
        m = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]
        for nid in reversed(chain):
            m = mat4_mul(m, node_local_mat(nodes[nid]))
        return m

    prefix_counts = {}
    all_pts = []
    for i, nd in enumerate(nodes):
        mi = nd.get("mesh")
        if mi is None:
            continue
        mname = meshes[mi].get("name", "")
        pref = "_".join(mname.split("_")[:2])
        prefix_counts[pref] = prefix_counts.get(pref, 0) + 1
        wm = world_mat(i)
        for pr in meshes[mi].get("primitives", []):
            pos_i = pr.get("attributes", {}).get("POSITION")
            if pos_i is not None and pos_i < len(accs):
                mn, mx = accs[pos_i].get("min"), accs[pos_i].get("max")
                if mn and mx:
                    for x in (mn[0], mx[0]):
                        for y in (mn[1], mx[1]):
                            for z in (mn[2], mx[2]):
                                all_pts.append(transform_pt(wm, [x, y, z]))
    if all_pts:
        gmin = [round(min(p[k] for p in all_pts), 3) for k in range(3)]
        gmax = [round(max(p[k] for p in all_pts), 3) for k in range(3)]
        gdim = [round(gmax[k] - gmin[k], 3) for k in range(3)]
        out.append(f"  WORLD BBOX: min={gmin} max={gmax} dims={gdim}")
    out.append(f"  NODE COUNTS BY PREFIX: {dict(sorted(prefix_counts.items()))}")
    non_opaque = [f"{m.get('name')}({m.get('alphaMode')})" for m in mats if m.get("alphaMode", "OPAQUE") != "OPAQUE"]
    emissive = [m.get("name") for m in mats if "emissiveTexture" in m]
    out.append(f"  NON-OPAQUE MATS: {non_opaque}")
    out.append(f"  EMISSIVE MATS: {emissive}")
    return out


def inspect_linda_blend(blend_path: Path) -> list:
    import bpy
    from mathutils import Vector

    out = [f"\n=== DEEP BLEND: {blend_path.name} ==="]
    bpy.ops.wm.open_mainfile(filepath=str(blend_path), load_ui=False, use_scripts=False)
    out.append(f"  blend_version={list(bpy.data.version)} runtime={bpy.app.version_string}")
    out.append(f"  bpy.data.armatures={[a.name for a in bpy.data.armatures]}")
    out.append(f"  bpy.data.libraries={[l.filepath for l in bpy.data.libraries]}")
    out.append(f"  bpy.data.collections={[(c.name, len(c.objects), c.hide_viewport) for c in bpy.data.collections]}")
    out.append(f"  object types={ {t: sum(1 for o in bpy.data.objects if o.type==t) for t in sorted({o.type for o in bpy.data.objects})} }")

    out.append("-- All Objects & Armature Modifiers --")
    all_vgs = {}
    for o in sorted(bpy.data.objects, key=lambda x: x.name):
        mods = []
        for md in o.modifiers:
            tgt = getattr(md, "object", None)
            mods.append(f"{md.type}(target={tgt.name if tgt else None})")
        corners = [o.matrix_world @ Vector(c) for c in o.bound_box] if o.bound_box else []
        bbox_str = ""
        if corners:
            mn = [round(min(v[k] for v in corners), 4) for k in range(3)]
            mx = [round(max(v[k] for v in corners), 4) for k in range(3)]
            bbox_str = f"min={mn} max={mx}"
        out.append(
            f"  obj={o.name} type={o.type} parent={o.parent.name if o.parent else None} "
            f"hide_vp={o.hide_viewport} hide_get={o.hide_get()} vgs={len(o.vertex_groups)} mods={mods} {bbox_str}"
        )
        if o.type == "MESH" and o.vertex_groups:
            all_vgs[o.name] = [vg.name for vg in o.vertex_groups]

    out.append("-- Vertex Groups (Bone Names Hint) --")
    for mname in ("00_linda_kostum_seragam_mesh", "00_linda_kostum_gaul_mesh", "00_linda_wajah_mesh", "00_linda_rambut_mesh", "00_linda_tas_mesh", "LINDA_HAND"):
        if mname in all_vgs:
            out.append(f"  {mname} ({len(all_vgs[mname])}): {all_vgs[mname]}")

    out.append("-- Materials --")
    for mt in sorted(bpy.data.materials, key=lambda x: x.name):
        texs = []
        if getattr(mt, "use_nodes", False) and mt.node_tree:
            texs = list(dict.fromkeys(n.image.name for n in mt.node_tree.nodes if n.type == "TEX_IMAGE" and n.image))
        out.append(
            f"  mat={mt.name} blend={getattr(mt,'blend_method',None)} "
            f"srm={getattr(mt,'surface_render_method',None)} "
            f"bfc={getattr(mt,'use_backface_culling',None)} tex={texs}"
        )

    out.append("-- Images --")
    bdir = blend_path.parent
    for im in sorted(bpy.data.images, key=lambda x: x.name):
        fp = (im.filepath or "").replace("\\", "/")
        if fp.startswith("//"):
            res = (bdir / fp[2:]).resolve()
            exists = res.exists()
        elif fp:
            cand = Path(fp)
            exists = cand.exists() if cand.is_absolute() else (bdir / fp).resolve().exists()
        else:
            exists = False
        out.append(f"  img={im.name} packed={im.packed_file is not None} exists={exists} size={list(im.size)} fp={fp}")
    return out


def main():
    argv = sys.argv
    args = argv[argv.index("--") + 1 :] if "--" in argv else argv[1:]
    root = Path(args[0])
    out_txt = Path(args[1])
    lines = []

    ghosts = sorted(root.rglob("*broken_neck*.glb"))
    for g in ghosts:
        lines.extend(inspect_ghost_glb(g))

    scenes = sorted(root.rglob("*DemoScene.glb"))
    for s in scenes:
        lines.extend(inspect_konbini_scene(s))

    lindas = sorted(root.rglob("*lnda*.blend"))
    if lindas:
        try:
            import bpy  # noqa: F401
            for l in lindas:
                lines.extend(inspect_linda_blend(l))
        except ImportError:
            lines.append("\n[INFO] Jalankan lewat blender --background --python untuk membaca DreadOut lnda.blend.")

    out_txt.parent.mkdir(parents=True, exist_ok=True)
    out_txt.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Saved deep report -> {out_txt} ({len(lines)} lines)")


if __name__ == "__main__":
    main()
