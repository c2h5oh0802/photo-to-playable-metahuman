"""Blender: measure the crown and chin (menton) heights of a prepared bald head .blend (feeds mh_export.py: MHE_CROWN / MHE_CHIN).
usage: blender -b --factory-startup head_prep.blend -P bl_measure.py -- out.json

crown = highest vertex. chin = on the midline slice profile (a thin strip around x = 0, front half of the model only), start at the nose
(most forward slice in the 35%-65% height band) and walk down; the chin is the last slice before the front edge jumps back by more than 8% of the
crown height (= the underside of the jaw meeting the neck). Slices with no front vertex are skipped. A head cut off right under the chin has no such
jump: then the chin is the lowest vertex.
It also renders <out>_side.png and <out>_front.png with the crown (red) and chin (blue) lines: LOOK AT THEM. The blue line must touch the bottom of the
chin; the ratio check below is too loose to catch a chin found at the lips.
The result is a heuristic. Checked on 3 heads (Blender units, crown ~1): #75 chin 0.201 (hand-measured 0.197); an older test head 0.2525; a male head from
Tripo whose first version of this script stopped at the lower lip (0.3346 instead of ~0.229) because a sparse midline left a slice with only a vertex from
the back of the neck. An error of 0.01 changes the head scale by about 1.3%."""
import bpy, sys, json, os
import numpy as np
import mathutils

out = sys.argv[sys.argv.index("--") + 1]
meshes = [x for x in bpy.context.scene.objects if x.type == 'MESH']
o = max(meshes, key=lambda x: len(x.data.polygons))
me = o.data
co = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
M = np.array(o.matrix_world); co = (M[:3, :3] @ co.T).T + M[:3, 3]
crown = float(co[:, 2].max()); zmin = float(co[:, 2].min())
ymid = float((co[:, 1].min() + co[:, 1].max()) / 2)        # the face looks toward -y: keep the front half only (a back-of-neck vertex must never count as 'front')
strip = 0.009 * crown                                       # strip half width, relative to the model (the decimated mesh is sparse on the midline)
mid = co[(np.abs(co[:, 0]) < strip) & (co[:, 1] < ymid)]
step, half = 0.0025, 0.005
zs = np.arange(crown, zmin, -step)
front = []
for z in zs:
    s = mid[(mid[:, 2] >= z - half) & (mid[:, 2] < z + half)]
    front.append(float(s[:, 1].min()) if len(s) else None)
band = [(f, z) for f, z in zip(front, zs) if f is not None and 0.35 * crown <= z <= 0.65 * crown]
if not band:
    raise SystemExit("MEASURE FAILED: no midline vertices in the nose band; set input.crown_z / chin_z by hand")
nose_f, nose_z = min(band)
method, chin = "zmin", zmin
prev_z, prev_f = nose_z, nose_f
for z, f in zip(zs, front):
    if z >= nose_z or f is None:
        continue
    if f - prev_f > 0.08 * crown:
        method, chin = "jump", prev_z
        break
    prev_z, prev_f = z, f
ratio = (crown - chin) / crown
res = {"crown_z": round(crown, 4), "chin_z": round(float(chin), 4), "nose_z": round(float(nose_z), 4), "zmin": round(zmin, 4),
       "method": method, "head_height_ratio": round(ratio, 3)}
if not 0.6 <= ratio <= 0.9:
    res["warning"] = "head height ratio outside 0.6-0.9: check the result, or set input.crown_z / chin_z by hand"
json.dump(res, open(out, "w"), indent=1)
print("MEASURE", json.dumps(res))

# check images: crown line red, chin line blue (the objects are added to the open scene only, the .blend is not saved)
try:
    bb = [o.matrix_world @ mathutils.Vector(c) for c in o.bound_box]
    mn = [min(v[i] for v in bb) for i in range(3)]; mx = [max(v[i] for v in bb) for i in range(3)]
    cx, cy = (mn[0] + mx[0]) / 2, (mn[1] + mx[1]) / 2
    for name, z, col in (("L_crown", crown, (1, 0, 0, 1)), ("L_chin", float(chin), (0, 0.3, 1, 1))):
        bpy.ops.mesh.primitive_cube_add(location=(cx, cy, z))
        c = bpy.context.active_object; c.name = name; c.scale = ((mx[0] - mn[0]) / 2 * 1.05, (mx[1] - mn[1]) / 2 * 1.05, 0.0015 * (mx[2] - mn[2])); c.color = col
    sc = bpy.context.scene
    sc.render.engine = 'BLENDER_WORKBENCH'
    sc.display.shading.light = 'STUDIO'; sc.display.shading.color_type = 'OBJECT'
    sc.render.resolution_x = 900; sc.render.resolution_y = 1100
    cam = bpy.data.cameras.new("mcam"); cam.type = 'ORTHO'; cam.ortho_scale = (mx[2] - mn[2]) * 1.15
    co_ = bpy.data.objects.new("mcam", cam); sc.collection.objects.link(co_); sc.camera = co_
    cz = (mn[2] + mx[2]) / 2
    base = os.path.splitext(out)[0]
    for tag, loc, rot in (("side", (mx[0] + 5, cy, cz), (1.5708, 0, 1.5708)), ("front", (cx, mn[1] - 5, cz), (1.5708, 0, 0))):
        co_.location = loc; co_.rotation_euler = rot
        sc.render.filepath = f"{base}_{tag}.png"; bpy.ops.render.render(write_still=True)
    print("MEASURE check images", base + "_side.png", base + "_front.png")
except Exception as e:
    print("MEASURE check images failed:", e)
