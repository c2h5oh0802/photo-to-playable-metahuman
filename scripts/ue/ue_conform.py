"""UE 5.8: conform a MetaHumanCharacter to a head-only mesh (adapted from the engine's
example_conform_from_custom_mesh.py, HeadOnly instead of Combined).
Reads <work>/mh/{portrait.png, camera.json, head_ue.txt}; creates <char_pkg>/MHC_<name>. Run through run.py (env MHP_CONFIG, MHP_SCRIPTS).
Config conform.body_constraints (optional, name -> value, applied after the head solve) sets the body shape, e.g. {"Masculine/Feminine": -1.5, "Height": 178} for a male."""
import unreal, json, os, sys, traceback
sys.path.insert(0, os.environ["MHP_SCRIPTS"])
import mhp_common as C

cfg = C.load(); P = C.derive(cfg)
S = C.Stage("conform", P, unreal.log_warning)
L = S.L
D, PKG, NAME = P["mh"], P["char_pkg"], P["char_name"]
try:
    sub = unreal.get_editor_subsystem(unreal.MetaHumanCharacterEditorSubsystem)
    L(f"subsystem {sub}")
    cam = json.load(open(os.path.join(D, "camera.json")))
    size, pixels = unreal.PromotedFrameUtils.get_promoted_frame_as_pixel_array_from_disk(os.path.join(D, "portrait.png"))
    L(f"image {size.x}x{size.y} pixels {len(pixels)}")
    res = sub.track_face_landmarks_from_image(pixels, size.x, size.y)
    if isinstance(res, tuple) and len(res) == 1: res = res[0]
    L(f"track result type {type(res)}")
    curves = res if (res and hasattr(res, "items")) else None
    if not curves:
        raise RuntimeError("no landmarks (the face tracker found no face in portrait.png)")
    dump = {k: [[p.x, p.y] for p in v.tracking_points] for k, v in curves.items()}
    json.dump(dump, open(os.path.join(D, "landmarks.json"), "w"))
    L(f"curves {len(dump)}: {sorted(dump)[:40]}")
    S.info["landmark_curves"] = len(dump)
    # head mesh
    lines = open(os.path.join(D, "head_ue.txt")).read().split("\n")
    nv, nt = map(int, lines[0].split())
    f = list(map(float, lines[1].split())); idx = list(map(int, lines[2].split()))
    verts = [unreal.Vector3f(f[3*i], f[3*i+1], f[3*i+2]) for i in range(nv)]
    L(f"head verts {len(verts)} tris {len(idx)//3}")
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    path = f"{PKG}/{NAME}"
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        unreal.EditorAssetLibrary.delete_asset(path)
    ch = tools.create_asset(asset_name=NAME, package_path=PKG, asset_class=unreal.MetaHumanCharacter,
                            factory=unreal.new_object(type=unreal.MetaHumanCharacterFactoryNew))
    L(f"character {ch}")
    if not sub.try_add_object_to_edit(ch):
        raise RuntimeError("cannot edit character")
    try:
        p = unreal.ConformTargetParams()
        p.conform_target_mesh.target_parts_type = unreal.TargetPartsType.HEAD_ONLY
        p.conform_target_mesh.head_vertices = verts
        p.conform_target_mesh.head_vertex_indices = idx
        p.estimate_body_joints_from_mesh = False
        p.auto_solve = True
        p.body_conform_solve_settings.pipeline_name = "head_only"
        vi = unreal.MinimalViewInfo()
        lc = cam["location"]
        vi.location = unreal.Vector(lc[0], lc[1], lc[2])
        vi.rotation = unreal.Rotator(pitch=0.0, yaw=-90.0, roll=0.0)
        vi.fov = float(cam["fov"]); vi.aspect_ratio = 1.0
        vi.projection_mode = unreal.CameraProjectionMode.PERSPECTIVE
        p.curve_tracking_points = curves
        p.camera_view_info = vi
        p.image_size = size
        key = unreal.MetaHumanCharacterTargetMeshKey()
        L("conform start")
        ok = sub.conform_to_target_meshes(ch, key, p)
        L(f"conform result {ok}")
        if ok:
            dn = unreal.MetaHumanPosedDNAExportParams()
            dn.target_mesh_key = key
            dn.project_path = PKG
            dn.external_path = D
            dn.asset_name = NAME + "_Posed"
            dn.overwrite_existing_assets = True
            unreal.MetaHumanCharacterExportBlueprintLibrary.export_posed_dna(ch, dn)
            L("posed dna exported")
            sub.commit_posed_state_as_a_pose(ch, key)
            # Optional body shape (config conform.body_constraints, e.g. {"Masculine/Feminine": -1.5, "Height": 178}). It must come AFTER the solve:
            # the head solve re-estimates the whole body (measured 2026-12-10: a body set before it, or a fixed-body template, was overwritten), and the
            # change only reaches the saved asset through commit_body_state. Sliders are the engine's body constraints; negative Masculine/Feminine = male.
            bc = (cfg.get("conform") or {}).get("body_constraints")
            if bc:
                cs = list(sub.get_body_constraints(ch))
                names = [str(x.name) for x in cs]
                bad = [k for k in bc if k not in names]
                if bad: raise RuntimeError(f"conform.body_constraints: unknown {bad}; valid: {names}")
                for x in cs:
                    if str(x.name) in bc:
                        x.set_editor_property("is_active", True); x.set_editor_property("target_measurement", float(bc[str(x.name)]))
                sub.set_body_constraints(ch, cs)
                sub.commit_body_state(ch)
                now = {str(x.name): round(x.target_measurement, 1) for x in sub.get_body_constraints(ch)}
                keep = ("Height", "Across Shoulder", "Chest", "Bust Span", "Waist", "Hip", "Masculine/Feminine", "Muscularity", "Fat")
                S.info["body"] = {k: now[k] for k in keep if k in now}
                L(f"body constraints set {bc}: {S.info['body']}")
            unreal.EditorAssetLibrary.save_asset(f"{path}", only_if_is_dirty=False)
            L("saved")
            S.ok = True
            try:
                g = unreal.MetaHumanGeometryExportParams()
                g.project_path = PKG
                g.head_skeletal_mesh = True
                g.overwrite_existing_assets = True
                unreal.MetaHumanCharacterExportBlueprintLibrary.export_geometry(ch, g)
                L("geometry export called")
            except Exception as e:
                L(f"geometry export failed: {e}")
    finally:
        if sub.is_object_added_for_editing(ch):
            sub.remove_object_to_edit(ch)
    assets = unreal.EditorAssetLibrary.list_assets(PKG, recursive=True)
    L(f"assets: {list(assets)}")
    S.info["assets"] = len(assets)
except Exception:
    S.ok = False
    L("EXC " + traceback.format_exc())
L("END")
S.finish()
unreal.SystemLibrary.quit_editor()
