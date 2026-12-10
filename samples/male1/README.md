# Sample input: male1

A ready-made input, so you can try the pipeline **without doing stage 0 on Tripo Studio**.

| File | What it is |
|---|---|
| `head.obj`, `head.mtl`, `head_basecolor.jpg` | Bald head mesh (100,000 faces, with UVs), its material and its base color texture. About 7 MB together. |
| `portrait.png` | The AI-generated portrait the head was made from. |
| `portrait_bald.png` | The bald front image used to make the head. |
| `config.sample.json` | A config with these files. Paths are relative to this folder. |

## Run it

1. Copy `config.sample.json` to `config.json` in this folder (it is git-ignored).
2. In `config.json`, set `paths.ue_editor`, `paths.ue_project` and `paths.blender` to your own.
3. From the repository root:

```powershell
python run.py samples/male1/config.json --check
python run.py samples/male1/config.json
```

Everything it writes goes to `samples/male1/work/` and to `/Game/MHPipe/SampleMale1/` in your UE project. No beard is set, because the portrait is clean-shaven.

## What you should get

![Face and body of the sample character in the Third Person test level](result.jpg)

Run from a clean copy of this repository on the author's PC: every stage passed in 930 s, and the walk test moved the character 28.8 m. The face is yours to judge by eye: look at `work/SampleMale1/shots/`.

## Where it comes from, and the license

- The portrait is an AI-generated face. It is not a real person.
- The head was made from it with Tripo Studio (stage 0), then reduced from about 4.9 million to 100,000 faces with the same Decimate step as the `prep` stage. Nothing else was changed. The first line of `head.obj` (`# AIGC=...`) is Tripo's AI-generated-content label; it is kept as it came.
- Tripo's [Terms of User Agreement](https://www.tripo3d.ai/terms) (last updated 2026-11-13, section 5.2): Free Outputs are public with copyright waived, and Paid Content belongs to its owner, who may distribute it. Either way the author may publish this file. Terms can change; read them yourself before relying on this.
- The author publishes these files under this repository's MIT license. They are AI-generated; keep that label if you pass them on.
