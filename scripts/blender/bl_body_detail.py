"""Blender, conform stage, last step when conform.body_mesh and conform.body_detail are set: bring the body mesh's surface detail (muscle
grooves, the edges Epic's body model smooths out) onto the conformed MetaHuman body. ue_conform.py exported that body as <mh>/mh_body.glb.
Measured 2026-12-14 (Sketchfab "Handsome Male Basemesh"): the conform kept the big shapes but softened the abs and lost the serratus; snapping
the same MetaHuman vertices onto the source showed the topology holds that detail, so the loss is in the fit, not in the vertex count.
Method:
- weld the glTF seam splits, rigid ICP of the MetaHuman body onto body_target.glb (torso vertices), so the two line up.
- per vertex, a ray along +normal and -normal to the source surface; nearest hit within the limit whose surface faces the same way.
- vertices without a hit get the offset diffused from their neighbours; two light smoothing passes.
- held still (mask 0, smooth falloff): hands, arms, feet, pelvis, neck and head (by skin weights), and 6 cm around the open neck seam.
  Arms: the body mesh's arm pose differs (palms up, forearm turned), and moving them made a lump at the elbow (2026-12-14). Pelvis: the
  source's briefs edge came across as a ridge. Neck: the seam must still meet the head.
Writes <mh>/mh_body_ctl.glb (same mesh, not moved: ue_body_detail.py checks the vertex matching with it), <mh>/mh_body_detail.glb and
<mh>/body_detail.json. Args: -- <mh folder> [limit in m, default 0.03]."""
import bpy, bmesh, sys, json, math, heapq, traceback, numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

a = sys.argv[sys.argv.index("--") + 1:]
MH = a[0]; LIMIT = float(a[1]) if len(a) > 1 and a[1] else 0.03
HOLD = ("hand", "thumb", "index", "middle", "ring", "pinky", "foot", "ball", "toe", "neck", "head", "lowerarm", "upperarm", "pelvis")
res = {"ok": False, "limit_m": LIMIT}


def imp(path):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    return [o for o in set(bpy.data.objects) - before]


def export(obj, path):
    bpy.ops.object.select_all(action="DESELECT"); obj.select_set(True)
    bpy.ops.export_scene.gltf(filepath=path, use_selection=True, export_format="GLB", export_skins=False, export_morph=False,
                              export_animations=False, export_materials="NONE")


try:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    # source body (one world-space mesh)
    new = imp(f"{MH}/body_target.glb")
    dg = bpy.context.evaluated_depsgraph_get()
    sv, sf, off = [], [], 0
    for o in new:
        if o.type != "MESH": continue
        e = o.evaluated_get(dg); m = e.to_mesh(); mw = e.matrix_world
        sv += [(mw @ v.co)[:] for v in m.vertices]; sf += [[off + i for i in p.vertices] for p in m.polygons]; off += len(m.vertices)
        e.to_mesh_clear()
    for o in new: bpy.data.objects.remove(o, do_unlink=True)
    SV = np.array(sv)
    vol = sum(float(np.dot(SV[f[0]], np.cross(SV[f[k]], SV[f[k + 1]]))) for f in sf for k in range(1, len(f) - 1)) / 6
    flip = -1.0 if vol < 0 else 1.0  # hit normals of an inward-wound source point inwards
    res["source"] = {"verts": len(SV), "signed_volume_m3": round(vol, 4)}

    # MetaHuman body: the skinned mesh only, transforms applied, seams welded (UVs are per loop and stay)
    new = imp(f"{MH}/mh_body.glb")
    ms = [o for o in new if o.type == "MESH" and not o.name.startswith("Icosphere")]
    if len(ms) != 1: raise RuntimeError(f"mh_body.glb: expected one mesh, got {[o.name for o in ms]}")
    mh = ms[0]
    for o in new:
        if o is not mh: bpy.data.objects.remove(o, do_unlink=True)
    for md in list(mh.modifiers): mh.modifiers.remove(md)
    mw = mh.matrix_world.copy(); mh.parent = None; mh.matrix_world = mw
    bpy.context.view_layer.objects.active = mh; mh.select_set(True)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.remove_doubles(threshold=1e-6); bpy.ops.object.mode_set(mode="OBJECT")
    me = mh.data
    V0 = np.array([v.co[:] for v in me.vertices]); n = len(V0)
    N0 = np.array([v.normal[:] for v in me.vertices])
    res["mh_verts"] = n

    # mask
    gi = {g.index: g.name.lower() for g in mh.vertex_groups}
    w_hold = np.zeros(n)
    for v in me.vertices:
        for g in v.groups:
            if any(k in gi[g.group] for k in HOLD): w_hold[v.index] += g.weight
    bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table()
    nb = [[e.other_vert(v).index for e in v.link_edges] for v in bm.verts]
    bnd = [v.index for v in bm.verts if v.is_boundary]
    bm.free()
    res["boundary_verts"] = len(bnd)
    dist = np.full(n, np.inf); dist[bnd] = 0; h = [(0.0, i) for i in bnd]
    while h:
        d, i = heapq.heappop(h)
        if d > dist[i] or d > 0.08: continue
        for j in nb[i]:
            dj = d + float(np.linalg.norm(V0[i] - V0[j]))
            if dj < dist[j]: dist[j] = dj; heapq.heappush(h, (dj, j))

    def smooth(x, it, fixed=None):
        x = x.copy()
        for _ in range(it):
            y = np.array([x[nb[i]].mean(0) if nb[i] else x[i] for i in range(n)])
            if fixed is not None: y[fixed] = x[fixed]
            x = 0.5 * x + 0.5 * y
        return x

    mask = smooth((1 - np.clip(w_hold, 0, 1)) * np.clip(dist / 0.06, 0, 1), 4)
    res["moving_fraction"] = round(float((mask > 0.5).mean()), 3)

    # rigid ICP onto the source (torso)
    kd = KDTree(len(SV))
    for i, p in enumerate(SV): kd.insert(p, i)
    kd.balance()
    lo, hi, slo, shi = V0.min(0), V0.max(0), SV.min(0), SV.max(0)
    R = np.eye(3); T = np.array([(slo[0] + shi[0] - lo[0] - hi[0]) / 2, (slo[1] + shi[1] - lo[1] - hi[1]) / 2, slo[2] - lo[2]])
    sel = np.where(mask > 0.9)[0][::5]
    for _ in range(15):
        P = V0[sel] @ R.T + T
        Q = np.array([kd.find(p)[0][:] for p in P])
        d = np.linalg.norm(P - Q, axis=1); k = d < np.percentile(d, 80)
        A, B = P[k], Q[k]; ca, cb = A.mean(0), B.mean(0)
        U, _s, Wt = np.linalg.svd((A - ca).T @ (B - cb)); Dg = np.diag([1, 1, np.sign(np.linalg.det(Wt.T @ U.T))])
        Ri = Wt.T @ Dg @ U.T; R = Ri @ R; T = Ri @ (T - ca) + cb
    res["icp"] = {"offset_mm": [round(x * 1000, 1) for x in T], "rotation_deg": round(math.degrees(math.acos(min(1.0, (np.trace(R) - 1) / 2))), 2),
                  "median_mm": round(float(np.median(d)) * 1000, 1)}
    if res["icp"]["median_mm"] > 40: raise RuntimeError(f"the MetaHuman body and body_target.glb do not line up (ICP median {res['icp']['median_mm']} mm)")

    export(mh, f"{MH}/mh_body_ctl.glb")

    # offsets along the normals, in the source frame
    bvh = BVHTree.FromPolygons([Vector(p) for p in SV], sf)
    P = V0 @ R.T + T; Nw = N0 @ R.T
    t = np.zeros(n); have = np.zeros(n, bool)
    for i in range(n):
        if mask[i] < 1e-3: continue
        best = None
        for s in (1, -1):
            hit = bvh.ray_cast(Vector(P[i]), Vector(Nw[i] * s), LIMIT)
            if hit[0] is not None and flip * float(np.dot(np.array(hit[1][:]), Nw[i])) > 0.3 and (best is None or hit[3] < abs(best)):
                best = s * hit[3]
        if best is not None: t[i] = best; have[i] = True
    res["hit_fraction"] = round(float(have[mask > 1e-3].mean()), 3)
    t = smooth(t, 60, fixed=np.where(have | (mask < 1e-3))[0])
    t = smooth(t, 2) * mask
    Pn = P + t[:, None] * Nw
    mv = np.where(mask > 0.9)[0][::3]
    near = lambda X: float(np.median([(Vector(x) - bvh.find_nearest(Vector(x))[0]).length for x in X])) * 1000
    res["offset_mm"] = {"p90": round(float(np.percentile(np.abs(t), 90)) * 1000, 1), "max": round(float(np.abs(t).max()) * 1000, 1)}
    res["to_source_median_mm"] = {"before": round(near(P[mv]), 2), "after": round(near(Pn[mv]), 2)}
    V1 = (Pn - T) @ R
    for i, v in enumerate(me.vertices): v.co = V1[i]
    me.update()
    export(mh, f"{MH}/mh_body_detail.glb")
    res["ok"] = True
except Exception:
    res["error"] = traceback.format_exc()
json.dump(res, open(f"{MH}/body_detail.json", "w"), indent=1)
print("[MHP:body_detail]", json.dumps(res))
