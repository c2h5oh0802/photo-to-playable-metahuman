"""UE 5.8: copy the imported groom to <hair_pkg>/G_<name>_NoSim and turn off its physics simulation (all groups).
Simulated hair drifts and jitters on a character that is driven by a Blueprint animation, so the playable character uses the copy.
Run through run.py (env MHP_CONFIG, MHP_SCRIPTS)."""
import unreal, os, sys, traceback
sys.path.insert(0, os.environ["MHP_SCRIPTS"])
import mhp_common as C

cfg = C.load(); P = C.derive(cfg)
S = C.Stage("hair_nosim", P, unreal.log_warning)
L = S.L
try:
    src, dst = P["groom_path"], P["groom_nosim_path"]
    g = unreal.load_asset(dst) if unreal.EditorAssetLibrary.does_asset_exist(dst) else unreal.EditorAssetLibrary.duplicate_asset(src, dst)
    L(f"asset {g}")
    if g is None: raise RuntimeError("duplicate failed")
    new = []
    for p in g.get_editor_property("hair_groups_physics"):
        ss = p.get_editor_property("solver_settings"); ss.set_editor_property("enable_simulation", False); p.set_editor_property("solver_settings", ss); new.append(p)
    g.modify(); g.set_editor_property("hair_groups_physics", new)
    flags = [p.get_editor_property("solver_settings").get_editor_property("enable_simulation") for p in g.get_editor_property("hair_groups_physics")]
    L(f"simulation flags now {flags}")
    L(f"saved {unreal.EditorAssetLibrary.save_loaded_asset(g)}")
    S.info["groups"] = len(flags)
    S.ok = len(flags) > 0 and not any(flags)
except Exception:
    S.ok = False
    L("EXC " + traceback.format_exc())
L("END")
S.finish()
unreal.SystemLibrary.quit_editor()
