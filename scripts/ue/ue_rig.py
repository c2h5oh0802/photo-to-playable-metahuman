"""UE 5.8: Epic cloud auto-rig of the conformed character, then export the geometry (skeletal meshes) to <rig_pkg>.
DNA / FBX files are only written when cfg['rig']['export_dna'] / ['export_fbx'] are true (diagnostics, not needed by later stages).
Run through run.py (env MHP_CONFIG, MHP_SCRIPTS)."""
import unreal, os, sys, traceback, time
sys.path.insert(0, os.environ["MHP_SCRIPTS"])
import mhp_common as C

cfg = C.load(); P = C.derive(cfg)
S = C.Stage("rig", P, unreal.log_warning)
L = S.L
rc = cfg.get("rig", {})
CHAR, RIGPKG, RIGOUT = P["char_path"], P["rig_pkg"], P["rig_out"]
try:
    os.makedirs(RIGOUT, exist_ok=True)
    sub = unreal.get_editor_subsystem(unreal.MetaHumanCharacterEditorSubsystem)
    ch = unreal.load_asset(CHAR)
    L(f"char {ch}")
    if ch is None: raise RuntimeError("character asset not found: " + CHAR)
    if not sub.try_add_object_to_edit(ch): raise RuntimeError("cannot edit")
    try:
        r = unreal.MetaHumanCharacterAutoRiggingRequestParams()
        r.blocking = True
        r.report_progress = False
        r.rig_type = unreal.MetaHumanRigType.JOINTS_AND_BLEND_SHAPES
        t0 = time.time()
        L("request auto rig")
        out = sub.request_auto_rigging(ch, r)
        L(f"returned {out} after {time.time()-t0:.1f}s")
        S.info["autorig_seconds"] = round(time.time() - t0, 1)
        g = unreal.MetaHumanGeometryExportParams(); g.project_path = RIGPKG
        g.head_skeletal_mesh = True; g.body_skeletal_mesh = True; g.overwrite_existing_assets = True
        unreal.MetaHumanCharacterExportBlueprintLibrary.export_geometry(ch, g)
        if rc.get("export_dna", False):
            dn = unreal.MetaHumanDNAExportParams(); dn.project_path = RIGPKG; dn.external_path = RIGOUT
            dn.dna_head = True; dn.dna_body = True; dn.overwrite_existing_assets = True
            unreal.MetaHumanCharacterExportBlueprintLibrary.export_dna(ch, dn)
        L("exports called")
    finally:
        if sub.is_object_added_for_editing(ch): sub.remove_object_to_edit(ch)
    unreal.EditorAssetLibrary.save_asset(CHAR, only_if_is_dirty=False)
    head_morphs = 0
    for a in unreal.EditorAssetLibrary.list_assets(RIGPKG, recursive=True):
        obj = unreal.load_asset(a); L(f"asset {a} {type(obj).__name__}")
        if isinstance(obj, unreal.SkeletalMesh):
            n = len(obj.get_all_morph_target_names())
            L(f"  morphs {n}")
            if a.split("/")[-1].split(".")[0].endswith("_Head"): head_morphs = n
            if rc.get("export_fbx", False):
                t = unreal.AssetExportTask(); t.object = obj; t.filename = os.path.join(RIGOUT, "rigged_" + obj.get_name() + ".fbx")
                t.automated = True; t.prompt = False; t.replace_identical = True; t.options = unreal.FbxExportOption()
                L(f"  fbx {unreal.Exporter.run_asset_export_task(t)}")
    unreal.EditorAssetLibrary.save_directory(RIGPKG)
    S.info["head_morphs"] = head_morphs
    expect = rc.get("expect_head_morphs", 858)  # 858 was the head morph count of the #75n character (UE 5.8); 0 in the config turns the exact check off
    S.ok = head_morphs > 0 and (not expect or head_morphs == expect)
    if not S.ok: L(f"rig check failed: head morphs {head_morphs}, expected {expect}")
except Exception:
    S.ok = False
    L("EXC " + traceback.format_exc())
L("END")
S.finish()
unreal.SystemLibrary.quit_editor()
