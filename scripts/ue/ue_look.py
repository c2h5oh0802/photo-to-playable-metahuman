"""UE 5.8: read the look from the source photo, so the user does not have to set it by hand.
Finds the face with Epic's face tracker (the same one the conform stage uses), then measures from the pixels:
  iris color (-> the iris color picker texture's u/v), skin tone (-> the skin tone picker's u/v), eyebrow color and thickness, hair color (-> melanin / redness / white).
Writes <work>/look.json; the build stage uses it for every look value the config does not set itself.
Photos: cfg['input']['portrait'] (the photo, hair allowed; hair color comes from here), cfg['input']['portrait_bald'] (optional: a clean bald version, used for eyes and skin if given).
PNG or JPG only (WebP is not readable here: convert it first). Run through run.py (env MHP_CONFIG, MHP_SCRIPTS)."""
import unreal, os, sys, json, math, traceback
sys.path.insert(0, os.environ["MHP_SCRIPTS"])
import mhp_common as C

cfg = C.load(); P = C.derive(cfg)
S = C.Stage("look", P, unreal.log_warning)
L = S.L
inp = cfg.get("input", {})
WORK = P["work"]


class Img:
    def __init__(self, path):
        size, pixels = unreal.PromotedFrameUtils.get_promoted_frame_as_pixel_array_from_disk(path)
        self.w, self.h, self.pixels = size.x, size.y, pixels
        p = pixels[0]
        self.scale = 255.0 if max(p.r, p.g, p.b) <= 1.0 and isinstance(p.r, float) else 1.0  # float colors -> 0..255
        L(f"image {path}: {self.w}x{self.h}, first pixel {p}")

    def at(self, x, y):
        x = min(self.w - 1, max(0, int(x))); y = min(self.h - 1, max(0, int(y)))
        p = self.pixels[y * self.w + x]
        return (p.r * self.scale, p.g * self.scale, p.b * self.scale)


def luma(c): return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
def chroma(c): return max(c) - min(c)
def median(vals):
    v = sorted(vals); return v[len(v) // 2]
def med_rgb(cols): return tuple(median([c[i] for c in cols]) for i in range(3))


def lab(c):
    def f(t):
        t = t / 255.0; t = ((t + 0.055) / 1.055) ** 2.4 if t > 0.04045 else t / 12.92; return t
    r, g, b = f(c[0]), f(c[1]), f(c[2])
    x = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047; y = 0.2126 * r + 0.7152 * g + 0.0722 * b; z = (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883
    g_ = lambda t: t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116
    return (116 * g_(y) - 16, 500 * (g_(x) - g_(y)), 200 * (g_(y) - g_(z)))


def de(a, b):
    la, lb = lab(a), lab(b); return math.sqrt(sum((la[i] - lb[i]) ** 2 for i in range(3)))


def inside(poly, x, y):
    n, c, j = len(poly), False, len(poly) - 1
    for i in range(n):
        xi, yi = poly[i]; xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi + 1e-9) + xi: c = not c
        j = i
    return c


def track(sub, img):
    res = sub.track_face_landmarks_from_image(img.pixels, img.w, img.h)
    if isinstance(res, tuple) and len(res) == 1: res = res[0]
    if not res or not hasattr(res, "items"): raise RuntimeError("the face tracker found no face in the photo")
    return {k: [(p.x, p.y) for p in v.tracking_points] for k, v in res.items()}


def eyes(cv):
    out = {}
    for s in ("l", "r"):
        up, lo = cv[f"crv_eyelid_upper_{s}"], cv[f"crv_eyelid_lower_{s}"]
        poly = up + list(reversed(lo))
        xs = [p[0] for p in poly]; ys = [p[1] for p in poly]
        out[s] = {"poly": poly, "cx": sum(xs) / len(xs), "cy": sum(ys) / len(ys), "w": max(xs) - min(xs), "x0": min(xs), "x1": max(xs),
                  "top": min(p[1] for p in up), "bot": max(p[1] for p in lo)}
    return out


def palette(path_asset, name):
    """Export an engine color picker texture to <work>/palette_<name>.png and read it back (nothing of Epic's is shipped)."""
    t = unreal.load_asset(path_asset)
    if t is None: raise RuntimeError("palette texture not found: " + path_asset)
    png = f"{WORK}/palette_{name}.png"
    task = unreal.AssetExportTask(); task.object = t; task.filename = png; task.automated = True; task.prompt = False; task.replace_identical = True
    if not unreal.Exporter.run_asset_export_task(task): raise RuntimeError("cannot export " + path_asset)
    return Img(png)


def nearest_uv(pal, rgb):
    """u, v (0..1) of the picker pixel closest to rgb (Lab distance), checked on a 4 px grid then refined."""
    best, bu, bv = 1e9, 0.5, 0.5
    for y in range(0, pal.h, 4):
        for x in range(0, pal.w, 4):
            d = de(pal.at(x, y), rgb)
            if d < best: best, bu, bv = d, x, y
    for y in range(max(0, bv - 4), min(pal.h, bv + 5)):
        for x in range(max(0, bu - 4), min(pal.w, bu + 5)):
            d = de(pal.at(x, y), rgb)
            if d < best: best, bu, bv = d, x, y
    return round((bu + 0.5) / pal.w, 3), round((bv + 0.5) / pal.h, 3), round(best, 1), pal.at(bu, bv)


def hair_params(rgb):
    """Epic hair shader: hairMelanin (1 = black), hairRedness, WhiteAmount (gray/white). Anchored on the stock default (0.8 / 0.25 renders dark brown, luma about 50); black photos (luma under 40) go to 0.95 and up."""
    L_ = luma(rgb)
    pts = [(15, 1.0), (35, 0.96), (55, 0.8), (90, 0.55), (130, 0.35), (175, 0.15), (215, 0.03)]
    mel = pts[-1][1]
    if L_ <= pts[0][0]: mel = pts[0][1]
    else:
        for (a, ma), (b, mb) in zip(pts, pts[1:]):
            if a <= L_ <= b: mel = ma + (mb - ma) * (L_ - a) / (b - a); break
    red = max(0.0, min(1.0, (rgb[0] - rgb[1]) / (sum(rgb) + 1e-6) * 1.7))
    white = 0.0
    if L_ > 100 and chroma(rgb) / (max(rgb) + 1e-6) < 0.12: white = max(0.0, min(1.0, (L_ - 100) / 120.0)); mel = 0.1
    return {"hairMelanin": round(mel, 3), "hairRedness": round(red, 3), "WhiteAmount": round(white, 3)}


try:
    photo = inp.get("portrait"); bald = inp.get("portrait_bald") or photo
    if not photo or not os.path.isfile(photo): raise RuntimeError(f"input.portrait is missing or not a file: {photo}")
    sub = unreal.get_editor_subsystem(unreal.MetaHumanCharacterEditorSubsystem)
    out = {"source_photo": photo, "source_for_eyes_skin": bald}
    # ---------- eyes + skin from the clean image
    im = Img(bald); cv = track(sub, im); E = eyes(cv)
    ew = (E["l"]["w"] + E["r"]["w"]) / 2
    iris_px = []
    for s, e in E.items():
        r = 0.27 * e["w"]
        for y in range(int(e["cy"] - r), int(e["cy"] + r) + 1):
            for x in range(int(e["cx"] - r), int(e["cx"] + r) + 1):
                if (x - e["cx"]) ** 2 + (y - e["cy"]) ** 2 > r * r or not inside(e["poly"], x, y): continue
                c = im.at(x, y); y_ = luma(c)
                if y_ < 45 or (y_ > 190 and chroma(c) < 45): continue  # pupil / lashes, sclera / catchlight
                iris_px.append(c)
    L(f"iris pixels kept: {len(iris_px)}, eye width {ew:.1f}px")
    if len(iris_px) < 30: raise RuntimeError("too few iris pixels (eyes closed, or the photo is too small): the eyes stay at their defaults")
    iris1 = med_rgb(iris_px)
    iris2 = med_rgb(sorted(iris_px, key=chroma)[int(len(iris_px) * 0.7):])
    pal_i = palette("/MetaHumanCharacter/Lookdev_UHM/Eye/Textures/T_iris_color_picker", "iris")
    u1, v1, d1, c1 = nearest_uv(pal_i, iris1); u2, v2, d2, c2 = nearest_uv(pal_i, iris2)
    out["iris"] = {"iris_u": u1, "iris_v": v1, "iris2_u": u2, "iris2_v": v2, "photo_rgb": [round(x) for x in iris1], "photo_rgb2": [round(x) for x in iris2],
                   "picker_rgb": list(c1), "picker_rgb2": list(c2), "de": d1}
    # skin: patches under both eyes. Prefer the Tripo head's delit texture render (<work>/mh/portrait.png, made by the export stage): it is albedo.
    # A studio photo is lit (measured on the male test head: cheek (230,176,152) in the photo against (208,139,110) in the delit texture), and matching a lit color
    # to the albedo picker makes the skin come out far too pale.
    sk_png, sk_lm = f"{WORK}/mh/portrait.png", f"{WORK}/mh/landmarks.json"
    if os.path.isfile(sk_png) and os.path.isfile(sk_lm):
        ims = Img(sk_png); Es = eyes({k: [tuple(p) for p in v] for k, v in json.load(open(sk_lm)).items()}); skin_from = "Tripo delit texture"
    else:
        ims, Es, skin_from = im, E, "photo (lit: expect skin that is too pale)"
    ews = (Es["l"]["w"] + Es["r"]["w"]) / 2
    skin_px = []
    for s, e in Es.items():
        cx, cy, hw = e["cx"], e["bot"] + 1.0 * ews, 0.22 * ews
        for y in range(int(cy - hw), int(cy + hw) + 1):
            for x in range(int(cx - hw), int(cx + hw) + 1): skin_px.append(ims.at(x, y))
    skin = med_rgb(skin_px)
    scale = (cfg.get("look") or {}).get("skin_scale")    # [r, g, b]: for a head texture that still carries the photo's lighting (not delit)
    lit = skin
    if scale: skin = tuple(min(255.0, c * k) for c, k in zip(skin, scale))
    pal_s = palette("/MetaHumanCharacter/Textures/T_Skin_Bar_Color_Picker", "skin")
    su, sv, sd, sc = nearest_uv(pal_s, skin)
    out["skin"] = {"skin_u": su, "skin_v": sv, "source": skin_from, "sampled_rgb": [round(x) for x in skin], "picker_rgb": list(sc), "de": sd}
    if scale: out["skin"]["rgb_before_skin_scale"] = [round(x) for x in lit]
    L(f"iris {[round(x) for x in iris1]} -> u,v {u1},{v1} (picker {c1}, dE {d1}); skin from {skin_from} {[round(x) for x in skin]} -> u,v {su},{sv} (picker {sc}, dE {sd})")
    # ---------- eyebrows from the clean image
    sk_l = luma(med_rgb([im.at(E['l']['cx'], E['l']['bot'] + 1.0 * ew), im.at(E['r']['cx'], E['r']['bot'] + 1.0 * ew)])); dark = []; cols = {}
    for s, e in E.items():
        for y in range(int(e["top"] - 1.15 * ew), int(e["top"] - 0.1 * ew)):
            for x in range(int(e["x0"] - 0.1 * ew), int(e["x1"] + 0.1 * ew)):
                c = im.at(x, y)
                if luma(c) < sk_l * 0.6: dark.append(c); cols.setdefault(x, []).append(y)
    if len(dark) > 40:
        brow = med_rgb(sorted(dark, key=luma)[: max(20, int(len(dark) * 0.5))])
        ext = [max(v) - min(v) + 1 for v in cols.values()]
        out["brow"] = {"photo_rgb": [round(x) for x in brow], "thickness_rel": round(median(ext) / ew, 2), "params": hair_params(brow)}
        L(f"brow {[round(x) for x in brow]} thickness {out['brow']['thickness_rel']} x eye width -> {out['brow']['params']}")
    else:
        L("no dark eyebrow pixels found: eyebrows stay at their defaults")
    # ---------- hair from the photo (may be the same image)
    imh = im if photo == bald else Img(photo); cvh = cv if photo == bald else track(sub, imh); Eh = E if photo == bald else eyes(cvh)
    ewh = (Eh["l"]["w"] + Eh["r"]["w"]) / 2
    top = min(Eh["l"]["top"], Eh["r"]["top"]) - 1.3 * ewh   # above the brows
    bg = med_rgb([imh.at(x, y) for x in (3, 8, imh.w - 4, imh.w - 9) for y in (3, 8, 14)])
    skin_photo = med_rgb([imh.at(Eh[k]["cx"] + dx, Eh[k]["bot"] + 1.0 * ewh + dy) for k in ("l", "r") for dx in (-6, 0, 6) for dy in (-6, 0, 6)])  # lit skin color of the photo, to tell skin from hair
    x0, x1 = Eh["r"]["x0"] - 0.6 * ewh, Eh["l"]["x1"] + 0.6 * ewh
    hair = []
    for y in range(0, int(top), 2):
        for x in range(int(min(x0, x1)), int(max(x0, x1)), 2):
            c = imh.at(x, y)
            if de(c, bg) > 14 and de(c, skin_photo) > 22: hair.append(c)
    L(f"hair candidate pixels: {len(hair)} (background {[round(v) for v in bg]})")
    if len(hair) > 150:
        hc = med_rgb(hair); out["hair"] = {"photo_rgb": [round(v) for v in hc], "params": hair_params(hc)}
        L(f"hair {[round(v) for v in hc]} -> {out['hair']['params']}")
    else:
        L("no hair found above the forehead: hair color stays at its default")
    json.dump(out, open(f"{WORK}/look.json", "w", encoding="utf-8"), indent=1)
    S.info.update({k: out[k] for k in ("iris", "skin", "brow", "hair") if k in out})
    S.ok = True
except Exception:
    S.ok = False
    L("EXC " + traceback.format_exc())
L("END")
S.finish()
unreal.SystemLibrary.quit_editor()
