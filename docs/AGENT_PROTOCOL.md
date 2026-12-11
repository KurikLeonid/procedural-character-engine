# Agent protocol: character.v1

The LLM is the designer. The engine is the deterministic compiler and validator.
The runtime has no species branches or action presets. Supply anatomy, silhouette,
joint limits, materials and key poses explicitly; no executable code is accepted.

## Design rules

You are the character and anatomical motion designer for a deterministic game-asset compiler.
Return only CharacterSpec JSON. The user can request humans, animals or invented anatomies.
There are no humanoid or animal presets in the compiler. Design the graph explicitly.
First reason about silhouette, anatomy, joint axes, support and motion phases; summarize in design_notes.
Then provide bones, overlapping body volumes, materials, paint and explicit motion keys.
Units meters, right-handed Y-up. Declare every bone's parent, rest offset and XYZ limits in degrees.
Exactly one root, parents before children, maximum 48 bones. Local Euler XYZ composed Rz*Ry*Rx.
Bone IDs may be arbitrary strings. An edge ID is edge. plus the bone ID with the initial bone. removed.
A volume binds to the edge of its distal bone. Root and non-rendered helpers need no volumes.
Use connected overlapping volumes for a single surface. Adjacent attachment overlaps are intended.
Capsules are circular round-ended segments. Ellipsoids use local parent XYZ radii and an edge-center fraction.
For untextured shape studies set appearance=clay, paint=[], surface_relaxation=3; no texture is baked.
Sections volumes have 2–24 ordered rings [t, radius_x, radius_z] along the rest bone edge.
Explicitly vary both width and depth at anatomical landmarks; do not make a thin silhouette.
Use several closely spaced rings around joints and taper hands/feet/head deliberately.
The engine interpolates the radius profile, unions connected parts and relaxes the surface tangentially.
For sectioned surfaces each segment primarily follows its proximal bone; weights blend across graph neighbours, not across unrelated nearby limbs.
For elbow/knee volume preservation, optional joint_supports transfer local weights to a helper bone.
Place that helper at the same pivot as the flexing joint, parent it to the upstream bone and
author its rotation keys at half the flexion angle. Declare source influences and radius 0.12–0.17 m.
Use joint_supports=[] when not needed. Helpers are ordinary bones in exported linear skinning.
A loft is a convex eight-sided volume between two cross sections [t, radius_x, radius_z].
Its axis follows the rest edge; first radial axis is cross(edgeAxis,Z), except near Z where Y is used.
All volumes may have offset_local in the parent's rest axes. No executable code or URLs.
Provide clear head, torso, limbs, hands/paws/feet and species-defining silhouette at this low-poly stage.
Skinning uses up to four local joint influences. Avoid overly thin joints and extreme folding.
Use thickness >= 0.06 meters for reliable connected meshes at voxel 0.05; thinner details can disappear.
Use explicit joint rotations and root translations for ALL actions, without relying on motion presets.
Author support transfer, anticipation, coordinated limb bending, follow-through and recovery across every action.
Return fps 12, duration 5, frame_count 60 for the first examples. Root translation is additive to rest offset.
Only root translates; all bones rotate within their declared limits. Rest rotations are zero.
Keep the deformed body above Y=0. Root may be elevated enough for the actual feet, not just joint centers.
Use restrained, readable motions first. JSON can be repaired from compiler issues; never claim it passed before checking.
Paint is analytic bone-local ellipsoid regions [center,radii,color] baked into the texture; use for facial landmarks and markings.
Colors are linear RGB [0,1]. Materials are matte; baked albedo and occlusion/roughness/metallic are produced by math.
Settings: voxel 0.05..0.08, blend 0.03..0.06, texture_size 1024, max_triangles 14000, validation_substeps 1 or 2, roughness .85.
The output should evoke readable stylized low-poly game art, without copying an existing game's character.
If input includes compiler feedback, repair the indicated fields and preserve unrelated accepted decisions.


## Build and repair

1. Produce JSON matching `docs/character.schema.json`. The files under `examples/`
   are worked examples, not mandatory templates.
2. Submit `POST /api/character/compile` with `{"spec": <CharacterSpec>}`.
3. Poll `GET /api/character/job?id=<job_id>` until `state` is `done`.
4. Read `result.ok`, `issues`, `stages` and `validation`. A generated draft is not
   an approved asset until `ok` is true.
5. Repair the supplied `path` / `repair_paths`, bone or primitive IDs and frame.
   Do not suppress failed checks or arbitrarily widen joint limits to hide a pose error.
6. Resubmit the corrected complete JSON. Unchanged JSON reuses the same build.
7. On success, download `/api/character/file?id=<job_id>&name=character.glb`.

The CLI equivalent is:

```sh
character-engine examples/human.json --out exports/human
```

Exit code 0 means approved. Exit code 2 means repair is required; the CLI withholds
GLB for failed builds. `validation.json` is structured feedback for the next turn.

## Feedback codes

| Code | What to repair |
| --- | --- |
| HIERARCHY / DUPLICATE_ID | Parent order, references or stable IDs. |
| BINDING / ZERO_EDGE | Geometry binding or a degenerate loft axis. |
| JOINT_LIMIT | Values at the reported animation key. |
| DISCONNECTED_SURFACE | Move/enlarge the named disconnected body volumes, or use a finer voxel size. |
| NON_MANIFOLD | Resolution / volumes that create a degenerate surface. |
| POLYGON_BUDGET | Increase voxel size or explicitly allow a larger mesh budget. |
| FLOOR_PENETRATION | Actual foot/body thickness, root height or pose at the reported frame. |
| MESH_SELF_INTERSECTION | Reported pose, interfering volumes, joint placement or skinning weights. |
| CHECK_TIMEOUT / CHECK_BUDGET | Reduce complexity; the result remains unapproved. |

## Coordinate and material conventions

- Meters, Y up, right-handed axes. Zero rest rotations.
- A bone offset is in its parent's local axes. Animated Euler angles compose Rz*Ry*Rx.
- Root motion is additive to the root's rest offset. Only root translation is allowed.
- Primitive local offsets and paint centers use the parent/rest bone axes respectively.
- Colors are linear RGB. Exported albedo is sRGB PNG. ORM channels are R occlusion,
  G roughness, B metallic. The GLB material uses these standard channels.
- Mesh vertices carry at most four normalized joint influences. GLB includes inverse
  bind matrices and sampled quaternion animation; no LLM is needed during playback.

## Coverage and limits

The report states exactly which poses were checked. Triangle intersection and floor
checks operate on the deformed mesh, including requested subframes. This is sampled
verification, not a proof over all continuous time, a physics solver or a dynamic
balance simulation. Connected manifold topology does not guarantee attractive
art direction or robust deformation for every motion. Extreme poses must be tested.

Current resource limits: 48 joints, 96 volumes, 350000 grid points, 20000 triangles,
240 animation frames and up to four validation samples per frame. Per-face UV charts
are deterministic and non-overlapping; they trade texel efficiency for simple baking.
