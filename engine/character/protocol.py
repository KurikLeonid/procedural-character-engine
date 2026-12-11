"""Agent-facing declarative contract; no species-specific code paths."""
from ..llm import obj,array

VEC=array(dict(type='number'),minItems=3,maxItems=3)
STR=dict(type='string')
BONE=obj(dict(id=STR,parent=dict(anyOf=[STR,dict(type='null')]),offset=VEC,limits=array(array(dict(type='number'),minItems=2,maxItems=2),minItems=3,maxItems=3)))
def primitive(kind,extra):return obj(dict(id=STR,type=dict(type='string',enum=[kind]),edge=STR,layer=dict(type='string',enum=['layer.primitives']),color=VEC,offset_local=VEC,**extra))
PRIMITIVE=dict(anyOf=[primitive('capsule',dict(radius=dict(type='number'))),primitive('sphere',dict(radius=dict(type='number'),center_fraction=dict(type='number'))),primitive('ellipsoid',dict(radii=VEC,center_fraction=dict(type='number'))),primitive('loft',dict(rings=array(VEC,minItems=2,maxItems=2))),primitive('sections',dict(rings=array(VEC,minItems=2,maxItems=24)))])
SCHEMA=obj(dict(version=dict(type='string',enum=['character.v1']),id=STR,name=STR,description=STR,design_notes=STR,
 joint_supports=array(obj(dict(bone=STR,radius=dict(type='number'),influences=array(STR,minItems=1,maxItems=4))),maxItems=16),
 bones=array(BONE,minItems=1,maxItems=48),primitives=array(PRIMITIVE,minItems=1,maxItems=96),
 animation=obj(dict(name=STR,fps=dict(type='integer'),duration=dict(type='number'),frame_count=dict(type='integer'),
 tracks=array(obj(dict(bone=STR,channel=dict(type='string',enum=['rotation','translation']),interpolation=dict(type='string',enum=['linear','smoothstep']),keys=array(obj(dict(frame=dict(type='integer'),value=VEC)),minItems=2,maxItems=241))),maxItems=96),
 actions=array(obj(dict(label=STR,start=dict(type='integer'),end=dict(type='integer')))))),
 settings=obj(dict(appearance=dict(type='string',enum=['textured','clay']),surface_relaxation=dict(type='integer'),voxel=dict(type='number'),blend=dict(type='number'),texture_size=dict(type='integer'),max_triangles=dict(type='integer'),validation_substeps=dict(type='integer'),roughness=dict(type='number'))),
 paint=array(obj(dict(id=STR,bone=STR,center=VEC,radii=VEC,color=VEC)),maxItems=64)))

RULES='''You are the character and anatomical motion designer for a deterministic game-asset compiler.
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
'''
