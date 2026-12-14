# Your own body mesh

Give the pipeline a full-body mesh and the MetaHuman gets that body: your head on top, the body mesh's proportions below, rigged and playable like any other run.

![A muscular body mesh from Sketchfab (top) and the MetaHuman body after the conform stage, rendered with the same camera (bottom); right: the result in Unreal](img/body.jpg)

*Top: the source body, ["Handsome Male Basemesh"](https://sketchfab.com/3d-models/handsome-male-basemesh-c019811ad1e1468397adc47a129f9c0a) by [BIGE](https://sketchfab.com/ZBIGE), [CC-BY-4.0](http://creativecommons.org/licenses/by/4.0/). Bottom: the MetaHuman body mesh after the conform stage, same camera and shading. The head is the sample male head.*

## How to use it

1. Import the body into your Unreal project (drag a GLB or FBX into the Content Browser). Any topology works. It must stand in an **A pose**, be **unclothed or in tight underwear**, and be real-world size.
2. In the config, set `conform.body_mesh` to its asset path, for example `/Game/Bodies/MyBody/StaticMeshes/MyBody.MyBody`.
3. Run as usual. The `conform` stage:
   - exports the body mesh and places your head on its neck in Blender (uniform scale and offset, iterated closest points);
   - runs Epic's **Head And Body** solve once, so the face and the body are fitted together;
   - turns a body with reversed triangle winding (normals pointing in) the right way first; with inward normals the solve still reports success but the body comes out broken.

`look.top_underwear: false` takes away the tank top that MetaHuman paints on the body skin by default.

Turn **Nanite off** on the body mesh (Static Mesh editor, Nanite Settings). The glTF import turns it on, and with Nanite on the pipeline only gets the coarse fallback mesh (10,654 triangles on one test body). `result_body_target.json` warns when it is on.

## Why the muscle edges stay soft

The solve keeps the big shapes and rounds off the edges. A step after the solve was tried and is not included, because it did not change what you see:

1. the conformed body was lined up with the body mesh, and every torso and leg vertex moved along its normal onto the body mesh surface;
2. the result went back into the character with Epic's `ConformBodyToTarget`, and the skeleton with `SetBodyJoints`, before rigging.

The vertices ended a median 0.3 mm from the body mesh (5.3 mm after the solve alone; 0.0 mm without smoothing), yet in renders the abdominal grooves and the serratus looked almost the same as after the solve alone (mean pixel change 5 of 255). Both meshes have edges of about 5 mm on the torso, so the density is not the limit. Our reading, not proven: the MetaHuman body's edge loops do not follow this body's muscle grooves, so its vertices cannot fall into them. Sharp edges would need the detail baked into a normal map, which this pipeline does not do.

Found on the way:

- `SetBodyMesh` with the body's own vertices unchanged moved the body by a median 5.5 cm; after rigging the neck came apart and the arms bent. Do not use it.
- Setting the body after rigging does not last: a rigged character reloads its body from the rig.
- `ConformBodyToTarget` moved the head mesh by a median 1.6 cm even when the body vertices did not change.

## What carries over

Measured on two bodies:

- **A muscular body** (the picture above): the six-pack, the line between the pectorals and the separation of the thigh muscles carry over. Edges are softer than in the source, and the small muscles on the side of the ribs mostly disappear. The torso surface is a median 19 mm from the source mesh, the legs 12 mm. Every stage passed and the walk test moved the character 28.8 m.
- **Fab's Free Casual Girl** (nude body mesh): the waist and hips matched, the chest came out smaller than the mesh.

Shapes outside Epic's body model, such as very large breasts or stylized proportions, come out closer to an ordinary body.

## Settings

| Key | Default | What it does |
|---|---|---|
| `conform.body_mesh` | none | UE path of the full-body mesh |
| `conform.body_head_scale` | 1.0 | 1.0 keeps your head's size. `"fit"` takes the body mesh's head size (on the Casual Girl that was 0.80 and the head looked too small). A number sets the scale. |
| `conform.body_estimate_joints` | false | Epic's estimate-joints-from-mesh. On, the Casual Girl's fingers stretched into long strands in every motion shot. |
| `look.top_underwear` | true | false = no painted tank top |

## Limits

- **One solve only.** A second solve does not work: Body Only after the head fit resets the face to Epic's default, and a head fit after a body fit re-estimates the body.
- **No clothes in the body mesh.** Clothing becomes part of the body shape. For a body estimated from a photo of a clothed person, see "Body" in `SKILL.md` (redraw the photo in tight clothes first).
- **Sharp muscle edges do not carry over** (see above).
- Windows, UE 5.8, as for the rest of the pipeline.
