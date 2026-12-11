import json,unittest
from pathlib import Path
from engine.core import compile_animation,pose,sample
G=json.loads((Path(__file__).resolve().parents[1]/'generated/animation.json').read_text())
class GeneratedAnimationTests(unittest.TestCase):
 def test_valid_and_above_floor(self):
  out=compile_animation(G);self.assertEqual(out['errors'],[]);self.assertEqual(len(out['frames']),60)
  for f,p in enumerate(out['frames']):
   for b,v in p.items():
    if b!='bone.root':self.assertGreaterEqual(v[1],-1e-8,(f,b))
 def test_takeoff_and_landing_support_order(self):
  for f in [11,15,17,21,23,27,43]:
   p=pose(G,f);self.assertGreater(p['bone.front.L.toe'][1],p['bone.back.L.toe'][1]+.15)
   self.assertLess(abs(p['bone.back.L.toe'][1]-.05),.01)
 def test_flip_has_limb_and_spine_articulation(self):
  by_id={t['bone']:t for t in G['tracks'] if t['channel']=='rotation'}
  for b in ['bone.front.L.upper','bone.front.L.lower','bone.back.L.upper','bone.back.L.lower','bone.lumbar','bone.neck']:
   self.assertNotEqual(sample(by_id[b],34),sample(by_id[b],40),b)
  self.assertEqual(sample(by_id['bone.root'],42)[2]-sample(by_id['bone.root'],28)[2],360)
 def test_three_jumps_and_camera_look(self):
  y=[pose(G,f)['bone.root'][1] for f in range(10,29)]
  self.assertEqual([i+10 for i in range(1,len(y)-1) if y[i]>y[i-1] and y[i]>y[i+1]],[13,19,25])
  p=pose(G,50);self.assertGreater(p['bone.nose'][2]-p['bone.head'][2],.39)

 def test_generated_safety_envelopes(self):
  safety=compile_animation(G)['safety']
  self.assertTrue(safety['valid'],safety['violations'][:3]);self.assertEqual(safety['checked_poses'],237)
