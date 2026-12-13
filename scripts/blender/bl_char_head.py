"""Blender, conform stage, second step when conform.from_character is set: keep the skin of the head exported by ue_char_head.py
(<mh>/char_head.glb: skin, eyes, teeth, lashes and other parts) and write it as <mh>/head_ue.txt (UE cm, the format the conform stage reads).
The skin = the largest connected part once the vertices split at UV seams by the glTF export are merged again. Args: -- <mh folder>."""
import bpy, bmesh, sys, json, numpy as np

MH = sys.argv[sys.argv.index("--") + 1]
res = {"ok": False}
try:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=f"{MH}/char_head.glb")
    dg = bpy.context.evaluated_depsgraph_get()
    bm = bmesh.new()
    for o in bpy.data.objects:
        if o.type != "MESH" or o.name.startswith("Icosphere"): continue
        e = o.evaluated_get(dg); m = e.to_mesh(); m.transform(e.matrix_world); bm.from_mesh(m); e.to_mesh_clear()
    res["verts_in"] = len(bm.verts)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bm.verts.ensure_lookup_table()
    seen, best = set(), []
    for v in bm.verts:
        if v.index in seen: continue
        comp, stack = [], [v]; seen.add(v.index)
        while stack:
            x = stack.pop(); comp.append(x)
            for ed in x.link_edges:
                y = ed.other_vert(x)
                if y.index not in seen: seen.add(y.index); stack.append(y)
        if len(comp) > len(best): best = comp
    keep = set(v.index for v in best)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.index not in keep], context="VERTS")
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bm.verts.ensure_lookup_table(); bm.verts.index_update()
    co = np.array([v.co for v in bm.verts]) * np.array([1.0, -1.0, 1.0]) * 100.0  # glTF of a UE export = UE / 100 with Y negated
    tri = [v.index for f in bm.faces for v in f.verts]
    with open(f"{MH}/head_ue.txt", "w") as f:
        f.write(f"{len(co)} {len(tri) // 3}\n" + " ".join(f"{x:.4f}" for x in co.ravel()) + "\n" + " ".join(map(str, tri)) + "\n")
    res.update(ok=True, verts=len(co), tris=len(tri) // 3, z_ue=[round(float(co[:, 2].min()), 2), round(float(co[:, 2].max()), 2)],
               y_ue=[round(float(co[:, 1].min()), 2), round(float(co[:, 1].max()), 2)])
except Exception:
    import traceback; res["error"] = traceback.format_exc()
json.dump(res, open(f"{MH}/char_head.json", "w"), indent=1)
print("[CHARHEAD]", json.dumps(res))
