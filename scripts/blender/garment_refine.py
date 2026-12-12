"""Blender 4.3 headless, garment stage "refine": fit a rigidly placed garment to its source body (vertex moves only, UVs kept). Run through garment.py.
1. sleeves: each sleeve (garment part beyond x = +-0.22 m on bodyShapeB) follows the body's arm centreline, bent at the elbow, and its cuff
   ends CUFF_PAST_WRIST past the wrist and is narrowed to wrist radius + 2.2 cm; the shoulder stays as placed (correction fades in over 15 cm)
0. inner wall: generated garments are closed shells (an outer and an inner wall). Faces that look at the skin with another garment layer
   just outside are deleted -> one layer. STRIP_INNER=0 keeps them.
2. push-out: garment points closer than CLEAR to the body (or inside it) are pushed out along the body normal;
   the push spreads to every garment vertex within RADIUS, then is smoothed.
The thickness and shape of the garment are otherwise kept as generated.
usage: blender -b --factory-startup -P garment_refine.py -- <fit.blend> <out_dir> [clear_m] [radius_m]
env CUFF_PAST_WRIST (m, default 0.015), STRIP_INNER (1 / 0, default 1).
Writes <out_dir>/refined.blend, refine_result.json, fit_*.png, pen_*.png."""
import bpy, sys, os, json, math
import numpy as np
from mathutils import Vector, Matrix, Quaternion
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

a = sys.argv[sys.argv.index("--") + 1:]
SRC, OUT = a[0], a[1]
CLEAR = float(a[2]) if len(a) > 2 else 0.004
RADIUS = float(a[3]) if len(a) > 3 else 0.04
CORE = 0.02  # wall is up to ~1.5 cm thick (95th pct): both walls get the same push inside this distance
os.makedirs(OUT, exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=SRC)
body, gar = bpy.data.objects["BODY"], bpy.data.objects["GARMENT"]
res = {"clear_m": CLEAR, "radius_m": RADIUS, "core_m": CORE}

B = np.array([v.co[:] for v in body.data.vertices])
BN = np.array([v.normal[:] for v in body.data.vertices])
G = np.array([v.co[:] for v in gar.data.vertices])
gz0, gz1 = G[:, 2].min(), G[:, 2].max()


def axis_of(P):
    c = P.mean(0); u, s, vt = np.linalg.svd(P - c, full_matrices=False); d = vt[0]
    return c, d


# ---- 1. sleeves: follow the body's arm centreline (bent at the elbow), end the cuff at the wrist
CUFF_PAST_WRIST = float(os.environ.get("CUFF_PAST_WRIST", "0.015"))
K5 = np.array([1, 2, 3, 2, 1.]); K5 /= K5.sum()


def sm(a):
    return np.convolve(np.pad(a, 2, mode="edge"), K5, "valid")


def centerline(P, d, lo, hi, step=0.01, half=0.006):
    u = P @ d; us, cs, rs = [], [], []
    for t in np.arange(lo, hi + 1e-9, step):
        m = np.abs(u - t) < half
        if m.sum() < 6: continue
        c = P[m].mean(0); q = P[m] - c; q = q - np.outer(q @ d, d)
        us.append(t); cs.append(c); rs.append(np.linalg.norm(q, axis=1).mean())
    us = np.array(us); cs = np.stack([sm(np.array(cs)[:, k]) for k in range(3)], 1); rs = sm(np.array(rs))
    tg = np.gradient(cs, us, axis=0); tg /= np.linalg.norm(tg, axis=1)[:, None]
    return us, cs, rs, tg


def at(cl, u, which):
    us = cl[0]; arr = cl[which]
    if arr.ndim == 1: return np.interp(u, us, arr)
    out = np.stack([np.interp(u, us, arr[:, k]) for k in range(arr.shape[1])], -1)
    if which == 3: out /= np.linalg.norm(out, axis=-1, keepdims=True)
    return out


def rot_between(a, b):
    v = np.cross(a, b); c = float(a @ b); s = np.linalg.norm(v)
    if s < 1e-9: return np.eye(3)
    vx = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + vx + vx @ vx * ((1 - c) / s ** 2)


sleeves = {}
for side in (1, -1):
    bm_ = (B[:, 0] * side > 0.24) & (B[:, 0] * side < 0.42) & (B[:, 2] > gz0 - 0.05)
    _, d = axis_of(B[bm_])
    if d[2] > 0: d = -d  # points down the arm, towards the hand
    Ba = B[B[:, 0] * side > 0.21]; Ga = G[G[:, 0] * side > 0.24]
    u0 = float(np.median(G[np.abs(G[:, 0] * side - 0.22) < 0.01] @ d))
    us_end = float((G[G[:, 0] * side > 0.2] @ d).max())
    hand_tip = float((Ba @ d).max())
    clb_full = centerline(Ba, d, u0 - 0.03, hand_tip - 0.02)
    win = (clb_full[0] > hand_tip - 0.30) & (clb_full[0] < hand_tip - 0.08)
    u_w = float(clb_full[0][win][np.argmin(clb_full[2][win])])  # narrowest = wrist
    target = u_w + CUFF_PAST_WRIST
    clb = centerline(Ba[(Ba @ d) < target + 0.03], d, u0 - 0.03, target + 0.02)
    cls = centerline(Ga, d, u0 - 0.03, us_end)
    k = (target - u0) / (us_end - u0)
    x = G[:, 0] * side
    w = np.clip((x - 0.13) / (0.22 - 0.13), 0, 1); w = w * w * (3 - 2 * w)
    idx = np.nonzero(w > 0)[0]
    P = G[idx]; u = P @ d
    up = np.where(u > u0, u0 + (u - u0) * k, u)
    cs = at(cls, u, 1); ts = at(cls, u, 3); cb = at(clb, up, 1); tb = at(clb, up, 3)
    r = P - cs; ra = np.einsum("ij,ij->i", r, ts); rp = r - ts * ra[:, None]
    # tighten the cuff: last 10 cm, radius no more than body radius + 2.2 cm
    rs = at(cls, u, 2); rb = at(clb, up, 2)
    f = np.minimum(1.0, (rb + 0.022) / np.maximum(rs, 1e-4))
    ramp = np.clip((up - (target - 0.10)) / 0.06, 0, 1)
    f = 1 - ramp * (1 - f)
    new = np.empty_like(P)
    for n in range(len(P)):
        R = rot_between(ts[n], tb[n])
        new[n] = cb[n] + R @ (rp[n] * f[n]) + tb[n] * ra[n] * (k if u[n] > u0 else 1.0)
    # leave the shoulder as placed; the correction grows over the first 15 cm down the arm
    wu = np.clip((u - u0) / 0.15, 0, 1); wu = wu * wu * (3 - 2 * wu)
    wt = (w[idx] * wu)[:, None]
    G[idx] = P * (1 - wt) + new * wt
    sleeves["right" if side < 0 else "left"] = {"wrist_u": round(u_w, 4), "sleeve_end_u_before": round(us_end, 4),
        "target_end_u": round(target, 4), "length_scale": round(k, 4), "shoulder_u": round(u0, 4),
        "wrist_radius": round(float(np.interp(u_w, clb_full[0], clb_full[2])), 4),
        "cuff_radius_before": round(float(cls[2][-3]), 4)}
res["sleeves"] = sleeves
for i, v in enumerate(gar.data.vertices): v.co = Vector(G[i])
gar.data.update()

# ---- 0. strip the inner wall: faces whose normal looks at the skin (ray along the normal reaches the body
#         before any other garment face) are the lining side of Tripo's closed shell -> single-layer garment
STRIP = os.environ.get("STRIP_INNER", "1") == "1"
if STRIP:
    import bmesh
    dg = bpy.context.evaluated_depsgraph_get()
    bbvh = BVHTree.FromObject(body, dg)
    bm = bmesh.new(); bm.from_mesh(gar.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)  # glTF splits at UV seams; weld (UVs live on loops, kept)
    bm.faces.ensure_lookup_table()
    tmp = bpy.data.meshes.new("tmp"); bm.to_mesh(tmp)
    gbvh = BVHTree.FromPolygons([v.co for v in tmp.vertices], [q.vertices[:] for q in tmp.polygons])
    kill = []
    for f in bm.faces:
        c = f.calc_center_median()
        loc, nor, idx, dist = bbvh.find_nearest(c, 0.12)
        if loc is None or dist < 1e-6: continue
        d = (c - loc).normalized()  # from skin to this face, independent of face winding
        # inner wall = nothing between it and the skin, and another garment layer just outside it
        hin = gbvh.ray_cast(c - d * 1e-4, -d, dist)
        if hin[0] is not None: continue
        hout = gbvh.ray_cast(c + d * 1e-4, d, 0.03)
        if hout[0] is None: continue
        kill.append(f)
    bpy.data.meshes.remove(tmp)
    res["inner_faces_removed"] = len(kill); res["faces_before"] = len(bm.faces)
    bmesh.ops.delete(bm, geom=kill, context="FACES")
    loose = [v for v in bm.verts if not v.link_faces]
    bmesh.ops.delete(bm, geom=loose, context="VERTS")
    bm.to_mesh(gar.data); bm.free(); gar.data.update()
    res["faces_after"] = len(gar.data.polygons)

G = np.array([v.co[:] for v in gar.data.vertices])

# ---- 2. push-out
bvh = BVHTree.FromObject(body, bpy.context.evaluated_depsgraph_get())
edges = np.array([e.vertices[:] for e in gar.data.edges])
nV = len(G)
deg = np.bincount(edges.ravel(), minlength=nV).astype(float)


def required(G):
    req = np.zeros_like(G); n = 0
    for i, p in enumerate(G):
        loc, nor, idx, dist = bvh.find_nearest(Vector(p), 0.06)
        if loc is None: continue
        d = (Vector(p) - loc).dot(nor)
        if d < CLEAR:
            req[i] = np.array(nor[:]) * (CLEAR - d); n += 1
    return req, n


hist = []
for it in range(6):
    req, n = required(G)
    hist.append(n)
    if n == 0: break
    mag = np.linalg.norm(req, axis=1)
    kd = KDTree(nV)
    for i, p in enumerate(G): kd.insert(p, i)
    kd.balance()
    disp = np.zeros_like(G); dmag = np.zeros(nV)
    for i in np.nonzero(mag)[0]:
        for co, j, dist in kd.find_range(G[i], RADIUS):
            f = 1.0 if dist < CORE else (1 - (dist - CORE) / (RADIUS - CORE)) ** 2  # full push across the wall, fade beyond
            m = mag[i] * f
            if m > dmag[j]: dmag[j] = m; disp[j] = req[i] * f
    for _ in range(4):  # smooth along the mesh so the push has no creases
        acc = np.zeros_like(disp)
        np.add.at(acc, edges[:, 0], disp[edges[:, 1]]); np.add.at(acc, edges[:, 1], disp[edges[:, 0]])
        avg = acc / np.maximum(deg, 1)[:, None]
        disp = np.where(np.linalg.norm(avg, axis=1)[:, None] > np.linalg.norm(disp, axis=1)[:, None], avg, 0.5 * disp + 0.5 * avg)
    G = G + disp * 1.05
res["push_iterations_points_too_close"] = hist

for i, v in enumerate(gar.data.vertices): v.co = Vector(G[i])
gar.data.update()

# ---- measure (single layer, outward normals): skin point within 3 cm of the garment that lies on the
#      outer side of its nearest garment surface = skin showing through; also garment points inside / too close to skin
gb = BVHTree.FromPolygons([v.co for v in gar.data.vertices], [p.vertices[:] for p in gar.data.polygons])
gmin = G[:, 2].min(); gmax = G[:, 2].max()
cov = pen = 0; gaps = []; pen_idx = set()
for i, p in enumerate(B):
    if not (gmin - 0.02 < p[2] < gmax + 0.02): continue
    loc, nor, idx, dist = gb.find_nearest(Vector(p), 0.03)
    if loc is None: continue
    cov += 1
    if (Vector(p) - loc).dot(nor) > 0: pen += 1; pen_idx.add(i)
    else: gaps.append(dist)
gaps.sort()
gd = []
for p in G:
    loc, nor, idx, dist = bvh.find_nearest(Vector(p), 0.1)
    if loc is not None: gd.append((Vector(p) - loc).dot(nor))
gd = np.array(gd)
res.update({"skin_verts_near_garment": cov, "skin_verts_outside_garment": pen,
            "gap_m": {q: round(gaps[int(q * (len(gaps) - 1))], 4) for q in (0.05, 0.25, 0.5, 0.75, 0.95)} if gaps else None,
            "garment_verts_inside_skin": int((gd < 0).sum()), "garment_verts_closer_than_2mm": int((gd < 0.002).sum()),
            "garment_verts": int(len(G))})
ca = body.data.color_attributes.get("pen") or body.data.color_attributes.new("pen", "BYTE_COLOR", "POINT")
for i in range(len(body.data.vertices)):
    ca.data[i].color = (1, 0.05, 0.05, 1) if i in pen_idx else (0.75, 0.75, 0.75, 1)
json.dump(res, open(f"{OUT}/refine_result.json", "w"), indent=1)

sc = bpy.context.scene; cam = sc.camera
ctr = Vector((0, (B[:, 1].min() + B[:, 1].max()) / 2, (gmin + gmax) / 2 + 0.05))
for tag, mode, hide in (("fit", "TEXTURE", False), ("pen", "VERTEX", True)):
    gar.hide_render = hide; sc.display.shading.color_type = mode
    for view, loc in (("front", (0, -3, 0)), ("side", (3, 0, 0)), ("back", (0, 3, 0))):
        cam.location = ctr + Vector(loc)
        cam.rotation_euler = (ctr - cam.location).to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = f"{OUT}/{tag}_{view}.png"; bpy.ops.render.render(write_still=True)
gar.hide_render = False
bpy.ops.wm.save_as_mainfile(filepath=f"{OUT}/refined.blend")
print("REFINE_DONE", json.dumps(res))
