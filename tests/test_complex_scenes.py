import json,math,unittest
from pathlib import Path
from engine.core import compile_animation,pose,sample
ROOT=Path(__file__).resolve().parents[1]/'generated/human'
class ComplexSceneTests(unittest.TestCase):
 def test_both_scenes_pass_joint_and_volume_constraints(self):
  for slug in ['combo','dance']:
   d=json.loads((ROOT/slug/'animation.json').read_text());r=compile_animation(d)
   self.assertEqual(r['errors'],[]);self.assertEqual(len(r['frames']),60);self.assertTrue(r['safety']['valid'],r['safety']['violations'][:3]);self.assertEqual(r['safety']['checked_poses'],237)
 def test_jump_has_tuck_turn_and_landing(self):
  d=json.loads((ROOT/'combo/animation.json').read_text());tracks={(t['bone'],t['channel']):t for t in d['tracks']}
  self.assertGreater(sample(tracks['bone.leg.L.knee','rotation'],34)[0],80)
  self.assertLess(sample(tracks['bone.leg.L.knee','rotation'],38)[0],50)
  self.assertGreater(min(pose(d,34)[b][1] for b in ['bone.leg.L.heel','bone.leg.R.heel']),.8)
  self.assertLess(pose(d,46)['bone.leg.L.heel'][1],.12)
  self.assertEqual(sample(tracks['bone.root','rotation'],42)[1],360)
 def test_balance_has_one_support_and_separate_arm_motion(self):
  d=json.loads((ROOT/'dance/animation.json').read_text());p=pose(d,36);q=pose(d,42)
  self.assertGreater(p['bone.leg.R.heel'][1]-p['bone.leg.L.heel'][1],.2)
  self.assertLess(math.dist(p['bone.leg.L.toe'],q['bone.leg.L.toe']),1e-8)
  self.assertNotEqual(p['bone.arm.L.hand'],q['bone.arm.L.hand'])
