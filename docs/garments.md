# Your own garment (parametric outfit)

`garment.py` turns a generated garment model (a GLB, for example from Tripo) into a MetaHuman **parametric outfit**: a Wardrobe Item that MetaHuman Creator resizes to each character's body. You fit the garment once, on Epic's source body `bodyShapeB`; every character built with `run.py` can then wear it.

Tested with one garment, a cropped techwear jacket, on the female test head and the male test head. Read [Limits](#limits) before you promise anything.

![The same generated jacket on a female and a male character: jog front, attack, jog side](img/garment.jpg)

*One jacket from Tripo, fitted once, resized by MetaHuman Creator to both bodies. Frames from `run.py --motion-shots`. Right column: the padded shoulder bulges when the arm swings back (see Limits).*

## How it works

```text
garment GLB --place--> on bodyShapeB --refine--> sleeves on the arms, one layer, out of the skin --export--> GLB
   --outfit (UE)--> static mesh -> cloth asset (skin weights from bodyShapeB) -> outfit asset -> wardrobe item
```

The UE part follows Epic's own default garment (`WI_DefaultGarment`, the white T-shirt and shorts in the MetaHuman Creator plugin): copies of its Dataflow graph `DF_DG_bodyShapeB`, its outfit asset (template `MakeResizableOutfitTemplate`) and its wardrobe item, pointed at your mesh. The skin weights are transferred from bodyShapeB to the garment (closest point on surface). Two changes from Epic's default: the garment's materials are made two-sided (one layer of cloth: the inside of the collar and cuffs is its back side), and the wardrobe item's body mask is removed (Epic's mask hides the body under a T-shirt and shorts outline, which would leave holes under a different garment).

## Steps

### 1. Make the garment model

1. **Picture.** One garment, no person inside it (a "ghost mannequin" product shot), plain background. Front, side and back views if your 3D generator takes several. Also make one picture of the garment worn by a full-height figure: you measure the placement numbers on it.
2. **3D model.** The jacket was made with Tripo Studio from the front, side and back pictures, with high-precision geometry, retopology and textures on, then exported as GLB. Other generators are untested; the model must be one garment, roughly symmetric left to right.

The garment keeps the thickness and shape the generator gave it. Nothing in these scripts slims or reshapes it, apart from the sleeves following the arms and the cuffs ending at the wrists.

### 2. Config

Copy `garment.example.json` to `garment.json` and set `name` (letters, digits, `_`; it becomes the asset names), `paths` (the same as for `run.py`) and `input.glb`.

Placement (`place`), in metres on bodyShapeB (1.70 m tall):

- `width_m`: full width of the garment, left sleeve end to right sleeve end, once it is on the body.
- `top_z`: height of the collar top above the floor.

Read both off the picture of the garment on a full-height figure: pixels divided by the figure's height in pixels, times 1.70. They are starting values; the renders of the `place` stage show whether they are right. `rot_z_deg` turns the garment first (180 if it comes in backwards). The example file holds the values used for the jacket.

### 3. Run

```powershell
python garment.py garment.json --check
```

```powershell
python garment.py garment.json
```

Stages: `body` (UE: exports bodyShapeB once, kept in `<work_dir>/garments/_body/`), `place`, `refine`, `export` (Blender), `outfit` (UE). Like `run.py`, every UE stage opens the project headless, so close the editor on that project first. The whole run for the jacket took 155 s on the author's PC.

**Look at the pictures before you use it:** `<work_dir>/garments/<name>/place/fit_front.png`, `fit_side.png` (garment placed) and `refine/fit_*.png`, `refine/pen_*.png` (after refine; red on the body = skin outside the garment, which is normal at the neck, hands and below the hem). If the garment sits too high, too low or too wide, change `place` and run `--from place`.

### 4. Put it on a character

Add the wardrobe item path that `garment.py` prints to the character's config, then rebuild from the `build` stage:

```json
"outfits": ["/Game/Garments/TechJacket/WI_TechJacket.WI_TechJacket"]
```

```powershell
python run.py config.json --from build
```

### 5. Check it in motion

```powershell
python run.py config.json --motion-shots
```

33 torso pictures in `<work_dir>/<name>/shots_motion/`: jog (4 frames), two attacks (3 and 2 frames), jump and charged attack, each from the front, side and back. Look for skin poking through the garment. With the environment variable `MHP_MOTION_BODY=1` every picture is also taken with the garment hidden (`*_body.png`), to tell the animation's own intersections from the garment's.

## What was tested

- The jacket on the female test head and on the male test head (masculine body): every `run.py` stage passed (877 s and 945 s), and 33 motion pictures each showed no skin poking through the jacket. A fist goes into the face in one attack frame with and without the jacket: that comes from the retargeted animation.
- Reproduced from the Tripo GLB with `garment.py` alone (a fresh work folder, bodyShapeB exported again): every stage passed in 155 s, and the exported GLB had the same 33,133 vertices as the one the two characters wore, with a largest position difference of 0.0 m. That wardrobe item was not put on a character again.

## Limits

- **No cloth simulation.** The garment is skinned to the body's skeleton and only follows the bones. Nothing hangs, swings or folds.
- **Thick garments bulge at the shoulders when the arm swings back.** The jacket is a padded jacket: its sleeves are 1.3 to 1.5 times as thick as the arm (female upper arm 5.2 cm radius, sleeve 7.1 cm), and the back panel sits about 3 cm off the body. When the arm swings back (jog side view), that fabric fills the gap between arm and back and reads as a hump. The skinning is not the cause: in that pose the garment-to-skin distance changed by at most 1.6 cm (female) and 1.8 cm (male). Slimming the garment would remove it, but changes what the generator made, so it is not done.
- **One garment tested.** Only a jacket (sleeves, collar, no hood). Trousers, skirts, dresses, hoods and anything that must move separately from the body have not been tried. The sleeve step assumes sleeves pointing sideways from the shoulders.
- Small white specks on the jacket's chest strap in close-ups; not investigated.
- The first outfit in `outfits` replaces whatever the character's Outfits slot held; later ones are added to it. Two garments worn together were not tested.
- Windows, UE 5.8, Blender 4.3 only.
