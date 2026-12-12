"""Blender 4.3 headless, garment stage "export": write the refined garment as a GLB for Unreal. Run through garment.py.
UE draws one side of a face only: every face is turned to point away from the body (the generated shell, once its inner wall is
gone, has mixed winding). The UE outfit stage also makes the materials two-sided, so the inside of the collar and cuffs shows.
usage: blender -b --factory-startup -P garment_export.py -- <refined.blend> <out.glb> <result.json>"""
import bpy, sys, json, bmesh
from mathutils.bvhtree import BVHTree

a = sys.argv[sys.argv.index("--") + 1:]
bpy.ops.wm.open_mainfile(filepath=a[0])
g = bpy.data.objects["GARMENT"]
body = bpy.data.objects["BODY"]
bvh = BVHTree.FromObject(body, bpy.context.evaluated_depsgraph_get())
bm = bmesh.new(); bm.from_mesh(g.data); flip = []
for f in bm.faces:
    c = f.calc_center_median(); loc, nor, idx, d = bvh.find_nearest(c, 0.5)
    if loc is not None and (c - loc).dot(f.normal) < 0: flip.append(f)
bmesh.ops.reverse_faces(bm, faces=flip, flip_multires=False)
bm.to_mesh(g.data); bm.free(); g.data.update()
for o in bpy.data.objects: o.select_set(o is g)
bpy.context.view_layer.objects.active = g
info = {"ok": True, "flipped_faces": len(flip), "mats": [m.name if m else None for m in g.data.materials], "verts": len(g.data.vertices),
        "faces": len(g.data.polygons), "uv": [u.name for u in g.data.uv_layers],
        "bbox_min": [min(v.co[i] for v in g.data.vertices) for i in range(3)], "bbox_max": [max(v.co[i] for v in g.data.vertices) for i in range(3)]}
bpy.ops.export_scene.gltf(filepath=a[1], export_format="GLB", use_selection=True, export_apply=True, export_yup=True, export_animations=False,
                          export_skins=False, export_morph=False)
json.dump(info, open(a[2], "w"), indent=1)
print("EXPORT", json.dumps(info))
