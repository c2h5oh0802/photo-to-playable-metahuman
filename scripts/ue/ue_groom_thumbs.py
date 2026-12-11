"""UE 5.8, helper (not a stage): export the thumbnail Epic ships with each stock beard and mustache to <work>/groom_thumbs/<WI name>.png,
so an AI assistant (or you) can compare them with the portrait and pick grooms.beard / grooms.mustache. Read only: nothing is saved.
Run through `python run.py config.json --groom-thumbs` (env MHP_CONFIG, MHP_SCRIPTS)."""
import unreal, os, sys, traceback
sys.path.insert(0, os.environ["MHP_SCRIPTS"])
import mhp_common as C

cfg = C.load(); P = C.derive(cfg)
S = C.Stage("groom_thumbs", P, unreal.log_warning)
L = S.L
OUT = P["work"] + "/groom_thumbs"
ROOT = "/MetaHumanCharacter/Optional/Grooms/Bindings/"
try:
    os.makedirs(OUT, exist_ok=True)
    done, missing = [], []
    for fold in ("Beards", "Mustaches"):
        for ap in sorted(unreal.EditorAssetLibrary.list_assets(ROOT + fold, recursive=False)):
            nm = ap.split("/")[-1].split(".")[0]
            if not nm.startswith("WI_"):
                continue
            v = unreal.load_asset(ap).get_editor_property("thumbnail_image")  # the thumbnail file name does not always match the WI name: follow the property
            tex = v if isinstance(v, unreal.Texture) else unreal.SystemLibrary.load_asset_blocking(v)
            if tex is None:
                missing.append(nm); L(f"{nm}: no thumbnail"); continue
            t = unreal.AssetExportTask(); t.object = tex; t.filename = f"{OUT}/{nm}.png"; t.automated = True; t.prompt = False; t.replace_identical = True
            t.exporter = unreal.TextureExporterPNG()
            if unreal.Exporter.run_asset_export_task(t) and os.path.isfile(t.filename):
                done.append(nm)
            else:
                missing.append(nm)
    L(f"exported {len(done)} to {OUT}; missing {missing}")
    S.info.update(folder=OUT, exported=len(done), missing=missing)
    S.ok = len(done) > 0
except Exception:
    S.ok = False
    L("EXC " + traceback.format_exc())
L("END")
S.finish()
unreal.SystemLibrary.quit_editor()
