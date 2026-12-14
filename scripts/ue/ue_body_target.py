"""UE 5.8, conform stage, first step when conform.body_mesh is set: export that full-body mesh (static or skeletal, in the UE project) to
<work>/mh/body_target.glb, so bl_body_fit.py can place the head on its neck. Run through run.py (env MHP_CONFIG, MHP_SCRIPTS)."""
import unreal, os, sys, traceback
sys.path.insert(0, os.environ["MHP_SCRIPTS"])
import mhp_common as C

cfg = C.load(); P = C.derive(cfg)
S = C.Stage("body_target", P, unreal.log_warning)
L = S.L
try:
    path = cfg["conform"]["body_mesh"]
    a = unreal.load_asset(path)
    if a is None:
        raise RuntimeError(f"conform.body_mesh not found in the project: {path}")
    out = f"{P['mh']}/body_target.glb"
    os.makedirs(P["mh"], exist_ok=True)
    t = unreal.AssetExportTask(); t.object = a; t.filename = out; t.automated = True; t.prompt = False; t.replace_identical = True
    t.exporter = unreal.GLTFSkeletalMeshExporter() if isinstance(a, unreal.SkeletalMesh) else unreal.GLTFStaticMeshExporter()
    o = unreal.GLTFExportOptions(); o.default_level_of_detail = 0; o.bake_material_inputs = unreal.GLTFMaterialBakeMode.DISABLED
    o.export_morph_targets = False; o.export_animation_sequences = False
    t.options = o
    ok = unreal.Exporter.run_asset_export_task(t)
    S.info = {"asset": path, "glb": out, "bytes": os.path.getsize(out) if os.path.isfile(out) else 0}
    if isinstance(a, unreal.StaticMesh) and a.get_editor_property("nanite_settings").enabled:
        # measured 2026-12-14: with Nanite on, the glTF export holds only the coarse fallback mesh (10,654 of the body's triangles), which
        # places the head less precisely and leaves conform.body_detail little to transfer. glTF import turns Nanite on by default.
        S.info["warning"] = "Nanite is on for the body mesh: the export is its coarse fallback mesh. Turn Nanite off on the asset."
        L("WARNING " + S.info["warning"])
    S.ok = bool(ok) and S.info["bytes"] > 1000
    L(f"export {S.info}")
except Exception:
    L("EXC " + traceback.format_exc())
S.finish()
unreal.SystemLibrary.quit_editor()
