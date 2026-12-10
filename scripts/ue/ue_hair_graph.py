"""UE 5.8, third person, custom groom only: BeginPlay -> Hair.AttachToComponent(Body, socket 'head', KeepRelative) in the playable Blueprint's event graph.
Reason: the Blueprint component API cannot store a parent socket, so without this the hair stays rigid to the capsule while the head animates. Re-runnable (removes the nodes of an earlier run).
Run through run.py (env MHP_CONFIG, MHP_SCRIPTS)."""
import unreal, os, sys, traceback
sys.path.insert(0, os.environ["MHP_SCRIPTS"])
import mhp_common as C

cfg = C.load(); P = C.derive(cfg)
S = C.Stage("hair_graph", P, unreal.log_warning)
L = S.L
bel = unreal.BlueprintEditorLibrary; pin = unreal.BlueprintGraphPinLibrary
try:
    bp = unreal.load_asset(P["playable_bp"])
    names = [n for n in bel.list_member_variable_names(bp) if "/Script/" not in n]
    L("vars: " + ", ".join(names))
    hair_var = next((n for n in names if n.lower().startswith("hair") and "groom" not in n.lower()), None) or "Hair"
    body_var = next((n for n in names if n.lower() == "body"), None) or "Body"
    L(f"hair var {hair_var}, body var {body_var}")
    graph = bel.find_event_graph(bp); ge = unreal.BlueprintGraphEditor.get_graph_editor(graph)
    # drop a duplicate BeginPlay (and the nodes wired to it) left by an earlier run; the MetaHuman BP already owns one BeginPlay node
    beg = [n for n in ge.list_all_nodes() if bel.get_node_title(n) == "Event BeginPlay"]
    L(f"BeginPlay nodes: {[n.get_name() for n in beg]}")
    keep = next((n for n in beg if not pin.list_connected_pins(bel.find_then_pin(n))), None) or beg[0]
    junk = [n for n in ge.list_all_nodes() if bel.get_node_title(n) in ("Attach Component To Component", "Get Hair") or (bel.get_node_title(n) == "Event BeginPlay" and n != keep)]
    junk += [n for n in ge.list_all_nodes() if bel.get_node_title(n) == "Get Body" and any(bel.get_node_title(pin.get_owning_node(c)) == "Attach Component To Component" for p in bel.list_all_pins(n) for c in pin.list_connected_pins(p))]
    if junk: L(f"removed {ge.remove_nodes(list(dict.fromkeys(junk)))} old nodes")
    ev = keep; L(f"event node {ev.get_name()}")
    ev_then = bel.find_then_pin(ev)
    att = ge.add_call_function_node("/Script/Engine.SceneComponent:K2_AttachToComponent"); L(f"attach node {att}")
    g_hair = ge.add_get_member_variable_node(hair_var); g_body = ge.add_get_member_variable_node(body_var)
    bel.set_node_pos(att, unreal.IntPoint(380, 0)); bel.set_node_pos(g_hair, unreal.IntPoint(120, -200)); bel.set_node_pos(g_body, unreal.IntPoint(120, -120))

    def out_pin(n): return next(p for p in bel.list_all_pins(n) if pin.get_pin_direction(p) == unreal.EdGraphPinDirection.EGPD_OUTPUT)

    def in_pin(n, name): return next(p for p in bel.list_all_pins(n) if str(pin.get_pin_name(p)) == name)
    conns = [pin.try_create_connection(ev_then, bel.find_execute_pin(att)),
             pin.try_create_connection(bel.find_self_pin(att), out_pin(g_hair)),
             pin.try_create_connection(in_pin(att, "Parent"), out_pin(g_body))]
    L(f"exec / self<-hair / parent<-body: {conns}")
    L(f"socket {pin.set_pin_value(in_pin(att, 'SocketName'), 'head')}")
    for rule in ("LocationRule", "RotationRule", "ScaleRule"): L(f"{rule} {pin.set_pin_value(in_pin(att, rule), 'KeepRelative')}")
    unreal.BlueprintEditorLibrary.compile_blueprint(bp)
    bad = ge.list_nodes_with_errors(); L(f"nodes with errors: {len(bad)}")
    for n in bad: L("   ERR " + bel.get_node_title(n))
    saved = unreal.EditorAssetLibrary.save_loaded_asset(bp); L(f"saved {saved}")
    S.info.update(connections=conns, errors=len(bad))
    S.ok = bool(all(conns) and not bad and saved)
except Exception:
    S.ok = False
    L("EXC " + traceback.format_exc())
L("END")
S.finish()
unreal.SystemLibrary.quit_editor()
