"""UE 5.8: numeric play check of the playable character, no screenshots. Plays <level> in the editor (PIE), lets the pawn settle, then runs it forward (+X) for a few seconds
and samples foot_l / foot_r / pelvis relative to the pawn every tick.
ok = the pawn travelled (> 500 cm), the locomotion AnimBP got a ground speed (mean > 100) and both feet step (height range > 25 cm; a character whose feet are pinned by the
Manny foot-IK Control Rig shows 6-10 cm, a working one 40-50 cm in the lab runs). The hair measurement (bounds centre of the Hair groom relative to the head bone) is only reported.
Run through run.py (env MHP_CONFIG, MHP_SCRIPTS). The editor quits itself at the end; a wall-clock watchdog ends a stuck run."""
import unreal, os, sys, time, traceback, math
sys.path.insert(0, os.environ["MHP_SCRIPTS"])
import mhp_common as C

cfg = C.load(); P = C.derive(cfg)
S = C.Stage("verify", P, unreal.log_warning)
L = S.L
les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem); ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
st = {"phase": "start", "rows": [], "idle": [], "hair": [], "t_wall": time.time()}
SETTLE, IDLE, RUN, SKIP = 4.0, 1.0, 5.0, 2.0  # game seconds


def body_of(pawn):
    for c in pawn.get_components_by_class(unreal.SkeletalMeshComponent):
        if c.get_name().startswith("Body"): return c


def rel(b, pawn, sock):
    p = b.get_socket_location(sock); q = pawn.get_actor_location(); return (p.x - q.x, p.y - q.y, p.z - q.z)


def finish(ok_msg=None):
    try: unreal.unregister_slate_post_tick_callback(st["h"])
    except Exception: pass
    if ok_msg: L(ok_msg)
    L("END"); S.finish()
    try: les.editor_request_end_play()
    except Exception: pass
    unreal.SystemLibrary.quit_editor()


def tick(dt):
    try:
        if time.time() - st["t_wall"] > 240:
            S.ok = False; finish("watchdog: no result after 240 s wall clock"); return
        gw = ues.get_game_world()
        if st["phase"] == "start":
            les.editor_request_begin_play(); st["phase"] = "wait"; return
        if gw is None: return
        gt = unreal.GameplayStatics.get_time_seconds(gw)
        pawn = unreal.GameplayStatics.get_player_pawn(gw, 0)
        if pawn is None: return
        b = body_of(pawn)
        if st["phase"] == "wait":
            ai = b.get_anim_instance(); L(f"pawn {pawn.get_class().get_name()} anim instance {ai.get_class().get_path_name() if ai else None}")
            st["phase"] = "settle"; st["g0"] = gt; return
        if st["phase"] == "settle":
            if gt - st["g0"] > SETTLE: st["phase"] = "idle"; st["g0"] = gt
            return
        ai = b.get_anim_instance()
        try: gs = float(ai.get_editor_property("GroundSpeed"))
        except Exception: gs = -1.0
        row = (gt - st["g0"], rel(b, pawn, "foot_l"), rel(b, pawn, "foot_r"), rel(b, pawn, "pelvis"), math.hypot(pawn.get_velocity().x, pawn.get_velocity().y), gs)
        if st["phase"] == "idle":
            st["idle"].append(row)
            if gt - st["g0"] > IDLE: st["phase"] = "run"; st["g0"] = gt; st["p0"] = pawn.get_actor_location()
            return
        if st["phase"] == "run":
            pawn.add_movement_input(unreal.Vector(1, 0, 0), 1.0)
            if gt - st["g0"] > SKIP:  # skip the acceleration + blend
                st["rows"].append(row)
                try:  # hair measurement is info only: a failure here must not fail the check
                    for c in pawn.get_components_by_class(unreal.GroomComponent):
                        if c.get_name().startswith("Hair"):
                            org, ext, rad = unreal.SystemLibrary.get_component_bounds(c); hp = b.get_socket_location("head")
                            if "hair_attach" not in st:
                                par = c.get_attach_parent()
                                st["hair_attach"] = f"{par.get_name() if par else None}:{c.get_attach_socket_name()}"
                            pl = pawn.get_actor_location()
                            st["hair"].append((org.x - hp.x, org.y - hp.y, org.z - hp.z, rad, hp.x - pl.x, hp.y - pl.y, hp.z - pl.z))
                            break
                except Exception as e:
                    st["hair_err"] = str(e)[:120]
            if gt - st["g0"] > RUN:
                p1 = pawn.get_actor_location(); p0 = st["p0"]
                st["moved"] = math.hypot(p1.x - p0.x, p1.y - p0.y); st["phase"] = "end"
            return
        if st["phase"] == "end":
            r = st["rows"]
            if not r: S.ok = False; finish("no samples"); return

            def rng(i, j): v = [x[i][j] for x in r]; return max(v) - min(v)
            zl, zr = rng(1, 2), rng(2, 2)
            gsm = sum(x[5] for x in r) / len(r); spd = sum(x[4] for x in r) / len(r)
            L(f"RUN n={len(r)} speed mean {spd:.0f} groundspeed mean {gsm:.0f} moved {st['moved']:.0f} cm")
            L(f"foot_l.z range {zl:.1f}  foot_r.z range {zr:.1f}   (idle: {len(st['idle'])} samples)")
            S.info.update(moved_cm=round(st["moved"]), speed_mean=round(spd), groundspeed_mean=round(gsm), foot_l_z_range=round(zl, 1), foot_r_z_range=round(zr, 1))
            h = st["hair"]
            if h:
                def sd(k): m = sum(x[k] for x in h) / len(h); return (sum((x[k] - m) ** 2 for x in h) / len(h)) ** 0.5
                S.info.update(hair_bounds_offset_std_cm=[round(sd(0), 1), round(sd(1), 1), round(sd(2), 1)], head_bone_offset_std_cm=[round(sd(4), 1), round(sd(5), 1), round(sd(6), 1)], hair_bounds_radius_cm=round(h[0][3], 1), hair_attach=st.get("hair_attach"))
                L(f"hair bounds centre relative to head bone: std x/y/z {sd(0):.1f}/{sd(1):.1f}/{sd(2):.1f} cm; head bone relative to pawn: std {sd(4):.1f}/{sd(5):.1f}/{sd(6):.1f} cm (a hair rigid to the capsule would show the second number; info only), radius {h[0][3]:.1f}")
            else:
                L("no Hair groom component found on the pawn")
            S.ok = st["moved"] > 500 and gsm > 100 and zl > 25 and zr > 25
            if not S.ok: L("play check failed: moved > 500, groundspeed mean > 100 and both foot z ranges > 25 are required")
            finish()
    except Exception:
        S.ok = False; L("EXC " + traceback.format_exc()); finish()


try:
    L(f"load {les.load_level(P['level'])}")
    st["h"] = unreal.register_slate_post_tick_callback(tick)
except Exception:
    S.ok = False; L("EXC " + traceback.format_exc()); L("END"); S.finish(); unreal.SystemLibrary.quit_editor()
