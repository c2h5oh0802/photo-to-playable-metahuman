"""Shared by run.py and the UE scripts: reads the config, derives names and paths, writes stage logs and results.
No `unreal` import at module level, so run.py can import it too."""
import json, os, re, time

NAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,31}$")


def fwd(p):
    return str(p).replace("\\", "/")


def load(path=None):
    path = path or os.environ["MHP_CONFIG"]
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def derive(cfg):
    """All names and folders for one character, from cfg['name'] and cfg['asset_root']."""
    name = cfg["name"]
    if not NAME_RE.match(name):
        raise ValueError("name must match " + NAME_RE.pattern)
    root = cfg.get("asset_root", "/Game/MHPipe").rstrip("/")
    if not root.startswith("/Game/"):
        raise ValueError("asset_root must start with /Game/")
    work = fwd(os.path.join(cfg["paths"]["work_dir"], name))
    char = "MHC_" + name
    d = dict(name=name, work=work, mh=work + "/mh", rig_out=work + "/rig", logs=work + "/logs",
             char_name=char, char_pkg=f"{root}/{name}/Char", rig_pkg=f"{root}/{name}/Rig",
             build_root=f"{root}/{name}/Build")
    d["char_path"] = f"{d['char_pkg']}/{char}"
    d["bp_path"] = f"{d['build_root']}/{char}/BP_{char}"
    d["blend"] = fwd(cfg.get("input", {}).get("prep_blend") or work + "/head_prep.blend")
    # hair (optional: a groom exported by the user, e.g. from AnyHair)
    d["hair_pkg"] = f"{root}/{name}/Hair"
    d["groom_name"] = f"G_{name}"
    d["groom_path"] = f"{d['hair_pkg']}/G_{name}"
    d["groom_nosim_path"] = f"{d['hair_pkg']}/G_{name}_NoSim"
    d["hair_bp"] = f"{d['build_root']}/{char}/BP_{char}_Hair"
    d["custom_hair"] = bool(cfg.get("hair", {}).get("abc"))
    # third person: everything per character, so several characters can live in one project
    d["body_mesh"] = f"{d['build_root']}/{char}/Body/SKM_{char}_BodyMesh"
    d["retarget_pkg"] = f"{root}/{name}/Retarget"
    d["anim_pkg"] = f"{root}/{name}/Anim"
    d["play_pkg"] = f"{root}/{name}/Play"
    pct = cfg.get("play", {}).get("head_scale_pct")
    d["abp_retargeted"] = f"{d['anim_pkg']}/ABP_Unarmed_MH"          # name given by the batch retarget: <template name> + "_MH"
    d["abp_nocr"] = d["abp_retargeted"] + "_NoCR"
    d["abp_headscale"] = f"{d['abp_nocr']}_HS{int(pct)}" if pct else None
    d["abp_final"] = d["abp_headscale"] or d["abp_nocr"]
    d["playable_bp"] = f"{d['play_pkg']}/BP_{name}_Playable"
    d["gamemode_bp"] = f"{d['play_pkg']}/BP_{name}_GameMode"
    d["level"] = f"{d['play_pkg']}/L_{name}_Play"
    d["source_bp"] = d["hair_bp"] if d["custom_hair"] else d["bp_path"]  # the Blueprint the playable character is copied from
    return d


def resolve_makeup(cfg):
    """look.makeup: 'natural' | 'none' | 'auto' (default). 'auto' gives 'none' for a male body (conform.body_constraints sets Masculine/Feminine below 0), else 'natural'."""
    m = (cfg.get("look") or {}).get("makeup", "auto")
    if m != "auto":
        return m
    mf = ((cfg.get("conform") or {}).get("body_constraints") or {}).get("Masculine/Feminine")
    return "none" if mf is not None and float(mf) < 0 else "natural"


def outward_winding(verts, idx):
    """Triangle indices with MetaHuman's winding, and the signed volume (cm^3) they had. In UE the MetaHuman head, SK_Body and
    SK_Complete all have a negative signed volume (checked 2026-12-13). A mesh with the other winding (e.g. mirrored on export) has
    inward normals: the conform then reports success but the body comes out broken (arms apart from the torso, holes in clothes),
    so every triangle is reversed. verts: objects with .x .y .z; idx: flat list, 3 per triangle."""
    s = 0.0
    for j in range(0, len(idx) - 2, 3):
        a, b, c = verts[idx[j]], verts[idx[j + 1]], verts[idx[j + 2]]
        s += a.x * (b.y * c.z - b.z * c.y) - a.y * (b.x * c.z - b.z * c.x) + a.z * (b.x * c.y - b.y * c.x)
    s /= 6.0
    if s <= 0:
        return list(idx), s
    out = []
    for j in range(0, len(idx) - 2, 3):
        out += [idx[j], idx[j + 2], idx[j + 1]]
    return out, s


def class_path(asset_path):
    """'/Game/X/BP_A' -> '/Game/X/BP_A.BP_A_C' (what unreal.load_class wants)"""
    return f"{asset_path}.{asset_path.rsplit('/', 1)[1]}_C"


class Stage:
    """One stage's log (rewritten on every line, like the lab scripts) and its result_<stage>.json."""

    def __init__(self, stage, P, log_fn=None):
        self.stage, self.P, self.log_fn = stage, P, log_fn
        self.lines, self.info, self.ok = [], {}, False
        os.makedirs(P["logs"], exist_ok=True)
        self.log_path = f"{P['logs']}/{stage}.log"

    def L(self, msg):
        msg = str(msg)
        self.lines.append(msg)
        if self.log_fn:
            self.log_fn(f"[MHP:{self.stage}] {msg}")
        with open(self.log_path, "w", encoding="utf-8") as f:
            f.write("\n".join(self.lines))

    def finish(self):
        res = {"stage": self.stage, "ok": bool(self.ok), "info": self.info, "time": time.strftime("%Y-%m-%d %H:%M:%S")}
        with open(f"{self.P['work']}/result_{self.stage}.json", "w", encoding="utf-8") as f:
            json.dump(res, f, indent=1, default=str)
