import json
import sys
from pathlib import Path

import bpy
from mathutils import Vector


def esc(val) -> str:
    return str(val).replace("|", "/").replace("\n", " ")


def build_ci_index(base_dir: Path) -> dict:
    idx = {}
    for p in base_dir.rglob("*"):
        if p.is_file():
            idx.setdefault(p.name.lower(), str(p.relative_to(base_dir)))
    return idx


def find_images_for_socket(sock, visited=None) -> list:
    if visited is None:
        visited = set()
    imgs = []
    if not sock or not sock.is_linked:
        return imgs
    for link in sock.links:
        node = link.from_node
        if node in visited:
            continue
        visited.add(node)
        if node.type == "TEX_IMAGE" and node.image:
            imgs.append(node.image.name)
        else:
            for inp in node.inputs:
                if inp.is_linked:
                    imgs.extend(find_images_for_socket(inp, visited))
    return list(dict.fromkeys(imgs))


def world_bbox(obj):
    if not obj.bound_box:
        return None
    corners = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    mn = [round(min(v[i] for v in corners), 4) for i in range(3)]
    mx = [round(max(v[i] for v in corners), 4) for i in range(3)]
    dims = [round(mx[i] - mn[i], 4) for i in range(3)]
    return {"min": mn, "max": mx, "dims": dims}


def inspect_blend(blend_path: Path, root: Path) -> dict:
    rel = blend_path.relative_to(root)
    archive_root = root / rel.parts[0] if len(rel.parts) >= 2 else blend_path.parent
    ci_index = build_ci_index(archive_root)

    bpy.ops.wm.open_mainfile(filepath=str(blend_path), load_ui=False, use_scripts=False)
    scene = bpy.context.scene
    depsgraph = bpy.context.evaluated_depsgraph_get()

    meshes = []
    armatures = []
    for obj in sorted(bpy.data.objects, key=lambda o: o.name):
        if obj.type == "MESH" and obj.data:
            me = obj.data
            me.calc_loop_triangles()
            raw_tris = len(me.loop_triangles)
            raw_verts = len(me.vertices)
            eval_tris = raw_tris
            eval_verts = raw_verts
            eval_obj = obj.evaluated_get(depsgraph)
            eval_me = None
            try:
                eval_me = eval_obj.to_mesh()
                if eval_me:
                    eval_me.calc_loop_triangles()
                    eval_tris = len(eval_me.loop_triangles)
                    eval_verts = len(eval_me.vertices)
            except Exception:
                pass
            finally:
                if eval_me is not None:
                    eval_obj.to_mesh_clear()

            shape_keys = (
                [{"name": kb.name, "value": round(float(kb.value), 3)} for kb in me.shape_keys.key_blocks]
                if me.shape_keys
                else []
            )
            color_attrs = []
            if hasattr(me, "color_attributes"):
                color_attrs = [ca.name for ca in me.color_attributes]
            elif hasattr(me, "vertex_colors"):
                color_attrs = [vc.name for vc in me.vertex_colors]

            meshes.append(
                {
                    "name": obj.name,
                    "parent": obj.parent.name if obj.parent else None,
                    "parent_type": obj.parent_type if obj.parent else None,
                    "location": [round(float(x), 4) for x in obj.location],
                    "scale": [round(float(x), 4) for x in obj.scale],
                    "bbox_world": world_bbox(obj),
                    "vertices_raw": raw_verts,
                    "triangles_raw": raw_tris,
                    "vertices_eval": eval_verts,
                    "triangles_eval": eval_tris,
                    "uv_layers": [uv.name for uv in me.uv_layers],
                    "color_attributes": color_attrs,
                    "vertex_group_count": len(obj.vertex_groups),
                    "vertex_groups": [vg.name for vg in obj.vertex_groups],
                    "modifiers": [{"name": md.name, "type": md.type} for md in obj.modifiers],
                    "materials": [slot.material.name if slot.material else None for slot in obj.material_slots],
                    "shape_key_count": len(shape_keys),
                    "shape_keys": shape_keys,
                }
            )
        elif obj.type == "ARMATURE" and obj.data:
            bones = []
            for b in obj.data.bones:
                bones.append(
                    {
                        "name": b.name,
                        "parent": b.parent.name if b.parent else None,
                        "head_local": [round(float(x), 4) for x in b.head_local],
                        "tail_local": [round(float(x), 4) for x in b.tail_local],
                        "length": round(float(b.length), 4),
                        "use_deform": bool(b.use_deform),
                        "use_connect": bool(b.use_connect),
                    }
                )
            armatures.append(
                {
                    "name": obj.name,
                    "location": [round(float(x), 4) for x in obj.location],
                    "scale": [round(float(x), 4) for x in obj.scale],
                    "bbox_world": world_bbox(obj),
                    "bone_count": len(bones),
                    "bones": bones,
                }
            )

    materials = []
    for mat in sorted(bpy.data.materials, key=lambda m: m.name):
        links = {}
        all_tex_nodes = []
        use_nodes = bool(getattr(mat, "use_nodes", True))
        if use_nodes and mat.node_tree:
            all_tex_nodes = list(
                dict.fromkeys(
                    n.image.name
                    for n in mat.node_tree.nodes
                    if n.type == "TEX_IMAGE" and n.image
                )
            )
            for node in mat.node_tree.nodes:
                if node.type == "BSDF_PRINCIPLED":
                    for sock_name in ("Base Color", "Alpha", "Normal", "Roughness", "Metallic"):
                        sock = node.inputs.get(sock_name)
                        if sock and sock.is_linked:
                            links[sock_name] = find_images_for_socket(sock)
        materials.append(
            {
                "name": mat.name,
                "use_nodes": use_nodes,
                "blend_method": getattr(mat, "blend_method", None),
                "surface_render_method": getattr(mat, "surface_render_method", None),
                "use_backface_culling": getattr(mat, "use_backface_culling", None),
                "linked_images": links,
                "all_tex_nodes": all_tex_nodes,
            }
        )

    images = []
    blend_dir = blend_path.parent
    for img in sorted(bpy.data.images, key=lambda im: im.name):
        raw_fp = img.filepath or ""
        norm_fp = raw_fp.replace("\\", "/")
        if norm_fp.startswith("//"):
            resolved = (blend_dir / norm_fp[2:]).resolve()
        elif norm_fp:
            cand = Path(norm_fp)
            resolved = cand if cand.is_absolute() else (blend_dir / norm_fp).resolve()
        else:
            resolved = None
        exists_exact = resolved.exists() if resolved is not None else False
        ci_match = None
        if not exists_exact and resolved is not None and resolved.name:
            ci_match = ci_index.get(resolved.name.lower())
        images.append(
            {
                "name": img.name,
                "source": getattr(img, "source", None),
                "filepath_raw": raw_fp,
                "packed": img.packed_file is not None,
                "exists_exact": exists_exact,
                "case_insensitive_match": ci_match,
                "size": [int(img.size[0]), int(img.size[1])],
                "file_format": img.file_format,
            }
        )

    actions = []
    for act in sorted(bpy.data.actions, key=lambda a: a.name):
        fr = [round(float(act.frame_range[0]), 2), round(float(act.frame_range[1]), 2)]
        fcurves = getattr(act, "fcurves", None)
        actions.append(
            {
                "name": act.name,
                "frame_range": fr,
                "fcurve_count": len(fcurves) if fcurves is not None else None,
            }
        )

    return {
        "file": str(rel),
        "size_mb": round(blend_path.stat().st_size / (1024 * 1024), 3),
        "coord_convention": "Blender Z-up",
        "blend_file_version": list(bpy.data.version),
        "runtime_blender_version": bpy.app.version_string,
        "units": {
            "system": scene.unit_settings.system,
            "scale_length": scene.unit_settings.scale_length,
        },
        "counts": {
            "meshes": len(meshes),
            "armatures": len(armatures),
            "materials": len(materials),
            "images": len(images),
            "actions": len(actions),
            "total_triangles_raw": sum(m["triangles_raw"] for m in meshes),
            "total_triangles_eval": sum(m["triangles_eval"] for m in meshes),
        },
        "armatures": armatures,
        "meshes": meshes,
        "materials": materials,
        "images": images,
        "actions": actions,
    }


def append_summary(reports: list, summary_path: Path):
    lines = ["## Laporan BLEND (Blender Headless)", ""]
    if not reports:
        lines.append("_Tidak ada file `.blend` ditemukan._\n")
    for r in reports:
        if "error" in r:
            lines.append(f"### `{r['file']}`\n- **ERROR:** `{r['error']}`\n")
            continue
        c = r["counts"]
        lines.append(
            f"### `{r['file']}` ({r['size_mb']} MB | "
            f"file v{'.'.join(map(str, r['blend_file_version']))} vs runtime `{r['runtime_blender_version']}`)"
        )
        lines.append(
            f"- **Totals:** {c['total_triangles_raw']:,} raw tris / "
            f"{c['total_triangles_eval']:,} eval tris | {c['meshes']} mesh | "
            f"{c['armatures']} armature | {c['materials']} mat | {c['images']} img | {c['actions']} action"
        )
        lines.append("")
        lines.append("| Mesh | Raw Tris | Eval Tris | Dims (m) | UVs | VGroups | ShapeKeys | Modifiers |")
        lines.append("| :--- | ---: | ---: | :--- | ---: | ---: | ---: | :--- |")
        for m in r["meshes"][:40]:
            dims = "x".join(str(x) for x in m["bbox_world"]["dims"]) if m["bbox_world"] else "?"
            mods = ",".join(md["type"] for md in m["modifiers"]) or "-"
            lines.append(
                f"| {esc(m['name'])} | {m['triangles_raw']:,} | {m['triangles_eval']:,} | "
                f"{dims} | {len(m['uv_layers'])} | {m['vertex_group_count']} | "
                f"{m['shape_key_count']} | `{mods}` |"
            )
        if len(r["meshes"]) > 40:
            lines.append(f"_... {len(r['meshes']) - 40} mesh lainnya ada di `blend_report.json`._")
        lines.append("")
        for arm in r["armatures"]:
            sample = ", ".join(b["name"] for b in arm["bones"][:20])
            lines.append(f"- **Armature `{arm['name']}`:** {arm['bone_count']} tulang — contoh: `{sample}`")
        for act in r["actions"]:
            lines.append(f"- **Action `{act['name']}`:** frames `{act['frame_range']}` ({act['fcurve_count']} fcurves)")
        missing = [
            im for im in r["images"]
            if im["filepath_raw"]
            and im["source"] not in ("VIEWER", "GENERATED")
            and not im["packed"]
            and not im["exists_exact"]
        ]
        if missing:
            lines.append(f"- **Catatan Tekstur ({len(missing)} belum resolve persis):**")
            for im in missing[:15]:
                hint = f" (cocok case-insensitive: `{im['case_insensitive_match']}`)" if im["case_insensitive_match"] else ""
                lines.append(f"  - `{im['name']}` → `{im['filepath_raw']}`{hint}")
        lines.append("")
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    with summary_path.open("a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def main():
    argv = sys.argv
    args = argv[argv.index("--") + 1 :] if "--" in argv else []
    root = Path(args[0])
    out_json = Path(args[1])
    summary_md = Path(args[2]) if len(args) > 2 else None

    blend_files = sorted(root.rglob("*.blend"))
    reports = []
    for p in blend_files:
        try:
            reports.append(inspect_blend(p, root))
        except Exception as e:
            reports.append({"file": str(p.relative_to(root)), "error": str(e)})

    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(reports, indent=2, ensure_ascii=False), encoding="utf-8")
    if summary_md:
        append_summary(reports, summary_md)
    print(f"Inspected {len(blend_files)} BLEND file(s) -> {out_json}")


if __name__ == "__main__":
    main()
