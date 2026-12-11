"""UE 5.8, third person step 4: <play_pkg>/BP_<name>_Playable = copy of the assembled MetaHuman Blueprint (hair Blueprint when a custom groom is configured) reparented onto the
template's BP_ThirdPersonCharacter (inherits capsule, camera boom, input graph), body driven by the final AnimBP; BP_<name>_GameMode (default pawn = the playable BP);
level L_<name>_Play with floor, lights and a PlayerStart. cfg['play']: root_z (default -90 = capsule half height), root_yaw (default -90).
Run through run.py (env MHP_CONFIG, MHP_SCRIPTS)."""
import unreal, os, sys, traceback
sys.path.insert(0, os.environ["MHP_SCRIPTS"])
import mhp_common as C

cfg = C.load(); P = C.derive(cfg)
S = C.Stage("tp_build", P, unreal.log_warning)
L = S.L
pc_ = cfg.get("play", {})
SRC, DST, GMD, LVL = P["source_bp"], P["playable_bp"], P["gamemode_bp"], P["level"]
TPL = "/Game/ThirdPerson/Blueprints"  # the template's own Blueprints
lib = unreal.SubobjectDataBlueprintFunctionLibrary
sds = unreal.get_engine_subsystem(unreal.SubobjectDataSubsystem)
eal = unreal.EditorAssetLibrary


def comps(bp):
    return [(h, lib.get_object(lib.get_data(h))) for h in sds.k2_gather_subobject_data_for_blueprint(bp)]


try:
    # run.py deletes the earlier copy before this stage (a reused copy keeps old grooms; delete + duplicate in one editor session returned None), so this normally duplicates
    bp = unreal.load_asset(DST) if eal.does_asset_exist(DST) else eal.duplicate_asset(SRC, DST); L(f"bp {bp}")
    if bp is None: raise RuntimeError(f"cannot copy {SRC}")
    pc = unreal.load_class(None, C.class_path(f"{TPL}/BP_ThirdPersonCharacter")); L(f"parent class {pc}")
    if pc is None: raise RuntimeError("Third Person template content missing: " + TPL)
    L(f"reparent {unreal.BlueprintEditorLibrary.reparent_blueprint(bp, pc)}")
    unreal.BlueprintEditorLibrary.compile_blueprint(bp)
    seen = set()
    for h, o in comps(bp):
        if o.get_name() in seen: continue
        seen.add(o.get_name())
        extra = ""
        if isinstance(o, unreal.SceneComponent):
            extra = f" rel_loc={o.get_editor_property('relative_location')} rel_rot={o.get_editor_property('relative_rotation')}"
        L(f"  comp {o.get_name()} : {type(o).__name__}{extra}")
    abp = unreal.load_class(None, C.class_path(P["abp_final"])); L(f"abp class {abp}")
    if abp is None: raise RuntimeError("AnimBP not found: " + P["abp_final"])
    body_set = False
    for h, o in comps(bp):
        n = o.get_name()
        if n.startswith("Body") and isinstance(o, unreal.SkeletalMeshComponent):
            o.set_editor_property("anim_class", abp); L(f"body anim set -> {o.get_editor_property('anim_class')}"); body_set = True
        if n.startswith(("Body", "Face")) and isinstance(o, unreal.SkeletalMeshComponent):  # the assembled MH BP ticks only when rendered; the template's CharacterMesh0 always ticks
            o.set_editor_property("visibility_based_anim_tick_option", unreal.VisibilityBasedAnimTickOption.ALWAYS_TICK_POSE_AND_REFRESH_BONES)
        if n.startswith("CharacterMesh0") and isinstance(o, unreal.SkeletalMeshComponent):
            o.set_editor_property("skeletal_mesh_asset", None); o.set_editor_property("anim_class", None); L("inherited mesh cleared")
        if n.startswith("Root_GEN_VARIABLE"):
            o.set_editor_property("relative_location", unreal.Vector(0, 0, float(pc_.get("root_z", -90))))
            o.set_editor_property("relative_rotation", unreal.Rotator(0, 0, float(pc_.get("root_yaw", -90)))); L("root transform set")
    # facial hair density: Epic's stock beards are sparse and their instance parameters have no density, so widen the strands
    # (component GroomGroupsDesc override = width of the groom asset x grooms.facial_hair_width_mul, and the strand tip scale grooms.facial_hair_tip_scale;
    #  1.5 and 1.0 gave the fullest beard without the solid black block of x2, in the MetaHuman editor view on the male test head, 2026-12-12)
    fw = float(cfg.get("grooms", {}).get("facial_hair_width_mul") or 1.0)
    ft = cfg.get("grooms", {}).get("facial_hair_tip_scale")
    facial = {}
    if fw != 1.0 or ft is not None:
        for h, o in comps(bp):
            n = o.get_name()
            if not (isinstance(o, unreal.GroomComponent) and n.startswith(("Beard", "Mustache"))):
                continue
            g = o.get_editor_property("groom_asset")
            if g is None:
                continue
            rs = list(g.get_editor_property("hair_groups_rendering"))
            ds = list(o.get_editor_property("groom_groups_desc"))
            while len(ds) < len(rs):
                ds.append(unreal.HairGroupDesc())
            widths = []
            for i, r in enumerate(rs):
                gs = r.get_editor_property("geometry_settings")
                if not gs.get_editor_property("hair_width_override"):
                    raise RuntimeError(f"{n}: group {i} uses the imported strand width, which Python cannot read; set grooms.facial_hair_width_mul to 1 and remove facial_hair_tip_scale")
                w = gs.get_editor_property("hair_width") * fw
                ds[i].set_editor_property("hair_width", w); ds[i].set_editor_property("hair_width_override", True); widths.append(round(w, 5))
                if ft is not None:
                    ds[i].set_editor_property("hair_tip_scale", float(ft)); ds[i].set_editor_property("hair_tip_scale_override", True)
            o.set_editor_property("groom_groups_desc", ds); facial[n] = widths
            L(f"{n}: {g.get_name()} hair width x{fw} -> {widths}, tip scale {ft}")
    unreal.BlueprintEditorLibrary.compile_blueprint(bp)
    bp_saved = eal.save_loaded_asset(bp); L(f"saved BP {bp_saved}")

    # game mode
    gm = unreal.load_asset(GMD) if eal.does_asset_exist(GMD) else eal.duplicate_asset(f"{TPL}/BP_ThirdPersonGameMode", GMD)
    gcls = unreal.load_class(None, C.class_path(GMD))
    pawn = unreal.load_class(None, C.class_path(DST)); L(f"pawn class {pawn}")
    cdo = unreal.get_default_object(gcls); cdo.set_editor_property("default_pawn_class", pawn)
    gm.modify(); unreal.BlueprintEditorLibrary.compile_blueprint(gm); gm_saved = eal.save_loaded_asset(gm); L(f"saved GM {gm_saved}")
    gm_pawn = unreal.get_default_object(unreal.load_class(None, C.class_path(GMD))).get_editor_property("default_pawn_class")
    L(f"GM default pawn after save {gm_pawn}")

    # test level
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    lvl_saved = True
    if eal.does_asset_exist(LVL):
        L("level exists, reused")
    else:
        L(f"new level {les.new_level(LVL)}")
        ea = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)

        def spawn(cls, loc, rot=unreal.Rotator(0, 0, 0)):
            return ea.spawn_actor_from_class(cls, loc, rot)
        fl = spawn(unreal.StaticMeshActor, unreal.Vector(0, 0, -5))
        fl.static_mesh_component.set_static_mesh(unreal.load_asset("/Engine/BasicShapes/Cube")); fl.set_actor_scale3d(unreal.Vector(400, 400, 0.1)); fl.set_actor_label("TP_Floor")
        fl.static_mesh_component.set_editor_property("mobility", unreal.ComponentMobility.STATIC)
        sun = spawn(unreal.DirectionalLight, unreal.Vector(0, 0, 500), unreal.Rotator(0, -45, 30)); sun.set_actor_label("TP_Sun")
        sky = spawn(unreal.SkyLight, unreal.Vector(0, 0, 400)); sky.set_actor_label("TP_SkyLight")
        atm = spawn(unreal.SkyAtmosphere, unreal.Vector(0, 0, 0)); atm.set_actor_label("TP_SkyAtmosphere")
        ps = spawn(unreal.PlayerStart, unreal.Vector(0, 0, 100)); ps.set_actor_label("TP_PlayerStart")
        ws = unreal.EditorLevelLibrary.get_editor_world().get_world_settings()
        ws.set_editor_property("default_game_mode", unreal.load_class(None, C.class_path(GMD))); L(f"world gamemode {ws.get_editor_property('default_game_mode')}")
        lvl_saved = les.save_current_level(); L(f"saved level {lvl_saved}")
    S.info.update(facial_hair_width=facial, body_anim_set=body_set, bp_saved=bool(bp_saved), gm_saved=bool(gm_saved), level_saved=bool(lvl_saved))
    S.ok = bool(body_set and bp_saved and gm_saved and lvl_saved and gm_pawn is not None)
except Exception:
    S.ok = False
    L("EXC " + traceback.format_exc())
L("END")
S.finish()
unreal.SystemLibrary.quit_editor()
