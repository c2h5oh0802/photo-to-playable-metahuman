# Stage 0: one portrait -> bald front image + side image -> bald head 3D model

The driver (`run.py`) starts from a **bald head model** (`input.obj`). This page is how the author gets that model from a single portrait. It is done by hand on the **Tripo Studio website** (no API, no MCP) and is not automated. Your AI assistant should walk you through it step by step (see "For the AI assistant" below).

Only use portraits you have the right to use: your own face, a face you generated with AI, or a person who gave consent.

## Workflow (Tripo Studio canvas)

1. **Source portrait** -> image-edit node (model: GPT Image 2.5, 1 image, aspect 1:1), prompt A below -> **bald front image**. Regenerate until it passes the checklist; the author usually kept one of 3-4 variants.
2. **Bald front image** -> a second image-edit node (same settings), prompt B below -> **side-profile image**.
3. **Front + side** -> "High-fidelity model" node, settings below. The front image goes into the first input slot, the side image into the second.
4. Export the model (neck and shoulders come cut off flat) and put the file in `input.obj`. Also set `input.portrait` to the source photo (PNG or JPG; convert WebP first) so the `look` stage can read eye, skin, eyebrow and hair color; `input.portrait_bald` is optional.

## Prompts

Prompt A, bald front image (input: the source portrait):

```
Remove the hair and the eyelashes. Keep the eyebrows. Do not keep the body: keep only the head and the neck, and remove the clothes. Plain gray background with nothing else in it. The whole head must be visible and complete. Important: no eyelashes at all. If there is a beard, remove it and predict accurately what this person looks like without a beard.
```

The last sentence was added on 2026-12-12 and tried on one AI-generated full-beard portrait: the beard was gone in the result, with a shaved shadow left around the mouth and jaw (color only, not shape). The jaw under a full beard is the image model's guess. No 3D head was made from that result yet.

Prompt B, side image (input: the bald front image):

```
Generate a true side-profile view (90 degrees). Keep the facial features three-dimensional, not flat. Give me only the side view, no front view.
```

These are translations of the prompts the author actually used (written in Chinese). Nothing was added to them. If you change the wording, re-check the result against the checklist.

## "High-fidelity model" node settings (as used, 2026-12-10)

| Setting | Value |
|---|---|
| Input mode | Multiview (front in slot 1, side in slot 2, slots 3 and 4 empty) |
| Model | H3.5 preview |
| Texture | on |
| Delight (remove baked lighting) | on |
| Texture resolution | **2K** (4K and 8K not used) |
| PBR | off |
| Generate parts | off |
| Face count | 5,000,000 (slider at its maximum) |

**Why only 2K texture:** the pipeline does not use this texture for the final skin (that comes from MetaHuman). The texture is used for one thing: `mh_export.py` renders an unlit front portrait of the head with it, and Unreal's face tracker (`track_face_landmarks_from_image` in `ue_conform.py`) finds the facial landmarks on that portrait to fit the MetaHuman to your head. Higher texture resolution or PBR gives that step nothing more to work with (author's reasoning, consistent with the code).

The prep stage decimates the model to about 100,000 faces (`input.target_faces`), so the 5,000,000 face count is only input for that step. A lower count was not tried.

## Check each image before you spend 3D credits

- Front: no hair, **no eyelashes**, eyebrows present, head complete (nothing cropped), neck only (no clothes, no shoulders), flat gray background.
- Side: a real profile, not a three-quarter view; nose, lips and chin have depth (the reason for "not flat" in prompt B); same head as the front image.

## For the AI assistant guiding the user

1. Tell the user this stage runs on the Tripo Studio website with their own account and credits. Do not call the Tripo API or an MCP server for it.
2. Ask the user to upload the source portrait to a canvas and make the two image-edit nodes with prompts A and B. Ask for a screenshot or file of each result and check it against the checklist yourself before moving on. Ask them to regenerate when it fails.
3. Before every generate click, ask the user to read the credit number on the button to you. Credits and plans change.
4. Ask for the node settings from the table above, then the export (format and file path). Put that path in `input.obj` and run `python run.py <config> --check` before the first run.

## Facts and gaps

- On the author's account (2026-12-10) the GPT Image 2.5 regenerate button showed 0 credits (a crossed-out 20 next to it). The high-fidelity node with the settings above showed 55 (a crossed-out 125 next to it).
- Export format and options of the high-fidelity node are not recorded. The driver reads an OBJ (`input.obj`); the portrait render needs the texture to come with it.
- Tested: two portraits (one female, one male) went through the whole pipeline. `bl_measure.py`, which measures the head height for scaling, has been checked on three heads.
- **Facial hair.** Prompt A removes the beard too; the beard is put back later from Epic's stock grooms (see `SKILL.md`, "Facial hair"). Whether a beard photo still changes the head shape after removal is not tested.
