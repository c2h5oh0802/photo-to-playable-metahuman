# photo-to-playable-metahuman

Scripts that turn one photo of a face into a **playable Unreal Engine 5.8 MetaHuman character** (Third Person template): fit a MetaHuman to a bald head 3D model, auto-rig it, build it with stock hair, retarget the template's locomotion, verify it by playing headless, and take pictures to judge by eye.

Written to be driven by an AI coding assistant (see `SKILL.md`, a Claude Code skill), but plain Python: `python run.py config.json`.

## Not supported: facial hair

**The pipeline does not read or reproduce a beard or mustache from the portrait.** You can add one of Epic's stock beards by config (`grooms.beard`, for example `WI_Beard_S_Stubble`), but it is not matched to the portrait, and a portrait with a full beard has not been tried. Use a clean-shaven portrait, or have the beard removed in stage 0. Details: `SKILL.md`, "Known limitations".

## Not included: skin repaint and makeup from an image generator

The skin and makeup come from Epic's own settings. Repainting the face texture with an image generator (we tried Google Flow) is not part of the pipeline and no code for it is included; `docs/skin_repaint_notes.md` is a field report of what we did and what went wrong.

## How it goes

1. **Stage 0, by hand:** portrait -> bald front image + side image -> bald head 3D model on the Tripo Studio website (your account, your credits). `docs/stage0_tripo_images.md`.
2. **`run.py`:** `prep, measure, export` (Blender 4.3), then `conform, rig, look, build, hair, retarget, nocr, headscale, playable, verify, snapshot` (headless UE 5.8).
3. Look at `<work_dir>/<name>/shots/`. Open the test level `/Game/MHPipe/<name>/Play/L_<name>_Play` in the editor to play it.

## Requirements

Windows; Python 3.8+ (standard library only); Blender 4.3; Unreal Engine 5.8 with the MetaHuman Character plugin, its optional Core Data content and the Third Person template content; an Epic account for the MetaHuman cloud auto-rig and textures; a Tripo Studio account. `python run.py config.json --check` verifies paths, plugins and template content before you spend time.

## Rights

This is an independent project. It is not made, endorsed or supported by Epic Games or Tripo. MetaHuman and Unreal Engine are trademarks of Epic Games; Tripo is a trademark of its owner. The names are used only to say what the scripts work with.

No Epic, MetaHuman or Tripo assets are included. Only use portraits you have the right to use: your own face, an AI-generated face, or someone who gave consent. MetaHuman and Tripo have their own terms; read them before you publish a character.

## Optional: your own hair

The default is Epic's stock hair. If you made a groom yourself (for example with AnyHair), the `hair` stage can import it; the placement numbers have to be tuned by eye. See `docs/optional_custom_hair.md`.

## Status

Tested end to end on two heads (one female, one male). The female head was run again from a clean clone of this repository in both setups, with the stock hair (768 s) and with one AnyHair groom (968 s): every stage passed and the walk test moved the character about 29 m. The male head was run from `look` to `snapshot` on the final code, not from a clean clone. Likeness is good for the face features; the head is about 12% narrower than the photo on the male test head, and that comes from the Tripo model, not from the MetaHuman fit. Eye, skin, eyebrow and hair color are read from the photo by the `look` stage (tested on one portrait); the hairstyle and eyebrow shape are picked from Epic's stock list by you or your AI assistant.

License: MIT (see `LICENSE`). It covers the scripts and documents in this repository only. Unreal Engine, MetaHuman and Tripo are under their own terms; nothing of theirs is included. A few lines in `scripts/ue/ue_build.py` follow Epic's example script `example_add_grooms.py` (noted in a comment there).
