# photo-to-playable-metahuman

Scripts that turn a bald head 3D model, made from one portrait, into a **playable Unreal Engine 5.8 MetaHuman character** that runs in the Third Person template.

![One portrait to a playable MetaHuman, in five steps. Top row: every optional feature on. Bottom row: every optional feature off.](docs/img/hero.jpg)

*Top: the author's best result, with every optional feature on. Bottom: the same pipeline with every optional feature off. Both portraits are AI-generated.*

![The two characters running in the Third Person template](docs/img/run.gif)

The top row uses extras that are **not part of this repository**: strand hair made with AnyHair, and skin and makeup repainted with an image generator. The bottom row is what the scripts give you on their own. See [Optional extras](#optional-extras).

## What it does

- Fits a MetaHuman to your bald head model and runs Epic's cloud auto-rig.
- Reads eye, skin, eyebrow and hair color from the portrait, builds the character with stock hair, and retargets the Third Person template's locomotion to it.
- Beards: the closest of Epic's stock beards and mustaches, picked from the portrait, with denser strands ([how](#facial-hair)).
- Plays the test level headless and checks that the character really runs, then takes pictures so you can judge the face by eye.

It is written to be driven by an AI coding assistant (`SKILL.md` is a Claude Code skill), but it is plain Python: `python run.py config.json`.

## Use it with an AI assistant

This works with an AI coding assistant that can run commands on your own Windows machine, such as Claude Code. A chat-only AI can explain the steps but cannot run them.

**As a Claude Code skill.** Put this folder where Claude Code looks for personal skills:

```powershell
git clone https://github.com/c2h5oh0802/photo-to-playable-metahuman $HOME\.claude\skills\photo-to-playable-metahuman
```

Then ask for a playable character from your portrait; the assistant reads `SKILL.md` and walks you through it.

**Or just paste this** to your assistant, in any folder:

```text
Read https://github.com/c2h5oh0802/photo-to-playable-metahuman (README.md and SKILL.md), clone it, and help me turn my portrait into a playable MetaHuman. Walk me through stage 0 (the bald head model on Tripo Studio) first, then check my setup with run.py --check before running anything.
```

The assistant cannot do these for you: install Unreal Engine 5.8 and Blender 4.3, sign in to your Epic account (and Tripo Studio, if you use it), and make the bald head model on the generator's website (stage 0). Only Claude Code has been tried; other assistants can read `SKILL.md` as plain instructions, but that is untested.

## Quick start

Needs Windows, Blender 4.3 and Unreal Engine 5.8, see [Requirements](#requirements).

**No Tripo account, or just want to try it?** [samples/male1](samples/male1/README.md) is a ready-made bald head and portrait. Skip step 1 and use its `config.sample.json` as your config.

1. **Make the bald head model by hand** from one portrait. The documented way is the Tripo Studio website: [docs/stage0_tripo_images.md](docs/stage0_tripo_images.md); another generator also works if the head meets [this list](#using-a-different-3d-generator). This step is not automated.
2. Copy `config.example.json` to `config.json`. Set `paths` and `input.obj` (the head model); set `input.portrait` to your portrait.
3. Check your setup before you spend any time:

```powershell
python run.py config.json --check
```

4. Run every stage:

```powershell
python run.py config.json
```

The scripted stages took about 13 minutes with stock hair and about 16 minutes with one custom groom on the author's PC (a clean clone of this repository, female head). Then look at `<work_dir>/<name>/shots/` and open the test level `/Game/MHPipe/<name>/Play/L_<name>_Play` in the editor to play it.

## Stages

| Stage | Tool | What it does |
|---|---|---|
| `prep`, `measure`, `export` | Blender 4.3 | Reduce the head model, measure crown and chin height, export the portrait and mesh |
| `conform`, `rig` | UE 5.8 | Fit a MetaHuman to the head, cloud auto-rig |
| `look`, `build` | UE 5.8 | Read colors from the portrait, build textures, eyes, makeup, Blueprint |
| `hair` | UE 5.8 | Import your own groom, only when `hair.abc` is set |
| `retarget`, `nocr`, `headscale` | UE 5.8 | Retarget the template's locomotion, remove the Manny foot-IK Control Rig, optional head scale |
| `playable`, `verify`, `snapshot` | UE 5.8 | Playable Blueprint and test level, headless play test, pictures |

`python run.py config.json --from rig` starts at a stage, `--resume` skips finished ones, `--dry-run` only prints the commands.

## Edit the result in MetaHuman Creator

The pipeline runs Unreal in the background, so you never see the editor. The result is still an ordinary MetaHuman Character asset, not a locked export. Open your project in Unreal and double-click the character (path printed at the end of the run) to open it in MetaHuman Creator, where you can:

- preview it under the editor's studio lighting presets,
- swap the hair, eyebrows, eyelashes, beard and other grooms for any of Epic's stock assets,
- change skin tone and makeup,
- reshape the face or body: the character is rigged, so Creator locks presets and modelling until you click **Remove Rig**; after editing, rig it again with **Create Full Rig** (Epic's cloud service; this round trip has not been tested here).

To use an edited character as the starting point of a new run, see `conform.from_character` in `SKILL.md`.

## Facial hair

![The same person, same light, in the MetaHuman editor view: no beard, the closest stock beard picked by AI, and the same beard with thicker strands](docs/img/facial_hair.jpg)

1. **Stage 0** removes the beard from the image, so it does not become part of the head shape (prompt A in [docs/stage0_tripo_images.md](docs/stage0_tripo_images.md)).
2. `python run.py config.json --groom-thumbs` exports Epic's thumbnail of each of the 32 stock beards and mustaches. Your AI assistant compares them with the portrait and sets `grooms.beard` and `grooms.mustache`.
3. `grooms.facial_hair_width_mul` (1.5) and `grooms.facial_hair_tip_scale` (1.0) in `config.example.json` thicken the strands in the playable Blueprint, because stock beards let the skin show through.

Tested: the beard-removal prompt on one AI-generated full-beard portrait (no 3D head was made from it), and the picking and widening on the sample male head shown above. Limits are in `SKILL.md`, "Facial hair".

## Using a different 3D generator

Tripo Studio is what the author used and documented, but nothing in the scripts needs it. Any image-to-3D service should do, if the head model you get meets this list. **Only Tripo has been tried.**

- **Format:** OBJ. The `prep` stage reads OBJ only; convert other formats in Blender first. Use the usual OBJ orientation (Y up, face toward +Z; it ends up facing -Y in Blender, which `bl_measure.py` assumes).
- **Content:** a bald head and neck, eyebrows kept, no eyelashes (the stage 0 checklist says why), no clothes or shoulders.
- **Texture:** UVs and a material with a base color image. It is used for two things: an unlit front render that Unreal's face tracker finds the landmarks on, and the skin tone read by the `look` stage. A delit (albedo) texture is best. Baked shadows or lighting make the skin sample come out wrong (see the comment in `scripts/ue/ue_look.py`).
- **Size:** any face count; `prep` reduces it to `input.target_faces`.

After `export`, look at `<work_dir>/<name>/mh/portrait.png` before you go on. If the face is not a clean, front-facing, evenly lit render, the later stages have nothing good to work with.

## Requirements

Windows; Python 3.8+ (standard library only); Blender 4.3; Unreal Engine 5.8 with the MetaHuman Character plugin, its optional Core Data content and the Third Person template content; an Epic account for the MetaHuman cloud auto-rig and textures; a Tripo Studio account, or another [3D generator](#using-a-different-3d-generator) that gives you a suitable head model. `python run.py config.json --check` verifies paths, plugins and template content.

## Optional extras

Everything here is off by default. The bottom row of the pictures above uses none of it.

- **Your own hair.** The default is Epic's stock hair. If you made a groom yourself (for example with AnyHair), the `hair` stage can import it; the placement numbers have to be tuned by eye. [docs/optional_custom_hair.md](docs/optional_custom_hair.md)
- **Your own clothes.** `garment.py` turns a generated garment model (for example a Tripo GLB) into a MetaHuman parametric outfit that resizes to each character's body (the garment is drawn on a picture of Epic's source body, which `garment.py` renders, so it already fits); put it in the config's `outfits`. No cloth simulation: the garment follows the skeleton. Tested with one jacket on two characters. [docs/garments.md](docs/garments.md)
- **Your own body.** Set `conform.body_mesh` to a full-body mesh in your project (any topology, A pose, no clothes) and the head and body are fitted together in one Epic Head And Body solve. On a muscular Sketchfab body the six-pack and chest line carried over, with softer edges; `conform.body_detail: true` brings the torso and leg muscle edges back. [docs/body_from_mesh.md](docs/body_from_mesh.md)
- **Head scale.** `play.head_scale_pct` scales the head bone in the animation Blueprint (the top row uses 92).
- **Skin and makeup from an image generator.** Not included, no code. The scripts use Epic's own skin and makeup settings. [docs/skin_repaint_notes.md](docs/skin_repaint_notes.md) is a field report of repainting the face texture with Google Flow, and what went wrong.

## Limits

- **Facial hair is picked, not generated.** Stage 0 removes the beard from the image; your AI assistant then picks the closest of Epic's 32 stock beards and mustaches from their thumbnails (`run.py --groom-thumbs`), and the strands are thickened (width ×1.5, tips ×1.0) because stock beards are sparse. Styles Epic does not have cannot be matched, gray beards are not handled, and whether a beard photo changes the head shape is not tested. Details: `SKILL.md`, "Facial hair".
- The bald head model is made by hand on the Tripo Studio website (stage 0).
- Windows only.
- The hairstyle and eyebrow shape are picked from Epic's stock list by you or your AI assistant.

## Status

Tested end to end on two heads, one female and one male.

- The female head was run again from a clean clone of this repository in both setups, with the stock hair (768 s) and with one AnyHair groom (968 s). Every stage passed and the walk test moved the character about 29 m.
- The male head was run from `look` to `snapshot` on the final code. The sample in `samples/male1/` (the same head, no beard) was then run end to end from a clean copy of this repository: every stage passed in 930 s with the stock hair, and the walk test moved the character 28.8 m.
- Facial hair (2026-12-12): the male head with `WI_Beard_L_Full` + `WI_Mustache_S_Full` was built end to end once with width ×2 (1269 s, every stage passed), and the final settings (`facial_hair_width_mul` 1.5, `facial_hair_tip_scale` 1.0) were run from the `playable` stage on: every stage passed in 175 s and the walk test moved the character 28.8 m. The widths (beard 0.015, mustache 0.01125) and the tip scale were read back from the saved playable Blueprint in a fresh editor. How the options look was compared in the MetaHuman editor view on the male test head (ten variants, one run).
- Body from a mesh (2026-12-14): the sample male head on a muscular CC-BY body mesh was run end to end (every stage passed in 994 s, walk test 28.8 m), then the `build` to `snapshot` stages were run again on this code with `look.top_underwear: false` (every stage passed in 653 s, walk test 28.8 m), then from `conform` to `snapshot` with `conform.body_detail: true` (every stage passed in 1163 s, walk test 28.8 m). Also run on Fab's Free Casual Girl. [docs/body_from_mesh.md](docs/body_from_mesh.md)
- Likeness is good for the face features. The head is about 12% narrower than the photo on the male test head; that comes from the Tripo model, not from the MetaHuman fit.
- Eye, skin, eyebrow and hair color are read from the photo by the `look` stage (tested on one portrait).

## Star history

<a href="https://star-history.com/#c2h5oh0802/photo-to-playable-metahuman&Date">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/svg?repos=c2h5oh0802/photo-to-playable-metahuman&type=Date&theme=dark" />
    <img alt="GitHub star history of photo-to-playable-metahuman" src="https://api.star-history.com/svg?repos=c2h5oh0802/photo-to-playable-metahuman&type=Date" width="600" />
  </picture>
</a>

The chart is an image loaded from star-history.com when the page opens; it is not stored in this repository.

## Rights

This is an independent project. It is not made, endorsed or supported by Epic Games or Tripo. MetaHuman and Unreal Engine are trademarks of Epic Games; Tripo is a trademark of its owner. The names are used only to say what the scripts work with.

No Epic or MetaHuman assets are included. The only content from a third-party service is the sample head in `samples/male1/`, an AI-generated mesh made with Tripo Studio (terms in its README). Only use portraits you have the right to use: your own face, an AI-generated face, or someone who gave consent. MetaHuman and Tripo have their own terms; read them before you publish a character.

## License

MIT (see `LICENSE`). It covers the scripts and documents in this repository and the AI-generated sample files in `samples/`. Unreal Engine, MetaHuman and Tripo are under their own terms; nothing of Epic's is included, and the sample head was made with Tripo Studio under its terms. A few lines in `scripts/ue/ue_build.py` follow Epic's example script `example_add_grooms.py` (noted in a comment there).
