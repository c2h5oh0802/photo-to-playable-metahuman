#!/usr/bin/env python3
"""Driver: bald head model -> playable MetaHuman character in an Unreal Engine 5.8 project (Third Person template).

  python run.py config.json --check            check paths, plugins, template content, disk space; run nothing
  python run.py config.json                    run every stage in order, stop at the first failure
  python run.py config.json --from rig         start at a stage (--to / --only work too)
  python run.py config.json --resume           skip stages that already finished ok
  python run.py config.json --dry-run          print the commands only
  python run.py config.json --groom-thumbs     export Epic's beard / mustache thumbnails to <work>/groom_thumbs/ (to pick grooms.beard / mustache); runs no stage
  python run.py config.json --motion-shots     after the playable stage: 33 torso pictures in fixed animation frames to <work>/shots_motion/ (garment poke-through check)

Stages (Blender = bpy script, UE = headless editor python):
  prep      Blender  decimate the head OBJ                          measure   Blender  crown / chin height
  export    Blender  portrait + head mesh                           conform   UE       fit a MetaHuman to the head
            (with conform.body_mesh: UE exports that body, Blender places the head on its neck, then head and body are fitted together;
             with conform.from_character: a copy of that edited MetaHuman is fitted to its own head instead of a new character)
  rig       UE       cloud auto-rig                                 look      UE       read iris / skin / brow / hair color from input.portrait (only when set)
  build     UE       textures, eyes, makeup, Blueprint
  hair      UE       import your groom .abc -> no-sim copy -> Blueprint   (only when hair.abc is set, else the stock hair of the build stays)
  retarget  UE       Manny -> MetaHuman IK retarget of the template's locomotion
  nocr      UE       take the Manny foot-IK Control Rig out of the retargeted AnimBP
  headscale UE       scale the head bone in the AnimBP                    (only when play.head_scale_pct is set)
  playable  UE       playable Blueprint (+ hair attach with a custom groom), game mode, test level
  verify    UE       play the level headless, run forward, check travel / ground speed / foot stepping
  snapshot  UE       pictures of the finished character (face front / 3-4 / side, body) in <work>/shots/: LOOK AT THEM, no number can judge a face
Everything it writes goes to <paths.work_dir>/<name>/ (logs, result_*.json, state.json) and /Game/<asset_root>/<name>/ in the UE project.
Windows only (taskkill, drive letters). Python 3.8+, standard library only."""
import argparse, json, os, shutil, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
UE_SCRIPTS = HERE / "scripts" / "ue"
BL_SCRIPTS = HERE / "scripts" / "blender"
sys.path.insert(0, str(UE_SCRIPTS))
import mhp_common as C

STAGES = ["prep", "measure", "export", "conform", "rig", "look", "build", "hair", "retarget", "nocr", "headscale", "playable", "verify", "snapshot"]
DEFAULT_TIMEOUT_MIN = {"prep": 10, "measure": 5, "export": 10, "conform": 20, "rig": 30, "build": 45,
                       "look": 10, "hair": 30, "retarget": 20, "body_fit": 10, "body_detail": 10, "char_head": 10, "nocr": 10, "headscale": 10, "playable": 15, "verify": 10, "snapshot": 10,
                       "motion_shots": 30}
MIN_FREE_GB = 10
TEMPLATE_FILES = ["Content/Characters/Mannequins/Meshes/SKM_Manny_Simple.uasset", "Content/ThirdPerson/Blueprints/BP_ThirdPersonCharacter.uasset",
                  "Content/ThirdPerson/Blueprints/BP_ThirdPersonGameMode.uasset"]


def ue_scripts(stage, P):
    """The UE scripts of a stage, run one editor session each. Result file of ue_X.py is result_X.json."""
    if stage == "hair":
        return ["ue_hair_import", "ue_hair_nosim", "ue_hair_bp"]
    if stage == "playable":
        return ["ue_tp_build"] + (["ue_hair_fix", "ue_hair_graph"] if P["custom_hair"] else [])
    return {"conform": ["ue_conform"], "rig": ["ue_rig"], "look": ["ue_look"], "build": ["ue_build"], "retarget": ["ue_tp_retarget"], "nocr": ["ue_tp_nocr"],
            "headscale": ["ue_tp_headscale"], "verify": ["ue_verify"], "snapshot": ["ue_snapshot"]}[stage]


def drop_stale_playable(cfg, P):
    """The playable Blueprint is a copy of the assembled one. A reused copy keeps the grooms of an earlier run, and a groom binding cannot be set from Python
    (measured 2026-12-10: a beard added to the build config never reached the playable BP), so the copy is made fresh: delete the file while no editor runs."""
    pkg = P["playable_bp"]
    if not pkg.startswith("/Game/MHPipe/"):
        return
    f = Path(cfg["paths"]["ue_project"]).parent / "Content" / (pkg[len("/Game/"):] + ".uasset")
    if f.is_file():
        f.unlink()
        print(f"[playable] removed the earlier copy {f.name}; it is copied again from the assembled Blueprint")


def fail(msg, code=1):
    print("ERROR:", msg, file=sys.stderr)
    sys.exit(code)


def resolve_config(cfg_path):
    """Load the config, make every path absolute (relative ones are relative to the config file), write the resolved copy for the UE scripts."""
    cfg_path = Path(os.path.abspath(cfg_path))
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    base = cfg_path.parent

    def absp(v):
        return C.fwd(os.path.abspath(os.path.join(base, v))) if v else v  # abspath, not resolve(): keep junction / subst drive letters as typed

    for k in ("ue_editor", "ue_project", "blender", "work_dir"):
        if not cfg.get("paths", {}).get(k):
            fail(f"config: paths.{k} is missing")
        cfg["paths"][k] = absp(cfg["paths"][k])
    inp = cfg.setdefault("input", {})
    for k in ("obj", "prep_blend", "portrait", "portrait_bald"):
        if inp.get(k):
            inp[k] = absp(inp[k])
    if cfg.get("hair", {}).get("abc"):
        cfg["hair"]["abc"] = absp(cfg["hair"]["abc"])
    try:
        P = C.derive(cfg)
    except ValueError as e:
        fail(f"config: {e}")
    os.makedirs(P["work"], exist_ok=True)
    resolved = P["work"] + "/config.resolved.json"
    Path(resolved).write_text(json.dumps(cfg, indent=1), encoding="utf-8")
    return cfg, P, resolved


def check(cfg, P, todo):
    """Print a checklist; return True when nothing blocks a run."""
    ok = True

    def item(good, text, hard=True):
        nonlocal ok
        print(("  ok   " if good else ("  FAIL " if hard else "  warn ")) + text)
        if not good and hard:
            ok = False

    pa = cfg["paths"]
    item(Path(pa["ue_editor"]).is_file(), f"UnrealEditor.exe: {pa['ue_editor']}")
    item(Path(pa["ue_project"]).is_file(), f"UE project: {pa['ue_project']}")
    item(Path(pa["blender"]).is_file(), f"Blender: {pa['blender']}")
    inp = cfg["input"]
    if inp.get("prep_blend"):
        item(Path(inp["prep_blend"]).is_file(), f"input.prep_blend: {inp['prep_blend']}")
    else:
        item(bool(inp.get("obj")) and Path(inp["obj"]).is_file(), f"input.obj: {inp.get('obj')}")
    try:
        plugins = {p["Name"]: p.get("Enabled", False) for p in json.loads(Path(pa["ue_project"]).read_text(encoding="utf-8")).get("Plugins", [])}
    except Exception as e:
        plugins = {}
        item(False, f"cannot read the .uproject: {e}")
    need = ["PythonScriptPlugin", "EditorScriptingUtilities", "MetaHumanCharacter"] + (["AlembicHairImporter"] if "hair" in todo and P["custom_hair"] else [])
    for pl in need:
        item(bool(plugins.get(pl)), f"plugin {pl} enabled in the .uproject")
    if any(s in todo for s in ("retarget", "nocr", "headscale", "playable", "verify", "snapshot")):
        proj_dir = Path(pa["ue_project"]).parent
        for f in TEMPLATE_FILES:
            item((proj_dir / f).is_file(), f"Third Person template content: {f}")
    if "look" in todo and cfg["input"].get("portrait"):
        for k in ("portrait", "portrait_bald"):
            if cfg["input"].get(k):
                item(Path(cfg["input"][k]).is_file() and Path(cfg["input"][k]).suffix.lower() in (".png", ".jpg", ".jpeg"), f"input.{k} is a PNG or JPG file: {cfg['input'][k]}")
    if "hair" in todo and P["custom_hair"]:
        item(Path(cfg["hair"]["abc"]).is_file(), f"hair.abc: {cfg['hair']['abc']}")
        item(bool(cfg["hair"].get("xf")) and len(cfg["hair"]["xf"]) == 5, "hair.xf [x, y, z, yaw, scale]")
    if "playable" in todo and P["custom_hair"]:
        item(bool(cfg.get("play", {}).get("hair_attach")), "play.hair_attach {loc, rot, scale}")
    for label, path in (("work_dir", pa["work_dir"]), ("UE project", pa["ue_project"])):
        d = Path(path)
        while not d.exists() and d != d.parent:
            d = d.parent
        free = shutil.disk_usage(d).free / 1024 ** 3
        item(free >= MIN_FREE_GB, f"free space for {label} ({d.drive or d}): {free:.0f} GB (need {MIN_FREE_GB}+)")
    item(Path(P["work"]).is_dir(), f"work folder: {P['work']}")
    return ok


def tail(path, n=25):
    try:
        lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return "(no log)"
    return "\n".join(lines[-n:])


def run_proc(cmd, env, log, timeout_s, dry):
    """cmd is a list (Blender) or a ready command-line string (UE: its -ExecCmds="py ..." needs the quote after the =). Returns exit code, or None on timeout."""
    print("   $", cmd if isinstance(cmd, str) else " ".join(f'"{c}"' if " " in c else c for c in cmd))
    if dry:
        return 0
    with open(log, "w", encoding="utf-8", errors="replace") as lf:
        p = subprocess.Popen(cmd, env=env, stdout=lf, stderr=subprocess.STDOUT)
        try:
            return p.wait(timeout=timeout_s)
        except subprocess.TimeoutExpired:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
            return None


def timeout_s(cfg, stage):
    return cfg.get("timeouts_min", {}).get(stage, DEFAULT_TIMEOUT_MIN[stage]) * 60


def run_blender(cfg, P, stage, script, args, env_extra, blend, dry):
    pa = cfg["paths"]
    cmd = [pa["blender"], "-b", "--factory-startup"] + ([blend] if blend else []) + ["-P", str(BL_SCRIPTS / script), "--"] + args
    env = dict(os.environ, **env_extra)
    os.makedirs(P["logs"], exist_ok=True)
    log = f"{P['logs']}/{stage}.log"
    rc = run_proc(cmd, env, log, timeout_s(cfg, stage), dry)
    return rc, log


def stage_prep(cfg, P, resolved, dry):
    inp = cfg["input"]
    if inp.get("prep_blend"):
        return True, "input.prep_blend given, skipped", None
    if not inp.get("obj"):
        return False, "set input.obj (bald head OBJ) or input.prep_blend", None
    faces = int(inp.get("target_faces", 100000))
    rc, log = run_blender(cfg, P, "prep", "bl_prep_obj.py", [inp["obj"], P["blend"], str(faces)], {}, None, dry)
    good = dry or (rc == 0 and Path(P["blend"]).is_file())
    return good, f"exit {rc}", log


def stage_measure(cfg, P, resolved, dry):
    inp = cfg["input"]
    out = f"{P['work']}/measure.json"
    if inp.get("crown_z") is not None and inp.get("chin_z") is not None:
        if not dry:
            Path(out).write_text(json.dumps({"crown_z": inp["crown_z"], "chin_z": inp["chin_z"], "method": "config"}, indent=1), encoding="utf-8")
        return True, f"crown {inp['crown_z']} chin {inp['chin_z']} from the config", None
    rc, log = run_blender(cfg, P, "measure", "bl_measure.py", [out], {}, P["blend"], dry)
    if dry:
        return True, "dry run", log
    if rc != 0 or not Path(out).is_file():
        return False, f"exit {rc}, no measure.json", log
    m = json.loads(Path(out).read_text(encoding="utf-8"))
    if m.get("warning"):
        return False, f"{m['warning']}  (measured: {m})", log
    return True, f"crown {m['crown_z']} chin {m['chin_z']} ({m['method']})", log


def stage_export(cfg, P, resolved, dry):
    mj, inp = Path(f"{P['work']}/measure.json"), cfg["input"]
    if mj.is_file():
        m = json.loads(mj.read_text(encoding="utf-8"))
    elif inp.get("crown_z") is not None and inp.get("chin_z") is not None:
        m = {"crown_z": inp["crown_z"], "chin_z": inp["chin_z"]}
    elif dry:
        m = {"crown_z": 0, "chin_z": 0}
    else:
        return False, "no measure.json and no input.crown_z / chin_z: run the measure stage first", None
    env = {"MHE_CROWN": str(m["crown_z"]), "MHE_CHIN": str(m["chin_z"])}
    rc, log = run_blender(cfg, P, "export", "mh_export.py", [P["mh"]], env, P["blend"], dry)
    need = [Path(P["mh"]) / f for f in ("portrait.png", "camera.json", "head_ue.txt")]
    good = dry or (rc == 0 and all(f.is_file() and f.stat().st_size > 0 for f in need))
    return good, f"exit {rc}", log


def run_ue_script(cfg, P, stem, resolved, dry, stage):
    """One headless editor session running scripts/ue/<stem>.py. Returns (ok, message, log path)."""
    pa = cfg["paths"]
    script = C.fwd(UE_SCRIPTS / f"{stem}.py")
    short = stem[3:]
    cmd = (f'"{pa["ue_editor"]}" "{pa["ue_project"]}" -ExecCmds="py {script}" '
           f'-unattended -nosplash -RenderOffscreen -nopause -log=mhp_{P["name"]}_{short}.log')
    env = dict(os.environ, MHP_CONFIG=resolved, MHP_SCRIPTS=C.fwd(UE_SCRIPTS))
    res_file = Path(f"{P['work']}/result_{short}.json")
    if res_file.exists() and not dry:
        res_file.unlink()
    os.makedirs(P["logs"], exist_ok=True)
    rc = run_proc(cmd, env, f"{P['logs']}/{short}.stdout.log", timeout_s(cfg, stage), dry)
    log = f"{P['logs']}/{short}.log"
    if dry:
        return True, "dry run", log
    if rc is None:
        return False, f"{stem}: timed out (UE killed)", log
    if not res_file.is_file():
        return False, f"{stem}: UE exit {rc} and no result file (crash, or the script never ran): see {P['logs']}/{short}.stdout.log", log
    res = json.loads(res_file.read_text(encoding="utf-8"))
    return bool(res.get("ok")), f"{short}: UE exit {rc}, info {res.get('info')}", log


def make_ue_stage(stage):
    def fn(cfg, P, resolved, dry):
        if stage == "hair" and not P["custom_hair"]:
            return True, "no hair.abc: the stock hair of the build stays", None
        if stage == "look" and not cfg.get("input", {}).get("portrait"):
            return True, "no input.portrait: eyes, skin, brows and hair color stay at the config / default values", None
        if stage == "headscale" and not P["abp_headscale"]:
            return True, "no play.head_scale_pct: head not scaled", None
        msgs = []
        bm = (cfg.get("conform") or {}).get("body_mesh")
        if stage == "conform" and (cfg.get("conform") or {}).get("from_character"):
            # start from a character edited in MetaHuman Creator: export its head + portrait (UE), keep the skin (Blender)
            good, msg, log = run_ue_script(cfg, P, "ue_char_head", resolved, dry, stage)
            msgs.append(msg)
            if not good:
                return False, msg, log
            rc, log = run_blender(cfg, P, "char_head", "bl_char_head.py", [P["mh"]], {}, None, dry)
            hf = Path(P["mh"]) / "char_head.json"
            if not dry:
                h = json.loads(hf.read_text(encoding="utf-8")) if hf.is_file() else {}
                if rc != 0 or not h.get("ok"):
                    return False, f"char_head: Blender exit {rc}, {h.get('error') or 'no char_head.json'}", log
                msgs.append(f"char_head: skin {h['verts']} verts, z {h['z_ue']}")
        if stage == "conform" and bm:
            # body from a mesh: export it, place the head on its neck (Blender), then one Head And Body conform
            good, msg, log = run_ue_script(cfg, P, "ue_body_target", resolved, dry, stage)
            msgs.append(msg)
            if not good:
                return False, msg, log
            hs = (cfg.get("conform") or {}).get("body_head_scale")
            # default 1.0 = the head keeps its size; "fit" = it takes the body mesh's head size (looked too small on a stylized body, 2026-12-13)
            rc, log = run_blender(cfg, P, "body_fit", "bl_body_fit.py", [P["mh"], "" if hs == "fit" else str(1.0 if hs is None else hs)], {}, None, dry)
            fit_file = Path(P["mh"]) / "body_fit.json"
            if not dry:
                fit = json.loads(fit_file.read_text(encoding="utf-8")) if fit_file.is_file() else {}
                if rc != 0 or not fit.get("ok"):
                    return False, f"body_fit: Blender exit {rc}, {fit.get('error') or 'no body_fit.json'}", log
                msgs.append(f"body_fit: scale {fit['scale']}, closest {fit['closest_mm_median']} mm, cut at z {fit['cut_z_ue']}")
        for stem in ue_scripts(stage, P):
            good, msg, log = run_ue_script(cfg, P, stem, resolved, dry, stage)
            msgs.append(msg)
            if not good:
                return False, msg, log
        if stage == "conform" and bm and (cfg.get("conform") or {}).get("body_detail"):
            # bring the body mesh's muscle detail onto the conformed body (Blender), then set it on the character before rigging (UE)
            rc, log = run_blender(cfg, P, "body_detail", "bl_body_detail.py", [P["mh"]], {}, None, dry)
            df = Path(P["mh"]) / "body_detail.json"
            if not dry:
                det = json.loads(df.read_text(encoding="utf-8")) if df.is_file() else {}
                if rc != 0 or not det.get("ok"):
                    return False, f"body_detail: Blender exit {rc}, {det.get('error') or 'no body_detail.json'}", log
                msgs.append(f"body_detail: hits {det['hit_fraction']}, offset p90 {det['offset_mm']['p90']} mm, "
                            f"to source {det['to_source_median_mm']['before']} -> {det['to_source_median_mm']['after']} mm")
            good, msg, log = run_ue_script(cfg, P, "ue_body_detail", resolved, dry, stage)
            msgs.append(msg)
            if not good:
                return False, msg, log
        return True, "; ".join(msgs), log
    return fn


RUNNERS = {"prep": stage_prep, "measure": stage_measure, "export": stage_export}
for _s in STAGES[3:]:
    RUNNERS[_s] = make_ue_stage(_s)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("config")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--resume", action="store_true", help="skip stages that already finished ok")
    ap.add_argument("--from", dest="first", choices=STAGES)
    ap.add_argument("--to", dest="last", choices=STAGES)
    ap.add_argument("--only", choices=STAGES)
    ap.add_argument("--groom-thumbs", action="store_true", help="export Epic's beard / mustache thumbnails to <work>/groom_thumbs/ and stop")
    ap.add_argument("--motion-shots", action="store_true", help="after the playable stage: pictures in fixed animation frames to <work>/shots_motion/ and stop")
    a = ap.parse_args()

    cfg, P, resolved = resolve_config(a.config)
    for flag, stem, stage in ((a.groom_thumbs, "ue_groom_thumbs", "snapshot"), (a.motion_shots, "ue_motion_shots", "motion_shots")):
        if flag:
            good, msg, _ = run_ue_script(cfg, P, stem, resolved, a.dry_run, stage)
            print(("ok: " if good else "FAILED: ") + msg)
            sys.exit(0 if good else 1)
    first, last = (a.only, a.only) if a.only else (a.first or STAGES[0], a.last or STAGES[-1])
    todo = STAGES[STAGES.index(first):STAGES.index(last) + 1]
    print(f"character {P['name']}  ->  {P['char_path']}  (work: {P['work']})")
    if a.check:
        sys.exit(0 if check(cfg, P, todo) else 1)
    if not a.dry_run and not check(cfg, P, todo):
        fail("fix the FAIL lines above (python run.py CONFIG --check shows them again)")
    state_path = Path(P["work"]) / "state.json"
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.is_file() else {}
    t_all = time.time()
    for st in todo:
        if a.resume and state.get(st, {}).get("ok"):
            print(f"[{st}] already ok, skipped")
            continue
        print(f"[{st}] start")
        t0 = time.time()
        if st == "playable" and not a.dry_run:
            drop_stale_playable(cfg, P)
        good, msg, log = RUNNERS[st](cfg, P, resolved, a.dry_run)
        secs = round(time.time() - t0, 1)
        print(f"[{st}] {'ok' if good else 'FAILED'} in {secs}s: {msg}")
        if not a.dry_run:
            state[st] = {"ok": bool(good), "seconds": secs, "time": time.strftime("%Y-%m-%d %H:%M:%S"), "message": msg}
            state_path.write_text(json.dumps(state, indent=1), encoding="utf-8")
        if not good:
            if log:
                print(f"--- last lines of {log}\n{tail(log)}\n---")
            sys.exit(1)
    print(f"done in {round(time.time() - t_all, 1)}s" + (f"; playable Blueprint: {P['playable_bp']}, level: {P['level']}" if "playable" in todo else ""))
    print(f"tip: the result can still be edited. Open the project in Unreal and double-click {P['char_path']} to open MetaHuman Creator:"
          " lighting preview, stock hair, eyebrows and eyelashes, skin tone and makeup (reshaping face or body needs Remove Rig first).")


if __name__ == "__main__":
    main()
