# Optional: your own hair instead of the stock hair

**You do not need this to get a character.** Without `hair.abc` in the config, the `hair` stage is skipped and the character keeps Epic's stock MetaHuman hair (the default; most users stay here). Use this page only if no stock style looks like the photo and you have made a groom yourself.

## What you bring

An Alembic strands file (`.abc`) of the hair, exported from a hair tool you run yourself (for example AnyHair). This repository does not include any hair tool and does not describe a tool's export settings: read that tool's own documentation. Nothing here has been tested with any other hair source than the one groom described at the end.

## What the pipeline does with it

| Stage | What it does |
|---|---|
| `hair` | imports the `.abc` as a groom, makes a copy with physics simulation off (simulated hair drifts on a character driven by a Blueprint), puts that copy into the Hair component of a copy of the assembled Blueprint |
| `headscale` | optional, `play.head_scale_pct`: scales the head bone in the animation Blueprint |
| `playable` | builds the Third Person character; for a custom groom it also re-parents the hair so it follows the Body's `head` bone (`ue_hair_fix.py`, `ue_hair_graph.py`) |

## The numbers you must tune by eye

A groom has its own origin and size, so three groups of numbers depend on your file. There is no automatic fit:

- `hair.import_scale`, `hair.import_rotation`: the Alembic conversion settings (default 1 and 0). Change them if the imported groom comes in the wrong size or turned.
- `hair.xf` = `[x, y, z, yaw, scale]`: placement in the assembled Blueprint, relative to the Hair component's parent. Required when `hair.abc` is set.
- `play.hair_attach` = `{loc [x, y, z], rot [roll, pitch, yaw], scale}`: placement relative to the Body's `head` bone in the playable character. Required for a custom groom.
- `hair.material`, `hair.brow_material`, `hair.lash_material`: optional material instance asset paths; without them the Blueprint keeps its own hair material.

Start from the example values below only to see what the numbers look like. They fit one groom on one head and will not fit yours.

## Tuning loop

Edit the config, then run from the hair stage to the pictures:

```
python run.py config.json --from hair --to snapshot
```

That took 406 s in the test below (hair 86, retarget 33, nocr 28, headscale 27, playable 94, verify 41, snapshot 98). Look at `shots/` in the work folder after each try. Of these stages only `ue_hair_graph.py` is documented as re-runnable; the full stage list was run once per character in the test, so re-running on an existing character is expected to work but was not checked.

## What was tested

One run from a clean clone of this repository, on the author's female test head with one AnyHair groom (a long black style with bangs): every stage passed in 968 s, the walk test moved the character 2879 cm, the verify stage reports the hair attached to the Body's `head` bone, and the pictures show the hair in place (still pictures: they do not show it moving). The values used were:

```json
"hair": { "xf": [-0.35, -5.12, 113.99, 90, 0.523] },
"play": {
  "head_scale_pct": 92,
  "hair_attach": { "loc": [-31.968875, -0.724145, 0.036439], "rot": [-90, 2.7e-05, 90], "scale": 0.523 }
}
```

Not tested: any other groom, a groom for a male head, a custom beard (there is no import path for one), and anything about how the hair looks in motion beyond the walk test.
