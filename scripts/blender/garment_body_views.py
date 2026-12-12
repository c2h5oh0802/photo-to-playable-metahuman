"""Blender 4.3 headless: front / side / back picture of bodyShapeB (orthographic, grey clay) in one image.
Give this image to the image generator and ask for the garment drawn on the body: the garment then comes out
in the pose and proportions it is fitted to later (see docs/garments.md).
usage: blender -b --factory-startup -P garment_body_views.py -- <body.glb> <out.png> <result.json>"""
import bpy, sys, os, json
import numpy as np
from mathutils import Vector

a = sys.argv[sys.argv.index("--") + 1:]
BODY, OUT, RES = a[0], a[1], a[2]
VW, VH = 768, 1024
res = {"ok": False}
try:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=BODY)
    for o in [o for o in bpy.context.scene.objects if o.type == "MESH" and o.name.startswith("Icosphere")]:
        bpy.data.objects.remove(o)
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    if not meshes:
        raise RuntimeError(f"no mesh in {BODY}")
    pts = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    ctr, size = (mn + mx) / 2, mx - mn

    sc = bpy.context.scene
    sc.render.engine = "BLENDER_WORKBENCH"
    sc.display.shading.light = "STUDIO"
    sc.display.shading.color_type = "SINGLE"
    sc.display.shading.single_color = (0.8, 0.8, 0.8)
    sc.render.resolution_x, sc.render.resolution_y = VW, VH
    sc.render.film_transparent = False
    sc.world = bpy.data.worlds.new("w")
    sc.world.color = (1, 1, 1)
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = max(size) * 1.08
    d = max(size) * 3
    tmp = os.path.splitext(OUT)[0]
    parts = []
    # glTF +Y up -> Blender Z up; bodyShapeB faces -Y
    for view, loc in (("front", (0, -d, 0)), ("side", (d, 0, 0)), ("back", (0, d, 0))):
        cam.location = ctr + Vector(loc)
        cam.rotation_euler = (ctr - cam.location).to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = f"{tmp}_{view}.png"
        bpy.ops.render.render(write_still=True)
        img = bpy.data.images.load(sc.render.filepath)
        parts.append(np.array(img.pixels[:], dtype=np.float32).reshape(VH, VW, 4))
        bpy.data.images.remove(img)
        os.remove(sc.render.filepath)
    sheet = bpy.data.images.new("sheet", VW * 3, VH, alpha=True)
    sheet.pixels = np.concatenate(parts, axis=1).ravel()
    sheet.filepath_raw = OUT
    sheet.file_format = "PNG"
    sheet.save()
    res = {"ok": True, "image": OUT, "size": [VW * 3, VH], "height_m": round(size.z, 4), "width_m": round(size.x, 4)}
except Exception as e:
    res = {"ok": False, "error": repr(e)}
json.dump(res, open(RES, "w"), indent=1)
print("GARM_VIEWS", json.dumps(res))
