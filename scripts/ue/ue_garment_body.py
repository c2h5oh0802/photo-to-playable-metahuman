"""Headless UE 5.8, garment stage "body": export Epic's bodyShapeB source body (the body every parametric outfit is fitted on,
shipped with the MetaHuman Creator plugin) to a GLB for the Blender stages. Run through garment.py.
env GARM_BODY_GLB (GLB to write), GARM_OUT (result json)."""
import unreal, os, json, traceback

OUT_GLB = os.environ["GARM_BODY_GLB"]; OUT = os.environ["GARM_OUT"]
NAME = "bodyShapeB_CombinedSkelMesh"
PATH = f"/MetaHumanCharacter/Optional/Clothing/DefaultGarment/ClothAssets/bodyShapeB/Meshes/{NAME}.{NAME}"
res = {"ok": False, "asset": PATH, "glb": OUT_GLB}
try:
    a = unreal.load_asset(PATH)
    if a is None:
        raise RuntimeError(f"not found: {PATH} (is the MetaHumanCharacter plugin enabled?)")
    os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
    t = unreal.AssetExportTask()
    t.object = a; t.filename = OUT_GLB; t.automated = True; t.prompt = False; t.replace_identical = True
    t.exporter = unreal.GLTFSkeletalMeshExporter()
    o = unreal.GLTFExportOptions(); o.default_level_of_detail = 0; o.bake_material_inputs = unreal.GLTFMaterialBakeMode.DISABLED
    o.export_morph_targets = False; o.export_animation_sequences = False
    t.options = o
    ok = unreal.Exporter.run_asset_export_task(t)
    res["size"] = os.path.getsize(OUT_GLB) if os.path.isfile(OUT_GLB) else 0
    res["ok"] = bool(ok) and res["size"] > 100000
except Exception as e:
    res["error"] = str(e); res["trace"] = traceback.format_exc()
json.dump(res, open(OUT, "w"), indent=1)
unreal.log_warning("[GARM] " + json.dumps(res))
unreal.SystemLibrary.quit_editor()
