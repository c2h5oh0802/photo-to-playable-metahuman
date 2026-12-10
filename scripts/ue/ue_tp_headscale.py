"""UE 5.8, third person step 3 (optional, cfg['play']['head_scale_pct']): copy the NoCR AnimBP to ABP_Unarmed_MH_NoCR_HS<pct> with a Transform (Modify) Bone node on `head`
that scales the head bone to <pct>% (component-space chain LocalToComponent -> ModifyBone -> ComponentToLocal before Output Pose). The groom attached to the head follows the scale.
Run through run.py (env MHP_CONFIG, MHP_SCRIPTS)."""
import unreal, os, sys, traceback
sys.path.insert(0, os.environ["MHP_SCRIPTS"])
import mhp_common as C

cfg = C.load(); P = C.derive(cfg)
S = C.Stage("tp_headscale", P, unreal.log_warning)
L = S.L
eal = unreal.EditorAssetLibrary; BEL = unreal.BlueprintEditorLibrary; BPL = unreal.BlueprintGraphPinLibrary


def pins(n): return [(str(BPL.get_pin_name(p)), str(BPL.get_pin_direction(p))) for p in BEL.list_all_pins(n)]


def pin(n, name, direction):
    for p in BEL.list_all_pins(n):
        if str(BPL.get_pin_name(p)) == name and direction in str(BPL.get_pin_direction(p)).upper(): return p
    raise KeyError(f"{name}/{direction} in {pins(n)}")


try:
    pct = cfg.get("play", {}).get("head_scale_pct")
    if not pct: raise RuntimeError("play.head_scale_pct is not set")
    SRC, DST = P["abp_nocr"], P["abp_headscale"]
    if not eal.does_asset_exist(DST): eal.duplicate_asset(SRC, DST)
    abp = unreal.load_asset(DST); g = BEL.find_graph(abp, "AnimGraph"); ge = unreal.BlueprintGraphEditor.get_graph_editor(g)
    root = [n for n in ge.list_all_nodes() if str(BEL.get_node_title(n)) == "Output Pose"][0]
    res_pin = [p for p in BEL.list_all_pins(root) if "INPUT" in str(BPL.get_pin_direction(p)).upper()][0]
    srcs = BPL.list_connected_pins(res_pin); L(f"Result connected to {len(srcs)} pin(s)")
    src_pin = srcs[0]
    l2c = ge.create_node_from_name("Animation|ConvertSpaces|LocalToComponent", unreal.Vector2D(300, 600), [])
    mb = ge.create_node_from_name("Animation|SkeletalControls|Transform(Modify)Bone", unreal.Vector2D(600, 600), [])
    c2l = ge.create_node_from_name("Animation|ConvertSpaces|ComponentToLocal", unreal.Vector2D(900, 600), [])
    L(f"created: {l2c} / {mb} / {c2l}")
    sc = float(pct) / 100.0  # scale `head` in bone (local) space, replace mode
    nd = mb.get_editor_property("node"); br = nd.get_editor_property("bone_to_modify"); br.set_editor_property("bone_name", "head"); nd.set_editor_property("bone_to_modify", br)
    nd.set_editor_property("scale_mode", unreal.BoneModificationMode.BMM_REPLACE); nd.set_editor_property("scale_space", unreal.BoneControlSpace.BCS_BONE_SPACE)
    nd.set_editor_property("scale", unreal.Vector(sc, sc, sc)); mb.set_editor_property("node", nd)
    nd2 = mb.get_editor_property("node"); L(f"readback bone {nd2.get_editor_property('bone_to_modify').get_editor_property('bone_name')} mode {nd2.get_editor_property('scale_mode')} space {nd2.get_editor_property('scale_space')} scale {nd2.get_editor_property('scale')}")
    try: BPL.set_pin_value(pin(mb, "Scale", "INPUT"), f"{sc},{sc},{sc}"); L("set Scale pin value ok")  # the pin-exposed default must carry the value too
    except Exception as e: L(f"set Scale pin value: {str(e)[:120]}")
    BPL.break_pin_links(res_pin)  # wiring: src -> L2C -> ModifyBone -> C2L -> Result
    ok = [BPL.try_create_connection(src_pin, pin(l2c, "LocalPose", "INPUT")), BPL.try_create_connection(pin(l2c, "ComponentPose", "OUTPUT"), pin(mb, "ComponentPose", "INPUT")),
          BPL.try_create_connection(pin(mb, "Pose", "OUTPUT"), pin(c2l, "ComponentPose", "INPUT")), BPL.try_create_connection(pin(c2l, "Pose", "OUTPUT"), res_pin)]
    L(f"connections {ok}")
    BEL.compile_blueprint(abp)
    errs = ge.list_nodes_with_errors(); L(f"nodes with errors: {len(errs)}")
    for n in errs: L(f"   err node {BEL.get_node_title(n)}: {n.error_msg}")
    L(f"saved {eal.save_loaded_asset(abp)}")
    S.info.update(scale=sc, connections=ok, errors=len(errs))
    S.ok = all(ok) and not errs
except Exception:
    S.ok = False
    L("EXC " + traceback.format_exc())
L("END")
S.finish()
unreal.SystemLibrary.quit_editor()
