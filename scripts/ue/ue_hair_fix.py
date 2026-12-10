"""UE 5.8, third person, custom groom only: the assembled BP's Hair component is placed relative to the face; in the playable character it must sit on the Body's `head` bone.
Re-parent attempts (the BP editor API cannot store a socket name, ue_hair_graph.py attaches at BeginPlay) + the placement relative to the head bone from cfg['play']['hair_attach'] =
{loc [x,y,z], rot [roll,pitch,yaw], scale}. These numbers depend on the groom's own origin and size, tune them by eye (lab values for the AnyHair 'Long84N' groom on character #75n:
loc [-31.968875, -0.724145, 0.036439], rot [-90, 0.000027, 90], scale 0.523). Run through run.py (env MHP_CONFIG, MHP_SCRIPTS)."""
import unreal, os, sys, traceback
sys.path.insert(0, os.environ["MHP_SCRIPTS"])
import mhp_common as C

cfg = C.load(); P = C.derive(cfg)
S = C.Stage("hair_fix", P, unreal.log_warning)
L = S.L
try:
    ha = cfg.get("play", {}).get("hair_attach")
    if not ha: raise RuntimeError("play.hair_attach {loc, rot, scale} is required with a custom groom")
    LOC = unreal.Vector(*ha["loc"]); ROT = unreal.Rotator(roll=ha["rot"][0], pitch=ha["rot"][1], yaw=ha["rot"][2]); SCALE = unreal.Vector(ha["scale"], ha["scale"], ha["scale"])
    bp = unreal.load_asset(P["playable_bp"])
    sds = unreal.get_engine_subsystem(unreal.SubobjectDataSubsystem); lib = unreal.SubobjectDataBlueprintFunctionLibrary
    hs = [(h, lib.get_object(lib.get_data(h))) for h in sds.k2_gather_subobject_data_for_blueprint(bp)]
    body = next(h for h, o in hs if o.get_name().startswith("Body") and isinstance(o, unreal.SkeletalMeshComponent))
    hair = next(h for h, o in hs if o.get_name().startswith("Hair") and isinstance(o, unreal.GroomComponent))
    params = unreal.ReparentSubobjectParams(new_parent_handle=body, blueprint_context=bp)
    for call in (lambda: sds.attach_subobject(body, hair), lambda: sds.reparent_subobject(params, hair)):
        try:
            ok = call(); L(f"reparent call -> {ok}")
            if ok: break
        except Exception as e: L(f"reparent attempt failed: {e}")
    placed = False
    for h, o in [(h, lib.get_object(lib.get_data(h))) for h in sds.k2_gather_subobject_data_for_blueprint(bp)]:
        if o.get_name().startswith("Hair") and isinstance(o, unreal.GroomComponent):
            o.set_editor_property("attachment_name", "head")
            o.set_editor_property("relative_location", LOC); o.set_editor_property("relative_rotation", ROT); o.set_editor_property("relative_scale3d", SCALE)
            L(f"hair comp {o.get_name()} parent {o.get_attach_parent().get_name() if o.get_attach_parent() else None} attach {o.get_editor_property('attachment_name')}")
            placed = True
            break
    unreal.BlueprintEditorLibrary.compile_blueprint(bp)
    saved = unreal.EditorAssetLibrary.save_loaded_asset(bp); L(f"saved {saved}")
    S.ok = bool(placed and saved)
except Exception:
    S.ok = False
    L("EXC " + traceback.format_exc())
L("END")
S.finish()
unreal.SystemLibrary.quit_editor()
