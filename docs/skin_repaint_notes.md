# Field report: repainting the face texture with an image generator

**This is not part of the pipeline and no code from it ships here.** The `build` stage uses Epic's own skin and makeup settings (plus the skin tone, eye and hair colors the `look` stage reads from your photo). This page is what the author learned when trying to go further: letting an image generator (we used Google Flow) repaint the MetaHuman face base-color texture to get makeup and better skin. Read it before you try that with your own generator and your own AI assistant.

Where this comes from: the author's script comments and session notes from one project, December 2026, one female test head, one generator. It was not re-run for this page, and nothing was tested on other heads or other generators. The lab scripts are not in this repository because they read hand-prepared files and hard-code pixel coordinates read off one texture.

## What we did

1. Exported the built character's baked face base-color texture (`T_Head_BC`, 2048 x 2048, sRGB) to PNG with `unreal.AssetExportTask`. The roughness texture (`T_Head_SRMF`) is 8192 x 8192 and came out at about 88 MB as PNG.
2. Gave the texture, or a crop of it, to the generator. The prompt said, in effect: this is a color texture from a PBR workflow, keep every facial feature at the same UV position, add skin detail, flat light, no shadows.
3. Round 1 asked for no makeup, and the result was close to a bare face. Round 2 took the round-1 pick as input and added makeup words (fine eyeliner, light brown eyeshadow, light blush, a soft pink lip). We picked one result per round by eye.
4. Did not use the result as the new texture. We composited only parts of it back into the original with scripts, imported that as a **new** texture next to the old one (copying the old texture's import settings), and pointed the face material instance's `Basecolor Baked` parameter at it. Pointing the parameter back at the original is the undo.

## What went wrong

**The generator is not UV-safe.**
- It redraws the strip inside the eye slit and the ear areas of the UV badly. Keep those, and the seam at the neck, from the original texture.
- Its overall brightness and color drift from the original, so the face stops matching the neck (the neck is on the same texture). We matched it with a per-channel gain measured on neck patches, then separately matched the chin and jaw (no makeup there) and faded back to 1.0 down the neck.
- It leaves a woven pattern and blocky patches in the skin, and our texture also had yellow-brown patches at the mouth corners and chin (probably from the same edit; the script comments do not say). We measured the yellowness in Lab and pulled it back toward the surrounding skin; for the lips we smoothed the blocks and kept the vertical lines.
- Small dark dots (moles, freckles) were in both the repainted and the original MetaHuman texture. The goal was realistic skin without blemishes, so we removed compact dark dots by inpainting from both (long creases left alone). That is a taste decision, not a fix. The neck and upper-chest moles are on the **face** texture's lower edge, not on the body texture.

**Compositing choices that mattered.**
- A "take the AI pixels where they differ" gate misses blush, because blush differs too little from the base. Fixed soft regions (brows, cheeks, lips) worked better.
- Keep the eye area of the base untouched and do eye makeup separately. For eyeliner we took only pixels the generator made clearly darker than the original, and clamped the glossy highlights it paints inside the liner.

**Lighting gets painted into base color.** The nose came out looking wide. The mesh was not wider (alar width measured the same, about 36 to 38 mm, at every stage); the repainted texture had the nose highlight and the shadow beside the nostrils painted into base color, and the camera was low. Fix: inside a nose mask, replace the color with a smooth tone interpolated from the surrounding skin, keep pore detail from the original, keep the nostril interiors, and reset the nose roughness. Check the nose and the area around the mouth for painted-in light before you import anything.

**The makeup was faint in the engine.** We did not find out why.

**Texture-swap traps in UE (found by getting them wrong):**
- Re-importing the roughness texture (`SRMF`) with pixel-identical content made the whole face darker, cause not found. When you only change color, keep using the existing roughness asset.
- In play-in-editor the face material slot is already a dynamic instance, so a changed texture parameter has to be written back to it.
- Capture with `r.TextureStreaming 0`. Without it, small moles and lip lines are missing and the measured lip-shape difference changed (0.48 and 0.81 between the two settings), so measurements made without it are not reliable.

**Pores that never showed.** The cause was subsurface scatter distance, not texture detail. Lowering `Scatter Distance Global Multiply Post-Bake` on face and body from 1.0 to 0.4 made pores visible; raising micro-normal strength (0.7 to 1.6), enabling regional pores, screen percentage and depth of field did nothing. A cost: the skin is a little less rosy and darker at the nostril edges and jaw. We also flattened isolated bumps (moles, pimples) in the baked normal map and left pores and creases.

**Makeup read wrong, and it was our makeup, not the generator's.** After we dropped whole-image repainting for scripted layers (blush, shadow, liner, highlight, lips, gloss, each with its own strength), the eyes looked puffy and the outer corners looked turned up. The causes were a large pink-red eyeshadow area, highlighted lower lids and a liner wing we drew too steeply. The face itself matched the photo. Photograph the bare face first, so you can tell makeup from face shape.

**"Softer light" and "light makeup" did not make the character look more like the photo.** What measurably helped was matching the camera to the photo: the face sat tilted back by about 4 degrees, and raising the camera about 9 degrees cut the measured eye and mouth shape difference from 1.09 to 0.62 (the input image itself scores 0.61 to 0.64). Skin texture, lip highlight and eye coloring were the other differences we found; we did not measure how much each one mattered.

## What we would do now (opinion, not measured)

Do not replace the whole texture. Start from the engine's own makeup settings, which the `build` stage already sets (foundation, blush, lips, eye liner), and use a generator only for small patches, with the checks above. If you want more control than the engine settings give, drawing makeup as separate layers with your own script was easier to adjust than regenerating the whole image, because each layer has its own strength.

## Not covered

Other heads, male heads, other generators, newer MetaHuman skin features that may already cover some of this, and the terms of use of the generator's outputs (read them before you publish a character). The MetaHuman face UV layout is expected to be shared between characters, so pixel coordinates may carry over, but we did not check.
