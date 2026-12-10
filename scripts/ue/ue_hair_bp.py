"""UE 5.8: copy the assembled MetaHuman Blueprint to <build_root>/<char>/BP_<char>_Hair and put the no-sim groom into its Hair component
(groom asset, no binding, placement from cfg['hair']['xf'], keep the BP's own hair material unless hair.material is set).
cfg['hair']: xf [x, y, z, yaw, scale] (REQUIRED: placement relative to the Hair component's parent; depends on the groom's own origin and size, tune it by eye),
  material (asset path of a hair material instance), brow_material / lash_material (same, for eyebrows and eyelashes), brow_width_mul / lash_width_mul (strand width factors).
Run through run.py (env MHP_CONFIG, MHP_SCRIPTS)."""
import unreal, os, sys, traceback
sys.path.insert(0, os.environ["MHP_SCRIPTS"])
import mhp_common as C

cfg = C.load(); P = C.derive(cfg)
S = C.Stage("hair_bp", P, unreal.log_warning)
L = S.L
hc = cfg.get("hair", {})
try:
    src, dst = P["bp_path"], P["hair_bp"]
    xf = hc.get("xf")
    if not xf or len(xf) != 5: raise RuntimeError("hair.xf must be [x, y, z, yaw, scale]")
    bp = unreal.load_asset(dst) if unreal.EditorAssetLibrary.does_asset_exist(dst) else unreal.EditorAssetLibrary.duplicate_asset(src, dst)
    L(f"bp {bp}")
    if bp is None: raise RuntimeError("duplicate failed")
    sds = unreal.get_engine_subsystem(unreal.SubobjectDataSubsystem)
    lib = unreal.SubobjectDataBlueprintFunctionLibrary
    handles = sds.k2_gather_subobject_data_for_blueprint(bp)
    done = False
    for h in handles:
        obj = lib.get_object(lib.get_data(h))
        if isinstance(obj, unreal.GroomComponent) and obj.get_name().startswith("Hair"):
            mat = obj.get_material(0); L(f"template {obj.get_name()} asset {obj.get_editor_property('groom_asset')} mat {mat}")
            obj.set_editor_property("groom_asset", unreal.load_asset(P["groom_nosim_path"]))
            obj.set_editor_property("binding_asset", None)
            L(f"orig rel {obj.get_editor_property('relative_location')} rot {obj.get_editor_property('relative_rotation')} scale {obj.get_editor_property('relative_scale3d')}")
            obj.set_editor_property("relative_location", unreal.Vector(xf[0], xf[1], xf[2]))
            obj.set_editor_property("relative_rotation", unreal.Rotator(0, 0, xf[3]))
            obj.set_editor_property("relative_scale3d", unreal.Vector(xf[4], xf[4], xf[4]))
            if hc.get("material"): mat = unreal.load_asset(hc["material"]); L(f"hair material override {mat}")
            if mat:  # one slot per material the groom exposes (imported grooms can have one per group); a few left some groups on the default material
                nslot = max(8, obj.get_num_materials(), len(obj.get_editor_property("groom_asset").get_editor_property("hair_groups_rendering")))
                obj.set_editor_property("override_materials", [mat] * nslot); L(f"override materials x{nslot}")
            L(f"set -> {obj.get_editor_property('groom_asset')} rel {obj.get_editor_property('relative_location')} rot {obj.get_editor_property('relative_rotation')}")
            done = True
    L(f"hair template found {done}")
    for h in handles:  # eyebrows / eyelashes: optional dark materials and strand width factors for the stock grooms
        obj = lib.get_object(lib.get_data(h))
        if not isinstance(obj, unreal.GroomComponent): continue
        for pre, mk, wk in (("Eyebrows", "brow_material", "brow_width_mul"), ("Eyelashes", "lash_material", "lash_width_mul")):
            if not obj.get_name().startswith(pre): continue
            if hc.get(mk):
                obj.set_editor_property("override_materials", [unreal.load_asset(hc[mk])] * max(1, obj.get_num_materials())); L(f"{pre} material -> {hc[mk]}")
            if hc.get(wk):
                rg = obj.get_editor_property("groom_asset").get_editor_property("hair_groups_rendering"); new = []
                for i, d0 in enumerate(obj.get_editor_property("groom_groups_desc")):
                    w0 = rg[i].get_editor_property("geometry_settings").get_editor_property("hair_width") if i < len(rg) else 0.007
                    d0.set_editor_property("hair_width_override", True); d0.set_editor_property("hair_width", w0 * float(hc[wk])); new.append(d0)
                    L(f"{pre} group {i} width {w0:.4f} -> {w0 * float(hc[wk]):.4f}")
                obj.set_editor_property("groom_groups_desc", new)
    unreal.BlueprintEditorLibrary.compile_blueprint(bp)
    saved = unreal.EditorAssetLibrary.save_loaded_asset(bp)
    L(f"saved {saved}")
    S.ok = bool(done and saved)
except Exception:
    S.ok = False
    L("EXC " + traceback.format_exc())
L("END")
S.finish()
unreal.SystemLibrary.quit_editor()
