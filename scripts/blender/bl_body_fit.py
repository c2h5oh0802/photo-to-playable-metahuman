"""Blender, conform stage, second step when conform.body_mesh is set: place the head (head_ue.txt, from the export stage) on the head of the
body mesh (body_target.glb), so the engine's Head And Body conform gets two parts that meet at the neck (Epic: the parts "must align closely in
the neck seam area"). Fit = uniform scale + translation, iterated closest points against the top 30 cm of the body mesh, worst 30% of the pairs
and the lowest quarter of the head (its neck stub) left out. run.py passes conform.body_head_scale as a fixed scale (default 1.0 = keep the head's size); "fit" leaves the scale free.
Writes <mh>/head_body_ue.txt (head in UE cm), <mh>/camera_body.json (the portrait camera moved with the head, so the 2D landmarks still line up),
<mh>/body_fit.json (scale, offset, closest-point error in mm, cut_z_ue: the body mesh is cut below this height in UE so the head part replaces its head).
Args: -- <mh folder> [fixed scale]. Axes: glTF import of a UE export = UE / 100 with Y negated (the face looks to UE +Y, the portrait camera side)."""
import bpy, sys, json, numpy as np
from mathutils import Vector
from mathutils.kdtree import KDTree

a = sys.argv[sys.argv.index("--") + 1:]
MH = a[0]; FIXED = float(a[1]) if len(a) > 1 and a[1] else None
CONV = np.array([1.0, -1.0, 1.0])
ue2b = lambda x: x * CONV / 100.0
b2ue = lambda x: x / CONV * 100.0
res = {"ok": False}
try:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=f"{MH}/body_target.glb")
    meshes = [o for o in set(bpy.data.objects) - before if o.type == "MESH" and not o.name.startswith("Icosphere")]  # Icosphere = bone display shapes
    dg = bpy.context.evaluated_depsgraph_get(); parts = []
    for o in meshes:
        e = o.evaluated_get(dg); m = e.to_mesh(); mw = np.array(e.matrix_world)
        parts.append(np.array([v.co for v in m.vertices]) @ mw[:3, :3].T + mw[:3, 3]); e.to_mesh_clear()
    cv = np.concatenate(parts)
    top = cv[:, 2].max(); reg = cv[cv[:, 2] > top - 0.30]
    kd = KDTree(len(reg))
    for i, p in enumerate(reg): kd.insert(Vector(p), i)
    kd.balance()
    L = open(f"{MH}/head_ue.txt").read().split("\n")
    hu = np.array(list(map(float, L[1].split()))).reshape(-1, 3)
    hb = ue2b(hu); Pts = hb[::7]
    def crown(x):
        t = x[x[:, 2] > x[:, 2].max() - 0.08]; return np.array([t[:, 0].mean(), t[:, 1].mean(), x[:, 2].max()])
    s = FIXED or 1.0; t = crown(reg) - crown(Pts) * s
    upper = Pts[:, 2] > np.quantile(Pts[:, 2], 0.25)
    hist = []
    for it in range(40):
        Q = Pts * s + t
        nn = [kd.find(Vector(q)) for q in Q]
        T = np.array([n[0] for n in nn]); d = np.array([n[2] for n in nn])
        keep = (d <= np.quantile(d, 0.7)) & upper
        A, B = Pts[keep], T[keep]; ma, mb = A.mean(0), B.mean(0)
        if FIXED is None:
            s = float(((A - ma) * (B - mb)).sum() / ((A - ma) ** 2).sum())
        t = mb - s * ma
        hist.append(round(float(np.median(d)) * 1000, 2))
    hb2 = hb * s + t; hu2 = b2ue(hb2)
    with open(f"{MH}/head_body_ue.txt", "w") as f:
        f.write(L[0] + "\n" + " ".join(f"{v:.4f}" for v in hu2.ravel()) + "\n" + L[2] + "\n")
    cam = json.load(open(f"{MH}/camera.json")); cam2 = dict(cam)
    cam2["location"] = b2ue(ue2b(np.array(cam["location"], float)) * s + t).tolist()
    json.dump(cam2, open(f"{MH}/camera_body.json", "w"), indent=1)
    res.update(ok=True, scale=round(s, 4), scale_fixed=FIXED is not None, offset_cm=[round(float(x) * 100, 2) for x in t],
               closest_mm_median=hist[-1], closest_mm_first=hist[0], body_top_ue=round(float(top * 100), 2),
               head_z_ue=[round(float(hu2[:, 2].min()), 2), round(float(hu2[:, 2].max()), 2)],
               cut_z_ue=round(float(hu2[:, 2].min()) + 2.0, 2))  # 2 cm above the bottom of the head's neck stub (measured 2026-12-13: 143 for a 165 cm body)
except Exception as ex:
    import traceback; res["error"] = traceback.format_exc()
json.dump(res, open(f"{MH}/body_fit.json", "w"), indent=1)
print("[BODYFIT]", json.dumps(res))
