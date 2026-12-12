"""Blender 4.3 headless, garment stage "place": put a generated garment GLB (e.g. from Tripo) on Epic's bodyShapeB source body, rigidly
(rotate about Z, uniform scale, move), measure how it covers the body, render checks. Run through garment.py.
usage: blender -b --factory-startup -P garment_place.py -- <body.glb> <garment.glb> <out_dir> <params.json>
params.json: {"width_m": .., "top_z": .., "center_x": 0, "rot_z_deg": 0, "y_search": [-0.12, 0.12, 0.004]}
  width_m   full width of the garment (left sleeve end to right sleeve end) in metres once it is on the body
  top_z     height of the collar top above the floor in metres (bodyShapeB is 1.70 m tall)
  y_search  front/back offsets tried [from, to, step]; the one with the fewest skin crossings among those covering >= 85 % wins
Writes <out_dir>/fit.blend (objects BODY, GARMENT), fit_result.json, fit_*.png (garment), pen_*.png (red = skin crosses the garment wall)."""
import bpy, bmesh, sys, os, json, math
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

a = sys.argv[sys.argv.index("--") + 1:]
BODY, GAR, OUT, PAR = a[0], a[1], a[2], json.load(open(a[3]))
os.makedirs(OUT, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)


def imp(path):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    new = [o for o in bpy.data.objects if o not in before]
    for o in [o for o in new if o.type == "MESH" and o.name.startswith("Icosphere")]:
        new.remove(o); bpy.data.objects.remove(o)
    return [o for o in new if o.type == "MESH"]


def bake_world(objs, name):
    """one mesh object with world transforms applied, parents/armatures removed"""
    bm = bmesh.new()
    mats = []
    for o in objs:
        dg = bpy.context.evaluated_depsgraph_get()
        me = o.evaluated_get(dg).to_mesh()
        me.transform(o.matrix_world)
        off = len(mats); mats += list(o.data.materials)
        tmp = bmesh.new(); tmp.from_mesh(me)
        for f in tmp.faces: f.material_index += off
        tmp.to_mesh(me); bm.from_mesh(me)
        o.evaluated_get(dg).to_mesh_clear(); tmp.free()
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for m in mats: me.materials.append(m)
    ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob)
    return ob


body_src = imp(BODY)
body = bake_world(body_src, "BODY")
gar_src = imp(GAR)
gar = bake_world(gar_src, "GARMENT")
for o in list(bpy.data.objects):
    if o not in (body, gar): bpy.data.objects.remove(o)


def bbox(ob):
    vs = [v.co for v in ob.data.vertices]
    return Vector((min(v.x for v in vs), min(v.y for v in vs), min(v.z for v in vs))), Vector((max(v.x for v in vs), max(v.y for v in vs), max(v.z for v in vs)))


res = {"params": PAR}
bmn, bmx = bbox(body); gmn, gmx = bbox(gar)
res["body_bbox"] = [list(bmn), list(bmx)]; res["garment_bbox_raw"] = [list(gmn), list(gmx)]

# scale and place: width from the reference image, top of collar at top_z, centred in x
if PAR.get("rot_z_deg"):
    gar.data.transform(Matrix.Rotation(math.radians(PAR["rot_z_deg"]), 4, "Z")); gmn, gmx = bbox(gar)
s = PAR["width_m"] / (gmx.x - gmn.x)
gar.data.transform(Matrix.Scale(s, 4))
gmn, gmx = bbox(gar)
gar.data.transform(Matrix.Translation(Vector((PAR["center_x"] - (gmn.x + gmx.x) / 2, 0, PAR["top_z"] - gmx.z))))
gmn, gmx = bbox(gar)
res["scale"] = s

# body vertices the garment should cover: z between hem and collar top, and ray along the vertex normal hits the garment
bv = [(body.matrix_world @ v.co, (body.matrix_world.to_3x3() @ v.normal).normalized()) for v in body.data.vertices]
cand = [(p, n) for p, n in bv if gmn.z - 0.02 < p.z < gmx.z + 0.02]


def measure(dy, detail=False):
    gb = BVHTree.FromPolygons([v.co + Vector((0, dy, 0)) for v in gar.data.vertices], [p.vertices[:] for p in gar.data.polygons])
    covered = pen = 0; gaps = []; thick = []; pen_pts = []
    for p, n in cand:
        hit = gb.ray_cast(p + n * 1e-4, n, 0.25)
        if hit[0] is None: continue
        covered += 1
        if n.dot(hit[1]) > 0:  # first surface seen from the skin faces away -> skin is inside the shell wall or outside the garment
            pen += 1; pen_pts.append(p); continue
        gaps.append(hit[3])
        if detail:  # wall thickness: next surface after the inner wall
            h2 = gb.ray_cast(hit[0] + n * 1e-4, n, 0.1)
            if h2[0] is not None and n.dot(h2[1]) > 0: thick.append(h2[3])
    return covered, pen, gaps, thick, pen_pts


lo, hi, st = PAR.get("y_search", [-0.12, 0.12, 0.002])
best = None; scan = []
y = lo
while y <= hi + 1e-9:
    c, p, g, _, _ = measure(y)
    scan.append([round(y, 4), c, p])
    y += st
res["y_scan"] = scan
# keep offsets where the garment covers at least 85 % of the best coverage, then take the fewest crossings
cmax = max(r[1] for r in scan)
ok = [r for r in scan if r[1] >= 0.85 * cmax]
dy = min(ok, key=lambda r: r[2] / r[1])[0]
if abs(dy - lo) < 1e-6 or abs(dy - scan[-1][0]) < 1e-6:  # the best offset may lie beyond the searched range
    res["warning"] = f"front/back offset {dy} is at an end of y_search: widen y_search and check fit_side.png"
    print("WARNING", res["warning"])
gar.data.transform(Matrix.Translation(Vector((0, dy, 0))))
c, p, gaps, thick, pen_pts = measure(0, detail=True)


def pct(xs, q):
    xs = sorted(xs); return round(xs[min(len(xs) - 1, int(q * len(xs)))], 4) if xs else None


res.update({"dy": dy, "covered_body_verts": c, "penetrating_body_verts": p,
            "gap_m": {q: pct(gaps, q) for q in (0.05, 0.25, 0.5, 0.75, 0.95)},
            "wall_thickness_m": {q: pct(thick, q) for q in (0.05, 0.25, 0.5, 0.75, 0.95)}, "wall_samples": len(thick),
            "garment_bbox_fitted": [list(v) for v in bbox(gar)],
            "garment_verts": len(gar.data.vertices), "garment_faces": len(gar.data.polygons)})
# where the penetrations are (z bands, side)
bands = {}
for q in pen_pts:
    k = f"z{round(q.z, 1):.1f}_{'arm' if abs(q.x) > 0.17 else 'torso'}"
    bands[k] = bands.get(k, 0) + 1
res["penetration_bands"] = dict(sorted(bands.items()))

# colour body: red where the garment wall is crossed
ca = body.data.color_attributes.new("pen", "BYTE_COLOR", "POINT")
penset = {tuple(round(x, 5) for x in q) for q in pen_pts}
for i, v in enumerate(body.data.vertices):
    hitp = tuple(round(x, 5) for x in (body.matrix_world @ v.co)) in penset
    ca.data[i].color = (1, 0.05, 0.05, 1) if hitp else (0.75, 0.75, 0.75, 1)
json.dump(res, open(f"{OUT}/fit_result.json", "w"), indent=1)

# renders
sc = bpy.context.scene
sc.render.engine = "BLENDER_WORKBENCH"
sc.display.shading.light = "STUDIO"
sc.render.resolution_x, sc.render.resolution_y = 900, 1000
sc.world = bpy.data.worlds.new("w"); sc.world.color = (1, 1, 1)
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
cam.data.type = "ORTHO"
ctr = Vector((0, (bmn.y + bmx.y) / 2, (gmn.z + gmx.z) / 2 + 0.05)); cam.data.ortho_scale = 1.15


def shoot(tag):
    for view, loc in (("front", (0, -3, 0)), ("side", (3, 0, 0)), ("back", (0, 3, 0))):
        cam.location = ctr + Vector(loc)
        cam.rotation_euler = (ctr - cam.location).to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = f"{OUT}/{tag}_{view}.png"
        bpy.ops.render.render(write_still=True)


sc.display.shading.color_type = "TEXTURE"; shoot("fit")
gar.hide_render = True
sc.display.shading.color_type = "VERTEX"; shoot("pen")
gar.hide_render = False
bpy.ops.wm.save_as_mainfile(filepath=f"{OUT}/fit.blend")
print("FIT_DONE", json.dumps({k: res[k] for k in ("scale", "dy", "covered_body_verts", "penetrating_body_verts", "gap_m", "wall_thickness_m")}))
