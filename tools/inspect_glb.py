import json
import struct
import sys
from pathlib import Path


def esc(val) -> str:
    return str(val).replace("|", "/").replace("\n", " ")


def read_image_size(data: bytes):
    """Baca resolusi PNG/JPEG dari byte mentah tanpa library tambahan."""
    if len(data) < 24:
        return None
    if data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR":
        w, h = struct.unpack(">II", data[16:24])
        return [w, h]
    if data[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(data):
            if data[i] != 0xFF:
                i += 1
                continue
            while i < len(data) and data[i] == 0xFF:
                i += 1
            if i >= len(data):
                break
            marker = data[i]
            i += 1
            if marker in (0xD8, 0xD9, 0x01) or (0xD0 <= marker <= 0xD7):
                continue
            if i + 2 > len(data):
                break
            seg_len = struct.unpack(">H", data[i : i + 2])[0]
            if seg_len < 2 or i + seg_len > len(data):
                break
            if marker in (
                0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
                0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF,
            ) and seg_len >= 7 and i + 7 <= len(data):
                h, w = struct.unpack(">HH", data[i + 3 : i + 7])
                return [w, h]
            i += seg_len
    return None


def parse_glb(path: Path, root: Path) -> dict:
    raw = path.read_bytes()
    if len(raw) < 20:
        raise ValueError("File terlalu kecil untuk GLB")
    magic, version, _ = struct.unpack_from("<III", raw, 0)
    if magic != 0x46546C67:
        raise ValueError(f"Bukan file GLB valid (magic={hex(magic)})")
    json_len, json_type = struct.unpack_from("<II", raw, 12)
    if json_type != 0x4E4F534A:
        raise ValueError("Chunk pertama bukan JSON")

    gltf = json.loads(raw[20 : 20 + json_len].decode("utf-8").strip("\x00 "))
    bin_data = b""
    bin_offset = 20 + json_len
    if bin_offset + 8 <= len(raw):
        bin_len, bin_type = struct.unpack_from("<II", raw, bin_offset)
        if bin_type == 0x004E4942:
            bin_data = raw[bin_offset + 8 : bin_offset + 8 + bin_len]

    accessors = gltf.get("accessors", [])
    buffer_views = gltf.get("bufferViews", [])
    nodes = gltf.get("nodes", [])
    meshes = gltf.get("meshes", [])
    materials = gltf.get("materials", [])
    textures = gltf.get("textures", [])
    images = gltf.get("images", [])
    skins = gltf.get("skins", [])
    animations = gltf.get("animations", [])

    parent_map = {}
    for idx, node in enumerate(nodes):
        for ch in node.get("children", []):
            parent_map[ch] = idx

    def node_name(idx):
        if idx is None or idx >= len(nodes):
            return None
        return nodes[idx].get("name", f"node_{idx}")

    def estimate_tris(prim):
        mode = prim.get("mode", 4)
        pos_idx = prim.get("attributes", {}).get("POSITION")
        verts = (
            accessors[pos_idx].get("count", 0)
            if pos_idx is not None and pos_idx < len(accessors)
            else 0
        )
        idx_acc = prim.get("indices")
        count = (
            accessors[idx_acc].get("count", 0)
            if idx_acc is not None and idx_acc < len(accessors)
            else verts
        )
        if mode == 4:
            tris = count // 3
        elif mode in (5, 6):
            tris = max(0, count - 2)
        else:
            tris = 0
        bbox = None
        if pos_idx is not None and pos_idx < len(accessors):
            acc = accessors[pos_idx]
            mn, mx = acc.get("min"), acc.get("max")
            if mn and mx and len(mn) == 3 and len(mx) == 3:
                bbox = {
                    "min": [round(x, 4) for x in mn],
                    "max": [round(x, 4) for x in mx],
                    "dims": [round(mx[k] - mn[k], 4) for k in range(3)],
                }
        return verts, tris, bbox

    mesh_reports = []
    total_verts = 0
    total_tris = 0
    for mi, m in enumerate(meshes):
        prims_out = []
        m_name = m.get("name", f"mesh_{mi}")
        target_names = (m.get("extras") or {}).get("targetNames", [])
        for pi, prim in enumerate(m.get("primitives", [])):
            v, t, bbox = estimate_tris(prim)
            total_verts += v
            total_tris += t
            mat_idx = prim.get("material")
            mat_name = (
                materials[mat_idx].get("name", f"mat_{mat_idx}")
                if mat_idx is not None and mat_idx < len(materials)
                else None
            )
            prims_out.append(
                {
                    "primitive": pi,
                    "mode": prim.get("mode", 4),
                    "vertices": v,
                    "triangles": t,
                    "attributes": sorted(prim.get("attributes", {}).keys()),
                    "material_index": mat_idx,
                    "material_name": mat_name,
                    "morph_target_count": len(prim.get("targets", [])),
                    "bbox_local": bbox,
                }
            )
        mesh_reports.append(
            {
                "index": mi,
                "name": m_name,
                "target_names": target_names,
                "primitives": prims_out,
            }
        )

    mat_reports = []
    for i, mat in enumerate(materials):
        pbr = mat.get("pbrMetallicRoughness", {})
        mat_reports.append(
            {
                "index": i,
                "name": mat.get("name", f"mat_{i}"),
                "alphaMode": mat.get("alphaMode", "OPAQUE"),
                "alphaCutoff": mat.get("alphaCutoff", 0.5 if mat.get("alphaMode") == "MASK" else None),
                "doubleSided": mat.get("doubleSided", False),
                "baseColorFactor": pbr.get("baseColorFactor"),
                "metallicFactor": pbr.get("metallicFactor", 1.0),
                "roughnessFactor": pbr.get("roughnessFactor", 1.0),
                "hasBaseColorTex": "baseColorTexture" in pbr,
                "hasMetallicRoughnessTex": "metallicRoughnessTexture" in pbr,
                "hasNormalTex": "normalTexture" in mat,
                "hasEmissiveTex": "emissiveTexture" in mat,
            }
        )

    img_reports = []
    for i, img in enumerate(images):
        bv_idx = img.get("bufferView")
        byte_len = None
        dims = None
        if bv_idx is not None and bv_idx < len(buffer_views) and bin_data:
            bv = buffer_views[bv_idx]
            start = bv.get("byteOffset", 0)
            length = bv.get("byteLength", 0)
            byte_len = length
            dims = read_image_size(bin_data[start : start + length])
        img_reports.append(
            {
                "index": i,
                "name": img.get("name", f"img_{i}"),
                "mimeType": img.get("mimeType"),
                "uri": img.get("uri"),
                "size_kb": round(byte_len / 1024, 1) if byte_len is not None else None,
                "resolution": dims,
            }
        )

    skin_reports = []
    for i, sk in enumerate(skins):
        joints_out = []
        for j_idx in sk.get("joints", []):
            nd = nodes[j_idx] if j_idx < len(nodes) else {}
            joints_out.append(
                {
                    "node_index": j_idx,
                    "name": nd.get("name", f"node_{j_idx}"),
                    "parent": node_name(parent_map.get(j_idx)),
                    "translation": [round(x, 4) for x in nd["translation"]] if "translation" in nd else None,
                    "rotation": [round(x, 4) for x in nd["rotation"]] if "rotation" in nd else None,
                    "scale": [round(x, 4) for x in nd["scale"]] if "scale" in nd else None,
                }
            )
        skin_reports.append(
            {
                "index": i,
                "name": sk.get("name", f"skin_{i}"),
                "skeleton_root": node_name(sk.get("skeleton")),
                "joint_count": len(joints_out),
                "joints": joints_out,
            }
        )

    anim_reports = []
    for i, anim in enumerate(animations):
        samplers = anim.get("samplers", [])
        max_time = 0.0
        for sp in samplers:
            inp_idx = sp.get("input")
            if inp_idx is not None and inp_idx < len(accessors):
                mx = accessors[inp_idx].get("max")
                if mx:
                    max_time = max(max_time, float(mx[0]))
        channels = []
        for ch in anim.get("channels", []):
            tgt = ch.get("target", {})
            channels.append(
                {
                    "node": node_name(tgt.get("node")),
                    "path": tgt.get("path"),
                }
            )
        anim_reports.append(
            {
                "index": i,
                "name": anim.get("name", f"anim_{i}"),
                "duration_sec": round(max_time, 3),
                "channel_count": len(channels),
                "sample_targets": channels[:15],
            }
        )

    mesh_nodes = []
    for i, nd in enumerate(nodes):
        if "mesh" in nd or "skin" in nd:
            mi = nd.get("mesh")
            mesh_nodes.append(
                {
                    "node_index": i,
                    "name": nd.get("name", f"node_{i}"),
                    "parent": node_name(parent_map.get(i)),
                    "mesh_name": meshes[mi].get("name", f"mesh_{mi}") if mi is not None and mi < len(meshes) else None,
                    "skin_index": nd.get("skin"),
                    "translation": [round(x, 4) for x in nd["translation"]] if "translation" in nd else None,
                    "scale": [round(x, 4) for x in nd["scale"]] if "scale" in nd else None,
                }
            )

    return {
        "file": str(path.relative_to(root)),
        "size_mb": round(len(raw) / (1024 * 1024), 3),
        "coord_convention": "glTF Y-up",
        "gltf_version": version,
        "asset": gltf.get("asset", {}),
        "extensionsUsed": gltf.get("extensionsUsed", []),
        "extensionsRequired": gltf.get("extensionsRequired", []),
        "counts": {
            "nodes": len(nodes),
            "meshes": len(meshes),
            "vertices": total_verts,
            "triangles": total_tris,
            "materials": len(materials),
            "textures": len(textures),
            "images": len(images),
            "skins": len(skins),
            "animations": len(animations),
        },
        "meshes": mesh_reports,
        "mesh_nodes": mesh_nodes,
        "materials": mat_reports,
        "images": img_reports,
        "skins": skin_reports,
        "animations": anim_reports,
    }


def append_summary(reports: list, summary_path: Path):
    lines = ["## Laporan GLB (Raw glTF 2.0)", ""]
    if not reports:
        lines.append("_Tidak ada file `.glb` ditemukan._\n")
    for r in reports:
        if "error" in r:
            lines.append(f"### `{r['file']}`\n- **ERROR:** `{r['error']}`\n")
            continue
        c = r["counts"]
        lines.append(f"### `{r['file']}` ({r['size_mb']} MB)")
        lines.append(
            f"- **Totals:** {c['triangles']:,} tris | {c['vertices']:,} verts | "
            f"{c['meshes']} mesh | {c['materials']} mat | {c['images']} img | "
            f"{c['skins']} skin | {c['animations']} anim"
        )
        if r["extensionsRequired"]:
            lines.append(f"- **extensionsRequired:** `{', '.join(r['extensionsRequired'])}`")
        lines.append("")
        lines.append("| Mesh | Prim | Tris | Verts | Material | Morph | Attributes |")
        lines.append("| :--- | ---: | ---: | ---: | :--- | ---: | :--- |")
        for m in r["meshes"][:40]:
            for p in m["primitives"]:
                lines.append(
                    f"| {esc(m['name'])} | {p['primitive']} | {p['triangles']:,} | "
                    f"{p['vertices']:,} | {esc(p['material_name'])} | "
                    f"{p['morph_target_count']} | `{','.join(p['attributes'])}` |"
                )
        if len(r["meshes"]) > 40:
            lines.append(f"_... {len(r['meshes']) - 40} mesh lainnya ada di `glb_report.json`._")
        lines.append("")
        lines.append("| Material | AlphaMode | Cutoff | DoubleSided | Roughness | Metallic |")
        lines.append("| :--- | :--- | :--- | :--- | ---: | ---: |")
        for mt in r["materials"][:30]:
            lines.append(
                f"| {esc(mt['name'])} | `{mt['alphaMode']}` | {mt['alphaCutoff']} | "
                f"{mt['doubleSided']} | {mt['roughnessFactor']} | {mt['metallicFactor']} |"
            )
        lines.append("")
        if r["images"]:
            lines.append("| Img | Mime | Resolution | KB |")
            lines.append("| :--- | :--- | :--- | ---: |")
            for im in r["images"][:25]:
                res = f"{im['resolution'][0]}x{im['resolution'][1]}" if im["resolution"] else "?"
                lines.append(f"| {esc(im['name'])} | `{im['mimeType']}` | {res} | {im['size_kb']} |")
            lines.append("")
        for sk in r["skins"]:
            sample = ", ".join(j["name"] for j in sk["joints"][:20])
            lines.append(
                f"- **Skin `{sk['name']}`:** {sk['joint_count']} tulang "
                f"(root: `{sk['skeleton_root']}`) — contoh: `{sample}`"
            )
        for an in r["animations"]:
            lines.append(
                f"- **Anim `{an['name']}`:** {an['duration_sec']}s, {an['channel_count']} channel"
            )
        lines.append("")
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    with summary_path.open("a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def main():
    root = Path(sys.argv[1])
    out_json = Path(sys.argv[2])
    summary_md = Path(sys.argv[3]) if len(sys.argv) > 3 else None

    glb_files = sorted(root.rglob("*.glb"))
    reports = []
    for p in glb_files:
        try:
            reports.append(parse_glb(p, root))
        except Exception as e:
            reports.append({"file": str(p.relative_to(root)), "error": str(e)})

    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(reports, indent=2, ensure_ascii=False), encoding="utf-8")
    if summary_md:
        append_summary(reports, summary_md)
    print(f"Inspected {len(glb_files)} GLB file(s) -> {out_json}")


if __name__ == "__main__":
    main()
