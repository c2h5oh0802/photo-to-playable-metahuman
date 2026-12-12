---
name: photo-to-playable-metahuman
description: Turn one portrait into a playable Unreal Engine 5.8 MetaHuman character (Third Person template) with scripts. The user makes a bald head 3D model from the portrait by hand on the Tripo website; the driver run.py then fits a MetaHuman to it, auto-rigs it, builds it with stock hair, retargets the Third Person locomotion, verifies it by playing headless, and takes pictures to look at. Use when the user wants a character that looks like a given photo inside UE 5.8, wants to run or debug this pipeline, or asks what it can and cannot do. Windows only. Facial hair is matched to the photo only by picking the closest of Epic's stock beards; read "Known limitations" first.
---

# Photo -> playable MetaHuman (UE 5.8)

## Known limitations: read these before you promise anything

1. **Facial hair: you (the AI assistant) pick the closest stock beard; nothing is generated.** Three steps, see "Facial hair" below. Only Epic's 32 stock beards and mustaches are used: a style Epic does not have (braids, very long beards) cannot be matched, so say so instead of pretending it fits. A custom beard groom has no import path. Color comes from the photo's hair color (the `look` stage); gray or white beards are not handled.
   - What was tested (2026-12-12): one AI-generated full-beard portrait. The stage 0 prompt removed the beard cleanly in the image (a shaved shadow stays); no 3D head was made from that image, so whether a beard photo changes the head shape is **not tested**. The picked grooms and the widening (x1.5, tips 1.0) were checked on the sample male head (`samples/male1`, not made from that portrait): beard and mustache both on, no floating or sinking at cheeks, jaw line and mouth corners by eye, under the chin not visible.
2. **Stage 0 is manual.** Making the bald head model from the portrait happens on the Tripo Studio website with the user's own account and credits. (Another generator is possible, untested: check its head model against the README list before you start.) There is no API or MCP step. See `docs/stage0_tripo_images.md`.
3. **The head comes out about 12% narrower than the photo, and the loss is in stage 0, not in the fit.** On the male test head, with the source photo and the unlit render of the Tripo head aligned by pupils, face width at eye and cheek level and across the ears was 0.88 of the photo's, and crown height was 12% lower; eye, nose, mouth and chin positions matched within a few pixels. The MetaHuman fit then reproduces the Tripo head: width of the fitted face mesh against the Tripo mesh, same coordinates, was 1.00 to 1.07 at most heights (0.89 at two heights, probably ear edges). The photo comparison is 2D and its pupil points are hand-picked (about 3 px); a different camera distance would explain a few percent at most. Why Tripo makes the head narrower is not known.
4. **Look: colors are read from the photo, shapes are chosen by you.** The `look` stage (needs `input.portrait`, a PNG or JPG; optional `input.portrait_bald` for a clean bald version) measures iris color, skin tone, eyebrow color and hair color and writes `look.json`; `build` uses it. It cannot pick a hairstyle or eyebrow shape: look at the photo and set `grooms.hair` and `grooms.eyebrows` from Epic's stock list (hair: `WI_Hair_S_*`, `M_*`, `L_*`; eyebrows: `WI_Eyebrows_*`; `look.json` gives the measured brow thickness). Config values in `look` override what was read. Tested on one male portrait only (black hair, hazel eyes, dark brows came out right by eye); how well the skin and iris pickers work on other skin tones, light hair or gray hair is not known. Skin is read from the Tripo head's unlit texture, not from the photo: a lit photo mapped onto the albedo picker made the skin far too pale (cheek (230,176,152) in the photo against (208,139,110) in the texture).
5. **Body.** Parametric MetaHuman body only. The fixed body types (including male presets) cannot be used: the head fit re-estimates the body and overwrites them, and Python cannot set a fixed body type. For a male body set `conform.body_constraints` (for example `{"Masculine/Feminine": -1.5, "Height": 178}`); it is applied after the head fit. Makeup: `look.makeup` is `"auto"` by default: no makeup when `conform.body_constraints` sets `Masculine/Feminine` below 0 (a male body), otherwise `"natural"` (foundation, thin liner, blush, soft pink lips, taken from the female test head). Set `"natural"` or `"none"` to override. On the male test head `"none"` took away the pink cheeks and red lips but also left the eye sockets and the skin darker, and the author chose it for male characters; `blush`, `lip_opacity`, `eye_makeup` (`NONE` is valid) and `eye_opacity` in `look` give partial makeup. This reads as male in the pictures but keeps rounded chest muscle.
6. **Scope.** Windows only, UE 5.8 only. Stock MetaHuman hair works; your own groom (`hair.abc`, for example from AnyHair) is an option of the `hair` stage (see `docs/optional_custom_hair.md`; placement numbers are tuned by eye); it was run end to end once from a clean clone, on one female head with one groom. No skin or makeup repaint with an image generator (`docs/skin_repaint_notes.md` is a field report from the author's attempt; it contains no code). Tested end to end on two heads (one female, one male).

## What you need

- Windows, Python 3.8+ (standard library only), Blender 4.3, Unreal Engine 5.8 with the MetaHuman Character plugin and its optional "Core Data" content (stock grooms), and the Third Person template content in the project (Manny, `BP_ThirdPersonCharacter`).
- The auto-rig and the skin textures run on Epic's MetaHuman cloud services, so the editor needs to be signed in to an Epic account (inferred from the stage scripts; the author's editor was already signed in).
- A Tripo Studio account for stage 0, or another image-to-3D service whose head model meets the list in the README section "Using a different 3D generator". Only Tripo has been tried.
- Portraits you have the right to use: your own face, an AI-generated face, or a person who gave consent.
- No Epic or Tripo assets are in this repository.

## Run it

```text
python run.py config.json --check      # paths, plugins, template content, disk space; runs nothing
python run.py config.json              # all stages, stops at the first failure (about 12 minutes on the author's machine)
python run.py config.json --from build # restart at a stage (--to, --only, --resume, --dry-run also work)
```

Copy `config.example.json`, set `name`, `paths` and `input.obj` (the bald head OBJ). Results: `<work_dir>/<name>/` (logs, `result_*.json`, `state.json`, `shots/`) and `/Game/MHPipe/<name>/` in the UE project (the playable Blueprint is `Play/BP_<name>_Playable`, the test level `Play/L_<name>_Play`).

Stages: `prep, measure, export` (Blender), `conform, rig, look, build, hair, retarget, nocr, headscale, playable, verify, snapshot` (headless UE). One editor session per script; a project can only be opened by one Unreal Editor at a time, so close the editor on that project first.

## Clothes (optional)

`python garment.py garment.json` turns a generated garment GLB into a parametric outfit (fitted once on Epic's bodyShapeB, resized by MetaHuman Creator); its wardrobe item path goes into the character config's `outfits`, then `run.py --from build`, then `run.py --motion-shots` for 33 pictures in motion. The garment must be drawn on Epic's body: `garment.py garment.json --to views` writes a front / side / back picture of bodyShapeB for the image generator (docs/garments.md, step 1). Read `docs/garments.md` first and tell the user: no cloth simulation (the garment follows the skeleton), the garment keeps the thickness the generator gave it (a padded jacket bulges at the shoulders when the arm swings back), and only one jacket has been tested. Show the user the `place` and `refine` pictures before the UE stage, and the motion pictures at the end.

## Facial hair

1. **Stage 0: remove the beard in the image, before the 3D head is made.** A beard in the image would be modeled as face surface. Prompt A in `docs/stage0_tripo_images.md` already asks for that; the jaw under a full beard is the image model's guess and cannot be checked.
2. **Pick the grooms.** Run `python run.py config.json --groom-thumbs`: it writes Epic's thumbnail of every stock beard and mustache to `<work_dir>/<name>/groom_thumbs/<WI name>.png`. Look at the portrait, narrow down by name (`S`/`M`/`L` = short / medium / long; `Stubble`, `Full`, `Curly`, `Messy`, `MuttonChops`, `PencilThin`, `Uneven`, `Goatee_*`, `Mustache_*`), open only the candidate thumbnails, and set `grooms.beard` and `grooms.mustache`. Most beards leave the upper lip bare: a beard joined to a mustache needs both slots (for example `WI_Beard_L_Full` + `WI_Mustache_S_Full` for a full beard). Leave them empty for a clean-shaven face.
3. **Density.** Stock beards are sparse: skin shows through, and a darker color does not help (melanin 0.85 to 1.0 changed the brightness of the beard area by 1 of 255; hair shadow density 1.0 changed it from 73.3 to 73.1). `grooms.facial_hair_width_mul` (1.5 in `config.example.json`) widens the strands and `grooms.facial_hair_tip_scale` (1.0) thickens their tips, in the playable Blueprint. Measured on the male test head in the MetaHuman editor view (mean brightness of the beard area, lower = denser; the full-beard photo is 48.4): Epic's width 84.8, x1.5 73.3, x1.5 with tips 1.0 67.2, x2 62.3. x2 gave a solid dark block under the chin in a 3/4 view, so the default is x1.5 with tips 1.0. Brightness is not naturalness: even x2 stayed brighter than the photo, and the strands still look like bristles up close. Width cannot fill the bare patch below the lower lip that Beard_L_Full leaves; another style (Beard_M_Curly) fills a little more. A second layer of stubble works in the editor preview, but saving it into the Blueprint needs more assembled assets, so it is not implemented. It is applied in the `playable` stage, so `--from playable` is enough to change it.

## How to check the result

The numbers in `verify` (travel distance, ground speed, foot height) only show that the character runs. **Look at the pictures in `shots/`** (face front, three-quarter, side, body, torso close-ups): no number can tell you the face is right, the hair is on, or the body reads as the intended sex. Compare the face with the source image by overlaying them with the pupils aligned, not by eye at thumbnail size.

## Pitfalls found while building this

- Log lines saying a groom was added are not proof. The `selected` value of the groom step is `None` even when it worked. Open the picture, zoom on the jaw for a beard.
- The playable Blueprint is a copy of the built one. `run.py` deletes the old copy before the `playable` stage and copies again; reusing an old copy kept the old grooms, and a groom's binding asset cannot be set from Python.
- `conform.body_constraints` set before the head fit is overwritten by the fit. It must be applied after, then committed; reload the saved asset and read the numbers back to be sure.
- Stock groom names: slots are `Hair, Eyebrows, Beard, Mustache, Eyelashes, Peachfuzz`; the wardrobe folders are plural (`Beards`, `Mustaches`).
- Only one Unreal Editor can open a project; a headless stage fails while the editor has that project open. Another project open in a second editor does not matter.

## For the AI assistant

Tell the user the limitations above before starting. If the portrait has a beard or mustache, follow "Facial hair" and show the user which grooms you picked and why. Run `--check`, then the stages, and show the user the `shots/` pictures at full size. Report what failed, with the log line. Do not push or publish anything without asking.
