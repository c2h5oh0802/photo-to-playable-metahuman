"""UE 5.8, third person step 1: IK rigs for Manny (the Third Person template mannequin) and the character's body mesh, a Manny -> MetaHuman retargeter,
and a batch retarget of the template's Unarmed locomotion (ABP_Unarmed + blend space + sequences) into <anim_pkg> (copies get the suffix _MH).
Needs the Third Person template content in the project (/Game/Characters/Mannequins/...). Run through run.py (env MHP_CONFIG, MHP_SCRIPTS)."""
import unreal, os, sys, traceback
sys.path.insert(0, os.environ["MHP_SCRIPTS"])
import mhp_common as C

cfg = C.load(); P = C.derive(cfg)
S = C.Stage("tp_retarget", P, unreal.log_warning)
L = S.L
BODY = P["body_mesh"]
MANNY = "/Game/Characters/Mannequins/Meshes/SKM_Manny_Simple"
UNARMED = "/Game/Characters/Mannequins/Anims/Unarmed"
RT = P["retarget_pkg"]
tools = unreal.AssetToolsHelpers.get_asset_tools()


def mk(name, cls, factory):
    p = f"{RT}/{name}"
    if unreal.EditorAssetLibrary.does_asset_exist(p):  # re-runs reuse the asset (delete + create in one session returned None)
        a = unreal.load_asset(p); L(f"reuse {name}: {a}"); return a
    a = tools.create_asset(asset_name=name, package_path=RT, asset_class=cls, factory=factory)
    L(f"create {name}: {a}")
    return a


def mkrig(name, mesh_path):
    rig = mk(name, unreal.IKRigDefinition, unreal.IKRigDefinitionFactory())
    c = unreal.IKRigController.get_controller(rig)
    mesh = unreal.load_asset(mesh_path)
    if mesh is None: raise RuntimeError("mesh not found: " + mesh_path)
    L(f"  set_skeletal_mesh {c.set_skeletal_mesh(mesh)}")
    try: L(f"  auto retarget definition: {c.apply_auto_generated_retarget_definition()}")
    except Exception as e: L(f"  auto def failed {e}")
    try:
        for ch in c.get_retarget_chains():
            L(f"  chain {ch.chain_name}: {ch.start_bone} -> {ch.end_bone}")
    except Exception as e:
        L(f"  chains n/a {e}")
    unreal.EditorAssetLibrary.save_loaded_asset(rig)
    return rig


try:
    if unreal.load_asset(MANNY) is None: raise RuntimeError("Third Person template content missing: " + MANNY)
    rig_src = mkrig("IK_Manny", MANNY)
    rig_dst = mkrig("IK_MHBody", BODY)
    rtg = mk("RTG_Manny_to_MH", unreal.IKRetargeter, unreal.IKRetargetFactory())
    rc = unreal.IKRetargeterController.get_controller(rtg)
    rc.set_ik_rig(unreal.RetargetSourceOrTarget.SOURCE, rig_src)
    rc.set_ik_rig(unreal.RetargetSourceOrTarget.TARGET, rig_dst)
    try:
        rc.set_preview_mesh(unreal.RetargetSourceOrTarget.SOURCE, unreal.load_asset(MANNY))
        rc.set_preview_mesh(unreal.RetargetSourceOrTarget.TARGET, unreal.load_asset(BODY))
    except Exception as e: L(f"preview mesh err {e}")
    # a factory-created retargeter has an EMPTY op stack (retargeted clips then stay in the ref pose): add the default ops and bind both rigs to them
    if rc.get_num_retarget_ops() == 0: rc.add_default_ops()
    rc.assign_ik_rig_to_all_ops(unreal.RetargetSourceOrTarget.SOURCE, rig_src); rc.assign_ik_rig_to_all_ops(unreal.RetargetSourceOrTarget.TARGET, rig_dst)
    L(f"ops {rc.get_num_retarget_ops()}: " + ", ".join(str(rc.get_op_name(i)) for i in range(rc.get_num_retarget_ops())))
    try: rc.auto_map_chains(unreal.AutoMapChainType.FUZZY, True); L("auto_map_chains FUZZY ok")
    except Exception as e: L(f"auto_map err {e}")
    try:
        names = [str(ch.chain_name) for ch in unreal.IKRigController.get_controller(rig_dst).get_retarget_chains()]
        op0 = str(rc.get_op_name(1)) if rc.get_num_retarget_ops() > 1 else "None"
        L(f"mapping read from op '{op0}'")
        for n in names: L(f"  target chain {n} <- source {rc.get_source_chain(n, op0)}")
    except Exception as e: L(f"mapping report n/a {e}")
    unreal.EditorAssetLibrary.save_loaded_asset(rtg)
    objs = []
    for p in unreal.EditorAssetLibrary.list_assets(UNARMED, recursive=True):
        ad = unreal.EditorAssetLibrary.find_asset_data(p)
        if str(ad.asset_class_path.asset_name) in ("AnimSequence", "BlendSpace", "BlendSpace1D", "AnimBlueprint", "AnimMontage"):
            objs.append(ad)
    L(f"batch assets {len(objs)}: " + ", ".join(str(a.asset_name) for a in objs[:60]))
    out = unreal.IKRetargetBatchOperation.duplicate_and_retarget(objs, unreal.load_asset(MANNY), unreal.load_asset(BODY), rtg, suffix="_MH", target_path=P["anim_pkg"], use_source_path=False, include_referenced_assets=True, overwrite_existing_files=True)
    L(f"duplicate_and_retarget returned {len(out)}: " + ", ".join(str(getattr(a, 'package_name', a)) for a in out[:60]))
    unreal.EditorAssetLibrary.save_directory(P["anim_pkg"], only_if_is_dirty=False, recursive=True)
    unreal.EditorAssetLibrary.save_directory(RT, only_if_is_dirty=False, recursive=True)
    seq = unreal.load_asset(f"{P['anim_pkg']}/MF_Unarmed_Walk_Fwd_MH")
    ln = seq.get_play_length()
    rots = [tuple(round(v, 3) for v in (q.x, q.y, q.z, q.w)) for q in (unreal.AnimationLibrary.get_bone_pose_for_time(seq, "thigh_l", ln * f, False).rotation for f in (0, 0.25, 0.5))]
    L(f"verify thigh_l rot at 0/25/50%: {rots}")
    S.info.update(batch_assets=len(objs), retargeted=len(out), thigh_l_rotations=rots)
    # a retarget that left the clips in the reference pose gives three identical rotations
    S.ok = len(out) > 0 and unreal.EditorAssetLibrary.does_asset_exist(P["abp_retargeted"]) and len(set(rots)) > 1
    if not S.ok: L(f"retarget check failed: retargeted {len(out)}, ABP {P['abp_retargeted']} exists {unreal.EditorAssetLibrary.does_asset_exist(P['abp_retargeted'])}, distinct poses {len(set(rots))}")
except Exception:
    S.ok = False
    L("EXC " + traceback.format_exc())
L("END")
S.finish()
unreal.SystemLibrary.quit_editor()
