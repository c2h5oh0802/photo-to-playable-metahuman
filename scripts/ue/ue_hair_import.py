"""UE 5.8: import the user's hair .abc (Alembic strands, e.g. exported from AnyHair) as a groom asset <hair_pkg>/G_<name>.
cfg['hair']: abc (absolute path), import_scale [x,y,z] (default 1), import_rotation [x,y,z] (default 0) = the Alembic conversion settings.
Run through run.py (env MHP_CONFIG, MHP_SCRIPTS)."""
import unreal, os, sys, traceback
sys.path.insert(0, os.environ["MHP_SCRIPTS"])
import mhp_common as C

cfg = C.load(); P = C.derive(cfg)
S = C.Stage("hair_import", P, unreal.log_warning)
L = S.L
hc = cfg.get("hair", {})
try:
    abc = hc.get("abc")
    if not abc or not os.path.isfile(abc): raise RuntimeError(f"hair.abc not found: {abc}")
    t = unreal.AssetImportTask(); t.filename = abc; t.destination_path = P["hair_pkg"]; t.destination_name = P["groom_name"]
    t.automated = True; t.replace_existing = True; t.save = True
    o = unreal.GroomImportOptions()
    cs = o.get_editor_property("conversion_settings")
    cs.set_editor_property("rotation", unreal.Vector(*hc.get("import_rotation", [0, 0, 0])))
    cs.set_editor_property("scale", unreal.Vector(*hc.get("import_scale", [1, 1, 1])))
    o.set_editor_property("conversion_settings", cs)
    t.options = o
    t.factory = unreal.HairStrandsFactory()
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([t])
    g = unreal.load_asset(P["groom_path"])
    L(f"groom {g} paths {t.imported_object_paths}")
    S.ok = g is not None
    if g is not None:
        S.info["hair_groups"] = len(g.get_editor_property("hair_groups_info"))
except Exception:
    S.ok = False
    L("EXC " + traceback.format_exc())
L("END")
S.finish()
unreal.SystemLibrary.quit_editor()
