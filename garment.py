#!/usr/bin/env python3
"""Driver: a generated garment model (GLB, e.g. from Tripo) -> MetaHuman parametric outfit (Wardrobe Item) in an Unreal Engine 5.8 project.

  python garment.py garment.json --to views    first, before the garment exists: body picture to draw the garment on
  python garment.py garment.json --check       check paths, plugins, input; run nothing
  python garment.py garment.json               run every stage in order, stop at the first failure
  python garment.py garment.json --from refine start at a stage (--to / --only work too)
  python garment.py garment.json --dry-run     print the commands only

The garment is fitted once, on Epic's bodyShapeB source body; MetaHuman Creator then resizes it to each character's body.
Stages (Blender = bpy script, UE = headless editor python):
  body    UE       export bodyShapeB to <work_dir>/garments/_body/ (once; kept for later garments)
  views   Blender  front / side / back picture of bodyShapeB -> _body/bodyShapeB_3view.png: have the image generator
                   draw the garment ON this body, so it comes out in the pose and size it is fitted to
  place   Blender  rotate / scale / move the garment onto the body (place.*), measure coverage    -> place/fit_*.png, pen_*.png
  refine  Blender  sleeves follow the arms, inner wall removed, push out of the skin (refine.*)  -> refine/fit_*.png, pen_*.png
  export  Blender  faces turned outward, GLB for UE
  outfit  UE       static mesh (two-sided materials) -> cloth asset (skin weights from bodyShapeB) -> outfit asset -> wardrobe item
LOOK AT place/fit_front.png and refine/fit_*.png before the UE stages: no number tells you the garment sits right.
Then put the printed wardrobe item path in a character config's "outfits" and run run.py from the build stage.
Everything it writes goes to <paths.work_dir>/garments/<name>/ and <asset_root>/<name>/ in the UE project (that folder is replaced on every outfit run).
Windows only. Python 3.8+, standard library only."""
import argparse, json, os, shutil, sys, time
from pathlib import Path

import run as R  # run_proc, tail, fail
C = R.C

HERE = Path(__file__).resolve().parent
GARM_BL = HERE / "scripts" / "blender"
GARM_UE = HERE / "scripts" / "ue"
STAGES = ["body", "views", "place", "refine", "export", "outfit"]
GARMENT_STAGES = {"place", "refine", "export", "outfit"}  # need input.glb and place.*
TIMEOUT_MIN = {"body": 10, "views": 5, "place": 15, "refine": 20, "export": 10, "outfit": 20}
BODY_GLB = "bodyShapeB_CombinedSkelMesh.glb"


def resolve(cfg_path):
    cfg_path = Path(os.path.abspath(cfg_path))
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    base = cfg_path.parent

    def absp(v):
        return C.fwd(os.path.abspath(os.path.join(base, v))) if v else v

    name = cfg.get("name", "")
    if not name or not name.replace("_", "").isalnum():
        R.fail("config: name must be letters, digits and _ only (it becomes UE asset names)")
    for k in ("ue_editor", "ue_project", "blender", "work_dir"):
        if not cfg.get("paths", {}).get(k):
            R.fail(f"config: paths.{k} is missing")
        cfg["paths"][k] = absp(cfg["paths"][k])
    cfg.setdefault("input", {})
    cfg["input"]["glb"] = absp(cfg["input"].get("glb", ""))  # may be empty while only body / views run
    root = cfg.get("asset_root", "/Game/Garments").rstrip("/")
    if not root.startswith("/Game/"):
        R.fail("config: asset_root must start with /Game/")
    gw = C.fwd(Path(cfg["paths"]["work_dir"]) / "garments")
    w = f"{gw}/{name}"
    P = {"name": name, "root": root, "work": w, "logs": f"{w}/logs", "body_glb": f"{gw}/_body/{BODY_GLB}",
         "views": f"{gw}/_body/bodyShapeB_3view.png",
         "place": f"{w}/place", "refine": f"{w}/refine", "glb": f"{w}/{name}.glb", "wi": f"{root}/{name}/WI_{name}.WI_{name}"}
    os.makedirs(P["logs"], exist_ok=True)
    return cfg, P


def check(cfg, P, todo):
    ok = True

    def item(good, text):
        nonlocal ok
        print(("  ok   " if good else "  FAIL ") + text)
        ok = ok and good

    pa = cfg["paths"]
    item(Path(pa["ue_editor"]).is_file(), f"UnrealEditor.exe: {pa['ue_editor']}")
    item(Path(pa["ue_project"]).is_file(), f"UE project: {pa['ue_project']}")
    item(Path(pa["blender"]).is_file(), f"Blender: {pa['blender']}")
    if GARMENT_STAGES & set(todo):
        g = cfg["input"]["glb"]
        item(bool(g) and Path(g).is_file() and g.lower().endswith(".glb"), f"input.glb: {g or '(missing)'}")
        pl = cfg.get("place", {})
        item(all(isinstance(pl.get(k), (int, float)) for k in ("width_m", "top_z")), "place.width_m and place.top_z are numbers")
    try:
        plugins = {p["Name"]: p.get("Enabled", False) for p in json.loads(Path(pa["ue_project"]).read_text(encoding="utf-8")).get("Plugins", [])}
    except Exception as e:
        plugins = {}
        item(False, f"cannot read the .uproject: {e}")
    for p in ("PythonScriptPlugin", "EditorScriptingUtilities", "MetaHumanCharacter"):
        item(bool(plugins.get(p)), f"plugin {p} enabled in the .uproject")
    d = Path(P["work"])
    free = shutil.disk_usage(d).free / 1024 ** 3
    item(free >= 5, f"free space for the work folder: {free:.0f} GB (need 5+)")
    return ok


def blender(cfg, P, stage, script, args, env_extra, dry):
    cmd = [cfg["paths"]["blender"], "-b", "--factory-startup", "-P", C.fwd(GARM_BL / script), "--"] + args
    log = f"{P['logs']}/{stage}.log"
    return R.run_proc(cmd, dict(os.environ, **env_extra), log, TIMEOUT_MIN[stage] * 60, dry), log


def ue(cfg, P, stage, script, env_extra, dry):
    pa = cfg["paths"]
    cmd = (f'"{pa["ue_editor"]}" "{pa["ue_project"]}" -ExecCmds="py {C.fwd(GARM_UE / script)}" '
           f'-unattended -nosplash -RenderOffscreen -nopause -log=garm_{P["name"]}_{stage}.log')
    log = f"{P['logs']}/{stage}.stdout.log"
    return R.run_proc(cmd, dict(os.environ, **env_extra), log, TIMEOUT_MIN[stage] * 60, dry), log


def result(path, need=()):
    """(ok, info) from a stage's result json; ok also needs every file in need to exist."""
    if not Path(path).is_file():
        return False, f"no result file {path}"
    res = json.loads(Path(path).read_text(encoding="utf-8"))
    missing = [f for f in need if not Path(f).is_file()]
    if missing:
        return False, f"missing {missing}"
    return res.get("ok", True) and not res.get("error"), res


def st_body(cfg, P, dry, forced):
    if Path(P["body_glb"]).is_file() and not forced:
        return True, f"kept {P['body_glb']} (--only body exports it again)", None
    out = f"{P['logs']}/result_body.json"
    rc, log = ue(cfg, P, "body", "ue_garment_body.py", {"GARM_BODY_GLB": P["body_glb"], "GARM_OUT": out}, dry)
    if dry:
        return True, "dry run", log
    ok, info = result(out, [P["body_glb"]])
    return ok, f"UE exit {rc}: {info if not ok else P['body_glb']}", log


def st_views(cfg, P, dry, forced):
    if Path(P["views"]).is_file() and not forced:
        return True, f"kept {P['views']} (--only views renders it again)", None
    out = f"{P['logs']}/result_views.json"
    rc, log = blender(cfg, P, "views", "garment_body_views.py", [P["body_glb"], P["views"], out], {}, dry)
    if dry:
        return True, "dry run", log
    ok, info = result(out, [P["views"]])
    return ok, (f"{P['views']}: draw the garment on this body (docs/garments.md, step 1)" if ok else f"Blender exit {rc}: {info}"), log


def st_place(cfg, P, dry, forced):
    os.makedirs(P["place"], exist_ok=True)
    par = f"{P['place']}/params.json"
    Path(par).write_text(json.dumps(cfg["place"], indent=1), encoding="utf-8")
    rc, log = blender(cfg, P, "place", "garment_place.py", [P["body_glb"], cfg["input"]["glb"], P["place"], par], {}, dry)
    if dry:
        return True, "dry run", log
    ok, info = result(f"{P['place']}/fit_result.json", [f"{P['place']}/fit.blend"])
    if not ok:
        return False, f"Blender exit {rc}: {info}", log
    msg = (f"scale {info['scale']:.3f}, front/back offset {info['dy']:.3f} m, body vertices crossing the garment {info['penetrating_body_verts']} "
           f"of {info['covered_body_verts']} covered; look at {P['place']}/fit_front.png")
    return True, msg + (f"; WARNING {info['warning']}" if info.get("warning") else ""), log


def st_refine(cfg, P, dry, forced):
    rf = cfg.get("refine", {})
    env = {"CUFF_PAST_WRIST": str(rf.get("cuff_past_wrist_m", 0.015)), "STRIP_INNER": "1" if rf.get("strip_inner", True) else "0"}
    args = [f"{P['place']}/fit.blend", P["refine"], str(rf.get("clear_m", 0.004)), str(rf.get("radius_m", 0.04))]
    rc, log = blender(cfg, P, "refine", "garment_refine.py", args, env, dry)
    if dry:
        return True, "dry run", log
    ok, info = result(f"{P['refine']}/refine_result.json", [f"{P['refine']}/refined.blend"])
    if not ok:
        return False, f"Blender exit {rc}: {info}", log
    bad = info.get("garment_verts_inside_skin", 0)
    msg = (f"{info.get('faces_before', '?')} -> {info.get('faces_after', '?')} faces, garment vertices inside the skin {bad}, "
           f"gap to the skin (median) {info['gap_m']['0.5'] if info.get('gap_m') else '?'} m; look at {P['refine']}/fit_*.png")
    return bad == 0, msg, log


def st_export(cfg, P, dry, forced):
    out = f"{P['logs']}/result_export.json"
    rc, log = blender(cfg, P, "export", "garment_export.py", [f"{P['refine']}/refined.blend", P["glb"], out], {}, dry)
    if dry:
        return True, "dry run", log
    ok, info = result(out, [P["glb"]])
    return ok, (f"{P['glb']}: {info['verts']} vertices, {info['faces']} faces, {info['flipped_faces']} turned outward" if ok else f"Blender exit {rc}: {info}"), log


def st_outfit(cfg, P, dry, forced):
    out = f"{P['logs']}/result_outfit.json"
    if Path(out).exists() and not dry:
        Path(out).unlink()
    rc, log = ue(cfg, P, "outfit", "ue_garment_outfit.py", {"GARM_GLB": P["glb"], "GARM_NAME": P["name"], "GARM_ROOT": P["root"], "GARM_OUT": out}, dry)
    if dry:
        return True, "dry run", log
    ok, info = result(out)
    return ok, (f"wardrobe item {info.get('wardrobe_item')}" if ok else f"UE exit {rc}: {info}"), log


RUNNERS = {"body": st_body, "views": st_views, "place": st_place, "refine": st_refine, "export": st_export, "outfit": st_outfit}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("config")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--from", dest="first", choices=STAGES)
    ap.add_argument("--to", dest="last", choices=STAGES)
    ap.add_argument("--only", choices=STAGES)
    a = ap.parse_args()
    cfg, P = resolve(a.config)
    first, last = (a.only, a.only) if a.only else (a.first or STAGES[0], a.last or STAGES[-1])
    todo = STAGES[STAGES.index(first):STAGES.index(last) + 1]
    print(f"garment {P['name']}  ->  {P['wi']}  (work: {P['work']})")
    if a.check:
        sys.exit(0 if check(cfg, P, todo) else 1)
    if not a.dry_run and not check(cfg, P, todo):
        R.fail("fix the FAIL lines above")
    state_path = Path(P["work"]) / "state.json"
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.is_file() else {}
    t_all = time.time()
    for st in todo:
        print(f"[{st}] start")
        t0 = time.time()
        good, msg, log = RUNNERS[st](cfg, P, a.dry_run, a.only == st)
        secs = round(time.time() - t0, 1)
        print(f"[{st}] {'ok' if good else 'FAILED'} in {secs}s: {msg}")
        if not a.dry_run:
            state[st] = {"ok": bool(good), "seconds": secs, "time": time.strftime("%Y-%m-%d %H:%M:%S"), "message": msg}
            state_path.write_text(json.dumps(state, indent=1), encoding="utf-8")
        if not good:
            if log:
                print(f"--- last lines of {log}\n{R.tail(log)}\n---")
            sys.exit(1)
    print(f"done in {round(time.time() - t_all, 1)}s" + (f'; add "{P["wi"]}" to a character config\'s "outfits", then run.py CONFIG --from build' if "outfit" in todo else ""))


if __name__ == "__main__":
    main()
