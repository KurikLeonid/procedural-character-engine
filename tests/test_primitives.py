import copy,json,math,unittest
from pathlib import Path
from engine.core import SKELETONS,compile_animation,pose,apply
from engine.primitives import validate_primitives
ROOT=Path(__file__).resolve().parents[1]
class PrimitiveTests(unittest.TestCase):
 def test_bindings_and_envelopes(self):
  human=SKELETONS['human.v1'];self.assertEqual(validate_primitives(human),[])
  self.assertGreaterEqual(len(human['primitives']),20)
  self.assertEqual({p['type'] for p in human['primitives']},{'ellipsoid','capsule','loft'})
  self.assertEqual(len({p['id'] for p in human['primitives']}),len(human['primitives']))
  for p in human['primitives']:self.assertIn(p['edge'],{e['id'] for e in human['edges']})
 def test_invalid_size_binding_and_budget_rejected(self):
  mutations=[lambda p:p.update(edge='edge.missing'),lambda p:p.update(radii=[1,1,1]),lambda p:p.update(radii=[float('nan'),.1,.1]),lambda p:p.update(center_fraction=2)]
  for mutation in mutations:
   s=copy.deepcopy(SKELETONS['human.v1']);mutation(s['primitives'][0]);self.assertTrue(validate_primitives(s))
  s=copy.deepcopy(SKELETONS['human.v1']);s['primitives'].append(copy.deepcopy(s['primitives'][0]));self.assertTrue(validate_primitives(s))
 def test_world_orientation_and_skeleton_motion_unchanged(self):
  d=json.loads((ROOT/'generated/human/combo/animation.json').read_text());r=compile_animation(d)
  for f in [0,10,18,34,50,59]:
   self.assertEqual(r['frames'][f],pose(d,f))
   for e in r['skeleton']['edges']:
    offset=next(b['offset'] for b in r['skeleton']['bones'] if b['id']==e['end'])
    predicted=apply(r['rotations'][f][e['start']],offset)
    actual=[b-a for a,b in zip(r['frames'][f][e['start']],r['frames'][f][e['end']])]
    for a,b in zip(predicted,actual):self.assertAlmostEqual(a,b,places=10)
 def test_all_human_scenes_with_real_primitive_radii(self):
  for suffix in ['', '/combo','/dance']:
   d=json.loads((ROOT/('generated/human'+suffix)/'animation.json').read_text());r=compile_animation(d)
   self.assertTrue(r['safety']['valid'],r['safety']['violations'][:3]);self.assertEqual(len(r['rotations']),60)
