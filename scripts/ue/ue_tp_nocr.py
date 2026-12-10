"""UE 5.8, third person step 2: copy the retargeted AnimBP and take the Manny foot-IK Control Rig node out of its AnimGraph
(<anim_pkg>/ABP_Unarmed_MH -> ABP_Unarmed_MH_NoCR). With the node in place the MetaHuman's feet stay pinned to the floor while running (foot height range 6-10 cm
instead of ~45 cm in the lab character). Run through run.py (env MHP_CONFIG, MHP_SCRIPTS)."""
import unreal, os, sys, traceback
sys.path.insert(0, os.environ["MHP_SCRIPTS"])
import mhp_common as C

cfg = C.load(); P = C.derive(cfg)
S = C.Stage("tp_nocr", P, unreal.log_warning)
L = S.L
SRC, DST = P["abp_retargeted"], P["abp_nocr"]
bel = unreal.BlueprintEditorLibrary; pin = unreal.BlueprintGraphPinLibrary; eal = unreal.EditorAssetLibrary
try:
    if not eal.does_asset_exist(DST): L(f"duplicate {eal.duplicate_asset(SRC, DST)}")
    abp = unreal.load_asset(DST); g = bel.find_graph(abp, "AnimGraph"); ge = unreal.BlueprintGraphEditor.get_graph_editor(g)
    nodes = ge.list_all_nodes()

    def pstr(p): return f"{pin.get_pin_name(p)}[{pin.get_pin_direction(p).name[5:8]}] <-> {[str(pin.get_pin_name(c)) + '@' + bel.get_node_title(pin.get_owning_node(c)) for c in pin.list_connected_pins(p)]}"
    for n in nodes: L(f"{type(n).__name__} | {bel.get_node_title(n)}")
    cr = next((n for n in nodes if type(n).__name__ == "AnimGraphNode_ControlRig"), None)
    L(f"control rig node {cr}")
    bypassed = False
    if cr is not None:
        ins = [p for p in bel.list_all_pins(cr) if pin.get_pin_direction(p) == unreal.EdGraphPinDirection.EGPD_INPUT and pin.list_connected_pins(p) and "pose" in str(pin.get_pin_type_display_string(p)).lower()]
        outs = [p for p in bel.list_all_pins(cr) if pin.get_pin_direction(p) == unreal.EdGraphPinDirection.EGPD_OUTPUT and pin.list_connected_pins(p)]
        L(f"pose inputs with links: {len(ins)}, outputs with links: {len(outs)}")
        if len(ins) == 1 and len(outs) == 1:
            src = pin.list_connected_pins(ins[0])[0]; dsts = pin.list_connected_pins(outs[0])
            pin.break_pin_links(ins[0]); pin.break_pin_links(outs[0])
            ok_links = [pin.try_create_connection(src, d) for d in dsts]
            for d, ok in zip(dsts, ok_links): L(f"bypass {pstr(src)} -> {pstr(d)}: {ok}")
            ge.remove_nodes([cr])
            bypassed = all(ok_links)
    bel.compile_blueprint(abp)
    errs = len(ge.list_nodes_with_errors()); L(f"nodes with errors: {errs}")
    L(f"saved {eal.save_loaded_asset(abp)}")
    S.info.update(had_control_rig=cr is not None, bypassed=bypassed, errors=errs)
    S.ok = errs == 0 and (cr is None or bypassed)
    if cr is None: L("warning: no Control Rig node found in the AnimGraph, nothing to bypass")
except Exception:
    S.ok = False
    L("EXC " + traceback.format_exc())
L("END")
S.finish()
unreal.SystemLibrary.quit_editor()
