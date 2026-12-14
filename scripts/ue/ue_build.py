"""UE 5.8: pick the stock grooms, set eyes / makeup / skin from cfg['look'], download the MetaHuman texture sources (Epic cloud),
and assemble <char_name> into a Blueprint under <build_root>. Needs the MetaHuman "Core Data" optional content for the stock grooms.
Run through run.py (env MHP_CONFIG, MHP_SCRIPTS)."""
import unreal, os, sys, traceback, time, json
sys.path.insert(0, os.environ["MHP_SCRIPTS"])
import mhp_common as C

cfg = C.load(); P = C.derive(cfg)
S = C.Stage("build", P, unreal.log_warning)
L = S.L
CHAR, ROOT, CN = P["char_path"], P["build_root"], P["char_name"]  # a separate build root per character keeps a running GUI editor from losing shared Common assets
lk = cfg.get("look", {})
gr = cfg.get("grooms", {"eyebrows": "WI_Eyebrows_M_SlightArch", "eyelashes": "WI_Eyelashes_L_ThickCurl", "hair": "WI_Hair_M_BobBangs"})  # optional extra keys: beard, mustache, peachfuzz (e.g. "WI_Beard_S_Stubble")
# defaults = the "natural" look of the lab character #75n (values of run_75n.sh build)
LK = dict(makeup="auto", skin_u=0.40, skin_v=0.47, iris_u=0.30, iris_v=0.95, iris2_u=0.42, iris2_v=0.78, iris_sat=1.0, limbal=0.82, cornea=0.18, vascularity=0.15,
          eye_makeup="THIN_LINER", eye_color=[0.010, 0.007, 0.006], eye_opacity=1.0,
          blush=0.5, lip_color=[0.38, 0.125, 0.125], lip_opacity=0.7, lip_rough=0.2, top_underwear=True)
# precedence: built-in defaults < values read from the photo by the look stage (<work>/look.json) < values set in the config
AUTO = {}
_lj = f"{P['work']}/look.json"
if os.path.isfile(_lj):
    AUTO = json.load(open(_lj, encoding="utf-8"))
    for _k in ("iris", "skin"):
        for _kk in ("iris_u", "iris_v", "iris2_u", "iris2_v", "skin_u", "skin_v"):
            if _kk in AUTO.get(_k, {}): LK[_kk] = AUTO[_k][_kk]
LK.update(lk)
LK["makeup"] = C.resolve_makeup(cfg)  # 'auto' -> 'none' for a male body, else 'natural'
try:
    sub = unreal.get_editor_subsystem(unreal.MetaHumanCharacterEditorSubsystem)
    ch = unreal.load_asset(CHAR)
    if ch is None: raise RuntimeError("character asset not found: " + CHAR)
    # grooms from the Core Data optional content (official pattern: example_add_grooms.py)
    G = "/MetaHumanCharacter/Optional/Grooms/Bindings/"
    # slot name (config key) -> wardrobe folder; slot names read from collection.get_slot_names() in 5.8: Hair, Eyebrows, Beard, Mustache, Eyelashes, Peachfuzz
    FOLDER = {"Eyebrows": "Eyebrows", "Eyelashes": "Eyelashes", "Hair": "Hair", "Beard": "Beards", "Mustache": "Mustaches", "Peachfuzz": "Peachfuzz"}
    KEEP = bool((cfg.get("conform") or {}).get("from_character"))  # the user's own character: leave its grooms, eyes, makeup and skin
    if KEEP: L("conform.from_character: grooms, eyes, makeup and skin kept as the user set them")
    for slot, item in (() if KEEP else (("Eyebrows", gr.get("eyebrows", "")), ("Eyelashes", gr.get("eyelashes", "")), ("Hair", gr.get("hair", "")),
                       ("Beard", gr.get("beard", "")), ("Mustache", gr.get("mustache", "")), ("Peachfuzz", gr.get("peachfuzz", "")))):
        if not item: continue
        coll = ch.internal_collection; inst = coll.default_instance
        wi = unreal.load_asset(f"{G}{FOLDER[slot]}/{item}.{item}")
        if wi is None: L(f"groom {slot}: {item} not found"); continue
        try:
            key = coll.try_add_item_from_wardrobe_item(slot, wi)
        except Exception as e:
            L(f"groom {slot}: add failed {e}"); continue
        try: ok = inst.set_single_slot_selection(slot, key)  # replace the current item in the slot instead of stacking a second one
        except Exception as e: L(f"set_single_slot_selection: {e}"); ok = False
        L(f"groom {slot}: {item} key {key} selected {ok}")
    # outfits: parametric clothing (Wardrobe Items, WI_*) that MetaHuman Creator resizes to this body (official pattern: example_add_clothing.py).
    # A bare name is looked up in the Core Data clothing folder (e.g. "WI_DefaultGarment"); a full /Game/... path is used as is.
    # The first outfit replaces whatever the slot held from an earlier run (the character asset is reused), the rest are added to it.
    for n, item in enumerate(cfg.get("outfits", [])):
        path = item if item.startswith("/") else f"/MetaHumanCharacter/Optional/Clothing/{item}.{item}"
        wi = unreal.load_asset(path)
        if wi is None: raise RuntimeError(f"outfit not found: {path}")
        coll = ch.internal_collection
        key = coll.try_add_item_from_wardrobe_item("Outfits", wi)
        if n == 0:
            coll.default_instance.set_single_slot_selection("Outfits", key); ok = True
        else:
            ok = coll.default_instance.try_add_slot_selection(unreal.MetaHumanPipelineSlotSelection(slot_name="Outfits", selected_item=key))
        L(f"outfit: {path} key {key} selected {ok}")
    L(f"outfit slot selections: {[str(d) for d in ch.internal_collection.default_instance.get_slot_selection_data()]}")
    if not sub.try_add_object_to_edit(ch): raise RuntimeError("cannot edit")
    try:
        if not KEEP: ch.set_editor_property("preview_material_type", unreal.MetaHumanCharacterSkinPreviewMaterial.EDITABLE)
        ss = unreal.MetaHumanCharacterSkinSettings(); ss.skin.u = LK["skin_u"]; ss.skin.v = LK["skin_v"]
        ss.skin.show_top_underwear = bool(LK["top_underwear"])  # False: no tank top painted on the body skin
        es = ch.get_editor_property("eyes_settings")
        for eye in (es.eye_left, es.eye_right):
            eye.iris.primary_color_u = LK["iris_u"]; eye.iris.primary_color_v = LK["iris_v"]
            eye.iris.secondary_color_u = LK["iris2_u"]; eye.iris.secondary_color_v = LK["iris2_v"]
            eye.iris.global_saturation = LK["iris_sat"]
            eye.iris.limbal_ring_color = unreal.LinearColor(0.03, 0.04, 0.04, 1.0); eye.iris.limbal_ring_size = LK["limbal"]; eye.iris.limbal_ring_softness = 0.15
            eye.pupil.dilation = 0.85; eye.cornea.size = LK["cornea"]
            if LK["vascularity"] is not None: eye.sclera.vascularity_intensity = LK["vascularity"]  # red veins in the sclera
        if not KEEP: sub.commit_eyes_settings(ch, es); L("natural eyes committed")
        ms = unreal.MetaHumanCharacterMakeupSettings()
        if LK["makeup"] == "natural":  # the look of the female test head: foundation, thin liner, blush, soft pink lips (set below)
            ms.foundation.apply_foundation = True; ms.foundation.color = unreal.LinearColor(0.80, 0.55, 0.48, 1.0); ms.foundation.intensity = 0.25; ms.foundation.concealer = 0.4; ms.foundation.roughness = 0.5
            ms.eyes.type = getattr(unreal.MetaHumanCharacterEyeMakeupType, LK["eye_makeup"])
            ms.eyes.primary_color = unreal.LinearColor(*LK["eye_color"], 1.0); ms.eyes.secondary_color = unreal.LinearColor(0.02, 0.012, 0.01, 1.0)
            ms.eyes.opacity = LK["eye_opacity"]; ms.eyes.roughness = 0.7; ms.eyes.metalness = 0.0
            ms.blush.type = unreal.MetaHumanCharacterBlushMakeupType.HIGH_CURVE; ms.blush.color = unreal.LinearColor(0.30, 0.07, 0.09, 1.0); ms.blush.intensity = LK["blush"]; ms.blush.roughness = 0.6
            ms.lips.type = unreal.MetaHumanCharacterLipsMakeupType.NATURAL; ms.lips.color = unreal.LinearColor(*LK["lip_color"], 1.0); ms.lips.opacity = LK["lip_opacity"]; ms.lips.roughness = LK["lip_rough"]; ms.lips.metalness = 0.0
        elif LK["makeup"] != "none":  # "none" keeps Epic's default settings: no foundation, no eye, blush or lip makeup
            raise RuntimeError(f'look.makeup must be "natural" or "none", got {LK["makeup"]!r}')
        if not KEEP: sub.commit_makeup_settings(ch, ms); L(f"makeup committed ({LK['makeup']}): eyes {ms.eyes.type} lips {ms.lips.type} blush {ms.blush.type} skin u={ss.skin.u} v={ss.skin.v}")
        if not KEEP: t0 = time.time(); sub.commit_skin_settings(ch, ss); L(f"skin committed u={ss.skin.u} v={ss.skin.v} top_underwear={ss.skin.show_top_underwear} in {time.time()-t0:.1f}s")
        tr = unreal.MetaHumanCharacterTextureRequestParams(); tr.blocking = True; tr.report_progress = False
        t0 = time.time(); r = sub.request_texture_sources(ch, tr); L(f"textures returned {r} in {time.time()-t0:.1f}s")
        unreal.EditorAssetLibrary.save_asset(CHAR, only_if_is_dirty=False)
        bp = unreal.MetaHumanCharacterEditorBuildParameters()
        bp.pipeline_type = unreal.MetaHumanDefaultPipelineType.CINEMATIC
        bp.absolute_build_path = ROOT; bp.common_folder_path = ROOT + "/Common"
        bp.enable_wardrobe_item_validation = False
        t0 = time.time()
        try:
            r = sub.build_meta_human(character=ch, params=bp); L(f"build returned {r} in {time.time()-t0:.1f}s")
        except RuntimeError as e:
            # Control Rig copy reports "Cannot break link" errors that Python raises; assembly itself still succeeds
            L(f"build raised after {time.time()-t0:.1f}s (continuing): {str(e).splitlines()[0][:200]}")
    finally:
        if sub.is_object_added_for_editing(ch): sub.remove_object_to_edit(ch)
    n = 0
    for a in unreal.EditorAssetLibrary.list_assets(ROOT, recursive=True):
        n += 1
        if "/Common/" not in a: L(f"asset {a} {unreal.EditorAssetLibrary.find_asset_data(a).asset_class_path.asset_name}")
    L(f"total assets {n}")
    # hair / eyebrow / beard color from the photo (look stage): set Epic's hair shader parameters on the groom material instances of the build
    hp = (lk.get("hair_params") or (AUTO.get("hair") or {}).get("params")); bp_ = (lk.get("brow_params") or (AUTO.get("brow") or {}).get("params"))
    mel = unreal.MaterialEditingLibrary
    for slot, item in (("hair", gr.get("hair")), ("eyebrows", gr.get("eyebrows")), ("beard", gr.get("beard")), ("mustache", gr.get("mustache"))):
        prm = hp if slot == "hair" else (bp_ or hp)
        if not item or not prm: continue
        done = 0
        for a in unreal.EditorAssetLibrary.list_assets(ROOT, recursive=True):
            nm = a.split("/")[-1].split(".")[0]
            if "/Grooms/" in a and nm.startswith(f"MI_{item}"):
                mi = unreal.load_asset(a)
                for k, v in prm.items(): mel.set_material_instance_scalar_parameter_value(mi, k, float(v))
                mel.update_material_instance(mi); unreal.EditorAssetLibrary.save_loaded_asset(mi); done += 1
        L(f"groom color {slot} {item}: {prm} on {done} material instances")
        S.info[f"color_{slot}"] = prm
    unreal.EditorAssetLibrary.save_directory(ROOT)
    S.info["assets"] = n
    S.ok = unreal.EditorAssetLibrary.does_asset_exist(P["bp_path"])
    if not S.ok: L("build check failed: blueprint not found at " + P["bp_path"])
except Exception:
    S.ok = False
    L("EXC " + traceback.format_exc())
L("END")
S.finish()
unreal.SystemLibrary.quit_editor()
