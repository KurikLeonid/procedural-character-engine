import json,unittest
from pathlib import Path
from engine.core import SKELETONS,compile_animation
from engine.primitives import validate_primitives,shapes_overlap,shape_support
ROOT=Path(__file__).resolve().parents[1]
I=[[1,0,0],[0,1,0],[0,0,1]]
def sphere(center,r):return dict(type='sphere',center=center,radii=[r,r,r],rotation=I)
class CharacterShapeTests(unittest.TestCase):
 def test_all_models_have_explicit_recognizable_parts(self):
  for id,s in SKELETONS.items():
   self.assertEqual(validate_primitives(s),[])
   self.assertTrue(s['primitives']);self.assertEqual(len(s['primitives']),len({p['id'] for p in s['primitives']}))
   ids={p['id'] for p in s['primitives']}
   if id=='human.v1':
    self.assertTrue({'primitive.chest','primitive.pelvis','primitive.head','primitive.hand.L','primitive.foot.R'}<=ids)
   else:self.assertTrue({'primitive.skull','primitive.muzzle','primitive.ear.L','primitive.paw.front.L','primitive.tail.tip'}<=ids)
 def test_spheres_match_analytic_overlap(self):
  for radius in [.1,.5,1]:
   for ratio in [.1,.8,1.8,2.2,3]:
    a=sphere([0,0,0],radius);b=sphere([ratio*radius,0,0],radius)
    self.assertEqual(shapes_overlap(a,b,padding=0),ratio<2,(radius,ratio))
    self.assertEqual(shapes_overlap(b,a,padding=0),ratio<2)
 def test_real_shapes_reject_false_capsule_overlap(self):
  a=dict(type='ellipsoid',center=[0,0,0],radii=[.2,1,.05],rotation=I)
  far=dict(type='capsule',center=[0,0,.2],a=[0,-.4,.2],b=[0,.4,.2],radius=.02)
  near=dict(type='capsule',center=[0,0,.04],a=[0,-.4,.04],b=[0,.4,.04],radius=.02)
  self.assertFalse(shapes_overlap(a,far,padding=0));self.assertTrue(shapes_overlap(a,near,padding=0))
 def test_convex_lofts_and_layer_margin(self):
  verts=[[x,y,z] for x in [-.5,.5] for y in [-.5,.5] for z in [-.5,.5]]
  a=dict(type='loft',center=[0,0,0],vertices=verts)
  for shift,expected in [(.8,True),(1.2,False)]:
   b=dict(type='loft',center=[shift,0,0],vertices=[[x+shift,y,z] for x,y,z in verts]);self.assertEqual(shapes_overlap(a,b,padding=0),expected)
  self.assertFalse(shapes_overlap(sphere([0,0,0],.1),sphere([.21,0,0],.1),padding=0))
  self.assertTrue(shapes_overlap(sphere([0,0,0],.1),sphere([.21,0,0],.1),padding=.01))
 def test_all_saved_character_scenes_pass_volume_checks(self):
  for path in ['generated','generated/cat','generated/human','generated/human/combo','generated/human/dance']:
   d=json.loads((ROOT/path/'animation.json').read_text());r=compile_animation(d)
   self.assertTrue(r['safety']['valid'],(path,r['safety']['violations'][:3]));self.assertEqual(len(r['rotations']),60)
