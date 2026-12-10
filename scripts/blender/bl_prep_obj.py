"""Blender: clean bald head OBJ -> decimated .blend for mh_export.py. args: in.obj out.blend target_faces"""
import bpy, sys
a = sys.argv[sys.argv.index("--") + 1:]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.wm.obj_import(filepath=a[0])
o = [x for x in bpy.data.objects if x.type == 'MESH'][0]
bpy.context.view_layer.objects.active = o; o.select_set(True)
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
m = o.modifiers.new("dec", 'DECIMATE'); m.ratio = min(1.0, float(a[2]) / len(o.data.polygons))
bpy.ops.object.modifier_apply(modifier="dec")
print("PREP faces", len(o.data.polygons), "verts", len(o.data.vertices), "imgs", [i.name for i in bpy.data.images])
bpy.ops.wm.save_as_mainfile(filepath=a[1])
