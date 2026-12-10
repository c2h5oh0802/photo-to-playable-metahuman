"""Blender: from prepared head .blend, write (1) unlit front portrait with known camera,
(2) head verts/tris in UE coords (cm, left-handed, face toward +Y), (3) camera params json."""
import bpy, sys, os, json, math, numpy as np
from mathutils import Vector
argv = sys.argv[sys.argv.index("--")+1:]
out = argv[0]; os.makedirs(out, exist_ok=True)
if "MHE_CROWN" not in os.environ or "MHE_CHIN" not in os.environ:
    raise SystemExit("set env MHE_CROWN and MHE_CHIN (run.py does this from bl_measure.py or the config)")
CROWN_Z, CHIN_Z = float(os.environ["MHE_CROWN"]), float(os.environ["MHE_CHIN"])  # blender units: crown height and chin (menton) height
S = 23.0 / (CROWN_Z - CHIN_Z)        # cm per blender unit (crown-to-chin = 23 cm)
UE_CROWN = 172.0                     # cm, crown height in UE
def to_ue(p):  # blender (x,y,z) -> UE (x,y,z)
    return (p[0]*S, -p[1]*S, (p[2]-CROWN_Z)*S + UE_CROWN)
sc = bpy.context.scene
o = [x for x in sc.objects if x.type == 'MESH'][0]
for x in list(sc.objects):
    if x.type != 'MESH': bpy.data.objects.remove(x)
# lighter mesh for conform
bpy.context.view_layer.objects.active = o; o.select_set(True)
dup = o.copy(); dup.data = o.data.copy(); sc.collection.objects.link(dup)
m = dup.modifiers.new("d", 'DECIMATE'); m.ratio = 0.25
bpy.context.view_layer.objects.active = dup
bpy.ops.object.modifier_apply(modifier="d")
bpy.ops.object.mode_set(mode='OBJECT')
me = dup.data
me.calc_loop_triangles()
co = np.empty(len(me.vertices)*3, np.float32); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
tri = np.empty(len(me.loop_triangles)*3, np.int32); me.loop_triangles.foreach_get("vertices", tri)
ue = np.stack([co[:, 0]*S, -co[:, 1]*S, (co[:, 2]-CROWN_Z)*S + UE_CROWN], 1)
with open(os.path.join(out, "head_ue.txt"), "w") as f:
    f.write(f"{len(ue)} {len(tri)//3}\n")
    f.write(" ".join(f"{v:.4f}" for v in ue.ravel())); f.write("\n")
    f.write(" ".join(str(int(i)) for i in tri)); f.write("\n")
print("conform mesh verts", len(ue), "tris", len(tri)//3)
bpy.data.objects.remove(dup)
# unlit portrait
mat = o.data.materials[0]
nt = mat.node_tree
imgs = [n for n in nt.nodes if n.type == 'TEX_IMAGE' and n.image]
tex = next((n for n in imgs if 'basecolor' in n.image.name.lower()), imgs[0])  # the base colour map; falls back to the first image node
outn = next(n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL')
em = nt.nodes.new('ShaderNodeEmission'); nt.links.new(tex.outputs[0], em.inputs[0])
nt.links.new(em.outputs[0], outn.inputs[0])
sc.render.engine = 'BLENDER_EEVEE_NEXT'
sc.view_settings.view_transform = 'Standard'
RES = 1024
sc.render.resolution_x = RES; sc.render.resolution_y = RES
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.25, 0.25, 0.25, 1)
FOV = 20.0
zc = (CROWN_Z + CHIN_Z) / 2 + 0.02
D = 0.55 / math.tan(math.radians(FOV / 2))
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
cam.data.sensor_fit = 'HORIZONTAL'; cam.data.angle = math.radians(FOV)
cam.location = (0, -D, zc); cam.rotation_euler = (math.radians(90), 0, 0)
sc.render.filepath = os.path.join(out, "portrait.png")
bpy.ops.render.render(write_still=True)
camue = to_ue((0, -D, zc))
json.dump({"location": camue, "rotation": {"pitch": 0, "yaw": -90, "roll": 0}, "fov": FOV, "res": RES,
           "scale_cm_per_unit": S}, open(os.path.join(out, "camera.json"), "w"), indent=1)
print("camera UE", camue, "DONE")
