"""UE 5.8: pictures of the playable character in motion, to check a garment for poke-through (run.py CONFIG --motion-shots).
Loads <level> (made by the playable stage), spawns the playable Blueprint, runs the editor in simulate mode, sets the body to fixed frames of the
retargeted animations (jog, attack 1 / 2, jump, charged attack) and takes a torso picture from the front, side and back of each:
<work>/shots_motion/<anim>_<percent>_<view>.png (1280x720), 33 pictures. With MHP_MOTION_BODY=1 each picture is also taken with every
component except Body and Face hidden (<name>_body.png), to tell the animation's own intersections (a fist in the face) from the garment's.
ok = every picture file exists and is not tiny. It cannot tell if the picture is good: look at it. The level is NOT saved.
Run through run.py (env MHP_CONFIG, MHP_SCRIPTS)."""
import unreal, os, sys, math, time, traceback
sys.path.insert(0, os.environ["MHP_SCRIPTS"])
import mhp_common as C

cfg = C.load(); P = C.derive(cfg)
S = C.Stage("motion_shots", P, unreal.log_warning)
L = S.L
SHOT = P["work"] + "/shots_motion"; os.makedirs(SHOT, exist_ok=True)
les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem); ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
A = P["anim_pkg"] + "/"
POSES = [("jog", A + "MF_Unarmed_Jog_Fwd_MH", f) for f in (0.0, 0.25, 0.5, 0.75)] + \
        [("atk1", A + "MM_Attack_01_MH", f) for f in (0.3, 0.5, 0.7)] + [("atk2", A + "MM_Attack_02_MH", f) for f in (0.4, 0.6)] + \
        [("jump", A + "MM_Jump_MH", 0.5), ("charged", A + "MM_ChargedAttack_MH", 0.5)]
# (name, what to frame, yaw around the character in degrees (0 = from the front, +X), frame height in cm, animation, position 0..1, body only)
VIEWS = []
for tag, path, f in POSES:
    for vn, yaw in (("front", 0), ("side", 90), ("back", 180)):
        for body_only in ((False, True) if os.environ.get("MHP_MOTION_BODY") == "1" else (False,)):
            VIEWS.append((f"{tag}_{int(f*100):02d}_{vn}" + ("_body" if body_only else ""), "torso", yaw, 95, path, f, body_only))
st = {"phase": "start", "ticks": 0, "i": 0, "sub": 0, "t0": time.time(), "files": []}


def find(w, label):
    for a in unreal.GameplayStatics.get_all_actors_of_class(w, unreal.Actor):
        if a.get_actor_label() == label: return a


def comp(a, prefix):
    for c in a.get_components_by_class(unreal.SkeletalMeshComponent):
        if c.get_name().startswith(prefix): return c


def finish():
    try: unreal.unregister_slate_post_tick_callback(st["h"])
    except Exception: pass
    ok = len(st["files"]) == len(VIEWS) and all(os.path.isfile(f) and os.path.getsize(f) > 20000 for f in st["files"])
    S.ok = ok; S.info["shots"] = [os.path.basename(f) for f in st["files"]]
    if not ok: L(f"missing or tiny pictures: have {len(st['files'])} of {len(VIEWS)}")
    L("END"); S.finish()
    try: les.editor_request_end_play()
    except Exception: pass
    unreal.SystemLibrary.quit_editor()


try:
    L(f"load level {les.load_level(P['level'])}")
    w = ues.get_editor_world(); eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    ps = next((a for a in unreal.GameplayStatics.get_all_actors_of_class(w, unreal.PlayerStart)), None)
    loc = ps.get_actor_location() if ps else unreal.Vector(0, 0, 100)
    char = eas.spawn_actor_from_object(unreal.load_asset(P["playable_bp"]), loc, unreal.Rotator(0, 0, 0)); char.set_actor_label("SNAP_Char")
    cam = eas.spawn_actor_from_class(unreal.CineCameraActor, unreal.Vector(300, 0, 150)); cam.set_actor_label("SNAP_Cam")
    fill = eas.spawn_actor_from_class(unreal.PointLight, unreal.Vector(300, 0, 150)); fill.set_actor_label("SNAP_Fill")
    sc = cfg.get("snapshot", {})
    for a in unreal.GameplayStatics.get_all_actors_of_class(w, unreal.DirectionalLight):  # the level's sun shines from behind the character (which faces +X): turn it to the camera side
        a.set_actor_rotation(unreal.Rotator(roll=0, pitch=float(sc.get("sun_pitch", -35)), yaw=float(sc.get("sun_yaw", 205))), False); L(f"sun {a.get_actor_label()} turned")
    try:  # a fill light that follows the camera; intensity 0 = off
        flc = fill.get_component_by_class(unreal.PointLightComponent)
        flc.set_editor_property("intensity", float(sc.get("fill_intensity", 0.0))); flc.set_editor_property("attenuation_radius", 1500.0)
    except Exception as e: L(f"fill light: {e}")
    try:  # CineCamera defaults blur anything near (depth of field) and expose for a bright sky: turn the blur off and pull the exposure down
        cc = cam.get_cine_camera_component()
        fs = cc.get_editor_property("focus_settings"); fs.set_editor_property("focus_method", unreal.CameraFocusMethod.DISABLE); cc.set_editor_property("focus_settings", fs)
        cc.set_editor_property("current_aperture", 16.0)
        pp = cc.get_editor_property("post_process_settings")
        pp.set_editor_property("override_auto_exposure_bias", True); pp.set_editor_property("auto_exposure_bias", float(sc.get("exposure_bias", 0.0)))
        cc.set_editor_property("post_process_settings", pp); cc.set_editor_property("post_process_blend_weight", 1.0)
        L("camera: depth of field off, exposure bias %s" % sc.get("exposure_bias", 0.0))
    except Exception as e: L(f"camera settings: {e}")
    st["h"] = None
except Exception:
    S.ok = False; L("EXC " + traceback.format_exc()); L("END"); S.finish(); unreal.SystemLibrary.quit_editor(); raise SystemExit


def aim(gw, view):
    name, what, yaw, fh = view[:4]
    ch = find(gw, "SNAP_Char"); cam = find(gw, "SNAP_Cam"); fl = find(gw, "SNAP_Fill")
    body, face = comp(ch, "Body"), comp(ch, "Face")
    cc = cam.get_cine_camera_component()
    sensor_h = cc.get_editor_property("filmback").get_editor_property("sensor_height"); f = cc.get_editor_property("current_focal_length")
    vfov = 2 * math.atan(sensor_h / (2 * f))
    if what == "face":
        tgt = (face.get_socket_location("FACIAL_L_Eye") + face.get_socket_location("FACIAL_R_Eye")) * 0.5; tgt.z -= 1.5
    elif what == "torso":
        tgt = body.get_socket_location("spine_04")
    else:
        org, ext, rad = unreal.SystemLibrary.get_component_bounds(body); tgt = org; fh = 2 * ext.z * 1.15
    dist = (fh / 2) / math.tan(vfov / 2)
    a = math.radians(yaw) + math.radians(0)
    ch_yaw = ch.get_actor_rotation().yaw
    cpos = tgt + unreal.Vector(dist * math.cos(a), dist * math.sin(a), 0)
    cam.set_actor_location_and_rotation(cpos, unreal.MathLibrary.find_look_at_rotation(cpos, tgt), False, False)
    fl.set_actor_location(cpos + unreal.Vector(0, 0, 40), False, False)
    return name


def tick(dt):
    try:
        if time.time() - st["t0"] > 1500:
            L("watchdog: 1500 s"); finish(); return
        if st["phase"] == "start":
            les.editor_play_simulate(); st["phase"] = "waitpie"; return
        gw = ues.get_game_world()
        if gw is None: return
        st["ticks"] += 1
        if st["phase"] == "waitpie":
            if st["ticks"] < 90: return
            for cmd in ("r.TextureStreaming 0", "r.ForceLOD 0"): unreal.SystemLibrary.execute_console_command(gw, cmd)
            st["phase"] = "warm"; st["ticks"] = 0; st["tw"] = time.time(); aim(gw, VIEWS[0]); return
        if st["phase"] == "warm":
            if st["ticks"] < 500 or time.time() - st["tw"] < 25: return  # idle pose settles, streaming and auto exposure adapt
            st["phase"] = "shoot"; st["ticks"] = 0; st["sub"] = 0; return
        if st["i"] >= len(VIEWS):
            finish(); return
        v = VIEWS[st["i"]]
        if st["sub"] == 0:
            body = comp(find(gw, "SNAP_Char"), "Body")
            if st.get("posed") != (v[4], v[5]):
                anim = unreal.load_asset(v[4])
                body.play_animation(anim, False); ln = anim.get_play_length(); body.set_position(ln * v[5], False); body.stop()
                st["posed"] = (v[4], v[5]); L(f"pose {v[4]} at {v[5]} of {ln:.2f}s")
                st["sub"] = 10; st["ticks"] = 0; return
            for c in find(gw, "SNAP_Char").get_components_by_class(unreal.SkeletalMeshComponent):
                if not (c.get_name().startswith("Body") or c.get_name().startswith("Face")):
                    c.set_visibility(not v[6], True)
                    if not st.get("logged"): L(f"component {c.get_name()} hidden={v[6]}")
            st["logged"] = True
            aim(gw, v); st["sub"] = 1; st["ticks"] = 0; return
        if st["sub"] == 10:
            if st["ticks"] >= 40: st["sub"] = 0
            return
        if st["sub"] == 1 and st["ticks"] >= 60:  # first shot after moving the camera shows the old view: take a throw-away one
            unreal.AutomationLibrary.take_high_res_screenshot(1280, 720, os.path.join(SHOT, "_prime.png"), find(gw, "SNAP_Cam")); st["sub"] = 2; st["ticks"] = 0; return
        if st["sub"] == 2 and st["ticks"] >= 60:
            out = os.path.join(SHOT, v[0] + ".png")
            if os.path.isfile(out): os.remove(out)
            unreal.AutomationLibrary.take_high_res_screenshot(1280, 720, out, find(gw, "SNAP_Cam")); st["sub"] = 3; st["ticks"] = 0; return
        if st["sub"] == 3 and st["ticks"] >= 90:
            out = os.path.join(SHOT, v[0] + ".png")
            L(f"shot {v[0]} exists {os.path.isfile(out)}")
            if os.path.isfile(out): st["files"].append(out)
            st["i"] += 1; st["sub"] = 0; st["ticks"] = 0
    except Exception:
        S.ok = False; L("EXC tick " + traceback.format_exc()); finish()


st["h"] = unreal.register_slate_post_tick_callback(tick)
