# Procedural Character Engine

An MIT-licensed local engine for text/JSON-driven low-poly game characters and skeletal animation.
An LLM designs the character and motion. The engine builds geometry, assigns skin weights,
bakes textures, checks the deformed surface and exports glTF 2.0 / GLB.

The current studio includes a human, a quadruped and a four-armed alien. Their JSON is
an example of agent-authored input, not a hidden character-specific algorithm.

## Run locally

Python 3.11+ and a browser with WebGL are required.

```sh
git clone https://github.com/KurikLeonid/procedural-character-engine.git
cd procedural-character-engine
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
python server.py
```

Open [the studio](http://127.0.0.1:8765/). The server binds to 127.0.0.1 only.
On Windows activate with `.venv\Scripts\activate`.

Select a JSON example or paste a new CharacterSpec, then build. The studio shows
skeleton, primitive volumes, connected mesh and textured surface. GLB download is
blocked when validation fails. A failed asset can still be inspected and its feedback
copied back to the agent.

Without an API key, ask an LLM in this chat to author JSON following the rules below.
The build button compiles JSON; it does not interpret the description field.
For an external LLM, set `OPENAI_API_KEY` on the server and optionally `OPENAI_MODEL`.
The external generation button returns a real provider response and then compiles it.
No fixture is substituted for a failed or unavailable LLM call. Keys never enter the browser.

## CLI and agent integration

```sh
character-engine examples/human.json --out exports/human
character-engine examples/animal.json --out exports/animal
character-engine examples/alien.json --out exports/alien
```

The output contains `character.glb`, `character.json` and `validation.json`. Textured
builds also include `basecolor.png` and `orm.png`. A failed build returns exit code 2
and withholds GLB export. Clay builds remove stale baked maps from the output directory.

- [Agent design rules and repair protocol](docs/AGENT_PROTOCOL.md)
- [Strict provider JSON Schema](docs/character.schema.json)
- Examples: [human](examples/human.json), [animal](examples/animal.json), [alien](examples/alien.json)

HTTP contract: `GET /api/character/rules`, `GET /api/character/examples`,
`POST /api/character/compile` with `{"spec": ...}`, `GET /api/character/job?id=...`,
then `GET /api/character/file?id=...&name=character.glb` on success.
Builds run on one worker and report stage progress. Only two active builds and eight
cached results are retained. The API accepts declarative JSON, never executable code.

## Human shape study

The default human uses ordered elliptical cross sections (`type: sections`) for the torso,
head and limbs, with independent width and depth at each anatomical landmark.
The field interpolates the profiles, unions their volumes and relaxes the welded surface
tangentially with projection back to the authored field. This is section-defined volume
construction, not stacked 2D images or hand-authored production retopology.

`settings.appearance: clay` skips UV/texture baking entirely and exports a neutral material.
The studio offers **Untextured form** and **Mesh** for inspecting geometry.
The 60-frame check clip shows neutral form at frame 0, elbows bent 105° at frame 16,
left knee 95° at frame 38 and right knee 95° at frame 50. It is a deformation test, not a walk cycle.
Collision checks include the half frames (119 poses). The tests also check actual joint angles,
torso width/depth, head-to-height ratio and local joint extent against collapse.

Joint-support bones are placed at the elbow/knee pivots and have explicit half-angle
rotation tracks. Local weights transition to these bones to retain joint shape.
They use standard linear skinning in the viewer and GLB; no viewer-only correction is applied.

## Implemented pipeline

1. **Skeleton:** explicit stable IDs, hierarchy, rest offsets, degree limits and animation keys.
2. **Volumes:** capsules, ellipsoids, spheres and tapered convex lofts bind to bone edges.
3. **Low-poly surface:** a deterministic implicit union is polygonized with marching tetrahedra.
   The compiler checks closed manifold topology, connected components and the triangle budget.
4. **Skinning:** up to four normalized local joint influences per vertex, with inverse bind matrices.
5. **Motion validation:** the actual skinned triangles are tested for self-intersection and floor penetration.
   Errors include frame, triangles, bones and repair paths. Static relative geometry is reused safely.
6. **Texture baking:** non-overlapping per-face UV atlas, procedural base color / bone-local paint and
   geometric ambient occlusion, roughness and metallic maps. No image generation is used.
7. **Game export:** one textured skinned mesh, the joint graph and sampled skeletal animation in GLB.

The three included exports have been checked with the official Khronos glTF Validator.
This verifies file conformance; it is not an art-quality assessment or a test of every game engine.

## Scope and practical limits

This is the first end-to-end implementation, not art parity with a production game.
The visual target is readable stylized low-poly characters with matte materials and clear silhouettes.
The surface currently has uniform implicit topology rather than anatomy-aware production retopology.
Large bends can still require changes to volumes, joint placement or weights; the checks report them.

Validation is sampled, not continuous collision detection. See the report's checked/expected poses.
Physics, support forces and dynamic balance are not simulated. Finer `settings.voxel` resolves thin
features but increases mesh size and validation time. Per-face UV charts reduce authoring work but
use texture space less efficiently than manually packed charts. Limits are described in the agent rules.

## Tests

```sh
python -m unittest discover -s tests -v
```

Tests cover hierarchy/reference failures, arbitrary joint IDs and anatomy, deterministic topology,
closed surfaces, four-joint weights, bind pose, texture/UV output, triangle intersections, GLB structure,
HTTP build jobs, and blocking export on errors. The earlier animation laboratory and its tests remain
available at `/lab.html?model=human.v1` for the previous skeleton/primitive experiments.

## Source layout

- `engine/character/`: generic CharacterSpec validation, field surface generation, skinning,
  deformed-mesh checks, UV/texture baking, GLB export, CLI and job API.
- `static/studio.js`, `static/character-view.js`: studio and skinned WebGL viewer.
- `examples/`: editable complete character specifications.
- `engine/core.py`, `templates/`, `generated/`, `static/lab.html`: earlier animation laboratory.

## License

[MIT](LICENSE). The procedural example specifications and generated demo assets are original to this project.
