"""UE 5.8, conform stage, after bl_body_detail.py (conform.body_mesh and conform.body_detail set): write the detailed body into the character.
Imports <mh>/mh_body_ctl.glb (not moved) and <mh>/mh_body_detail.glb as static meshes (Nanite off), reads both in MetaHuman vertex order by UV
(GetMeshForBodyConformingFromTemplate), checks the control against the body own vertices (<mh>/mh_body_verts.json, written by ue_conform.py with <mh>/mh_body_joints.json),
then ConformBodyToTarget with the detailed vertices, SetBodyJoints with the old skeleton, and saves. It has to run before the rig stage: a rigged character loads its body from the rig DNA,
so a body set after rigging is gone on the next load (measured 2026-12-14). Run through run.py (env MHP_CONFIG, MHP_SCRIPTS)."""
import unreal, os, sys, json, math, traceback

sys.path.insert(0, os.environ["MHP_SCRIPTS"])
import mhp_common as C

cfg = C.load(); P = C.derive(cfg)
S = C.Stage("body_detail", P, unreal.log_warning)
L = S.L
D, TMP = P["mh"], f"{P['char_pkg']}/BodyDetail"
sub = unreal.get_editor_subsystem(unreal.MetaHumanCharacterEditorSubsystem)
smsub = unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem)


def import_glb(path):
    t = unreal.AssetImportTask(); t.filename = path; t.destination_path = TMP
    t.automated = True; t.replace_existing = True; t.save = False
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([t])
    sms = [p for p in t.imported_object_paths if isinstance(unreal.load_asset(p), unreal.StaticMesh)]
    if not sms: raise RuntimeError(f"no static mesh from {path}: {list(t.imported_object_paths)}")
    sm = unreal.load_asset(sms[0])
    ns = sm.get_editor_property("nanite_settings")
    if ns.enabled:  # glTF import turns Nanite on; the vertex reader would see only the fallback mesh
        ns.enabled = False; smsub.set_nanite_settings(sm, ns, True)
    return sm


def verts_of(ch, mesh):
    out = sub.get_mesh_for_body_conforming_from_template(ch, mesh, None, True)
    code, v = (out[0], out[1]) if isinstance(out, tuple) else (None, out)
    if code is not None and code != unreal.ImportErrorCode.SUCCESS: raise RuntimeError(f"vertex matching by UV failed: {code}")
    return [[p.x, p.y, p.z] for p in v]


ch = None
try:
    ch = unreal.load_asset(P["char_path"])
    if ch is None: raise RuntimeError("character not found " + P["char_path"])
    ref = json.load(open(f"{D}/mh_body_verts.json"))
    if not sub.try_add_object_to_edit(ch): raise RuntimeError("cannot edit character")
    vc = verts_of(ch, import_glb(f"{D}/mh_body_ctl.glb"))
    vd = verts_of(ch, import_glb(f"{D}/mh_body_detail.glb"))
    S.info["verts"] = [len(ref), len(vc), len(vd)]
    if not (len(ref) == len(vc) == len(vd)): raise RuntimeError(f"vertex counts differ {S.info['verts']}")
    dc = max(math.dist(a, b) for a, b in zip(ref, vc))
    dd = [math.dist(a, b) for a, b in zip(ref, vd)]
    S.info["control_max_cm"] = round(dc, 5)
    S.info["moved_cm"] = {"mean": round(sum(dd) / len(dd), 3), "max": round(max(dd), 3)}
    L(f"matching {S.info}")
    if dc > 0.05: raise RuntimeError(f"the control mesh does not come back in the same vertex order (max {dc:.3f} cm)")
    # ConformBodyToTarget with MetaHuman-ordered vertices reproduces them exactly, then SetBodyJoints puts the conform's skeleton back
    # (Epic's ImportBodyWholeRig does the same two calls). SetBodyMesh was tried first: writing back the body's own vertices unchanged moved
    # it by a median 5.5 cm, and after rigging the neck came apart and the arms bent (2026-12-14).
    J = json.load(open(f"{D}/mh_body_joints.json"))  # the conform's skeleton, written by ue_conform.py
    jt = [unreal.Vector3f(*p) for p in J["translations"]]; jr = [unreal.Vector3f(*p) for p in J["rotations"]]
    if not sub.conform_body_to_target(ch, [unreal.Vector3f(*p) for p in vd], jr, True, False): raise RuntimeError("ConformBodyToTarget failed")
    if not sub.set_body_joints(ch, jt, jr, True): raise RuntimeError("SetBodyJoints failed")
    unreal.EditorAssetLibrary.save_asset(P["char_path"], only_if_is_dirty=False)
    L(f"body set from {len(vd)} vertices, {len(jt)} joints put back, saved")
    S.ok = True
except Exception:
    S.ok = False
    L("EXC " + traceback.format_exc())
finally:
    if ch is not None and sub.is_object_added_for_editing(ch): sub.remove_object_to_edit(ch)
    if unreal.EditorAssetLibrary.does_directory_exist(TMP): unreal.EditorAssetLibrary.delete_directory(TMP)
L("END")
S.finish()
unreal.SystemLibrary.quit_editor()
