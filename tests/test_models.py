import copy,json,math,unittest,urllib.request,urllib.error
from pathlib import Path
from engine.core import SKELETONS,compile_animation,pose,validate
from engine.llm import schemas_for
ROOT=Path(__file__).resolve().parents[1]
class ModelTests(unittest.TestCase):
 def test_distinct_anatomies_and_ids(self):
  self.assertEqual(set(SKELETONS),{'dachshund.v1','cat.v1','human.v1'})
  cat=SKELETONS['cat.v1'];human=SKELETONS['human.v1']
  self.assertNotEqual(cat['bones'],SKELETONS['dachshund.v1']['bones'])
  self.assertNotEqual(len(cat['bones']),len(human['bones']))
  for id,s in SKELETONS.items():
   seen=set()
   for b in s['bones']:
    self.assertNotIn(b['id'],seen)
    if b['parent']:self.assertIn(b['parent'],seen)
    seen.add(b['id'])
   self.assertEqual(s['namespace'],id)
 def test_clips_use_own_skeleton_and_pass_safety(self):
  for slug in ['cat','human']:
   d=json.loads((ROOT/'generated'/slug/'animation.json').read_text());out=compile_animation(d)
   self.assertEqual(out['errors'],[]);self.assertTrue(out['safety']['valid'],out['safety']['violations'][:3])
   self.assertEqual(out['skeleton']['id'],slug+'.v1');self.assertEqual(len(out['frames']),60)
   for f in [0,13,34,47,59]:
    self.assertEqual(out['frames'][f],pose(d,f))
    for b in out['skeleton']['bones']:
     if b['parent']:self.assertAlmostEqual(math.dist(out['frames'][f][b['id']],out['frames'][f][b['parent']]),math.sqrt(sum(x*x for x in b['offset'])),places=9)
 def test_cross_anatomy_tracks_rejected(self):
  d=json.loads((ROOT/'generated/human/animation.json').read_text());d['skeleton_id']='cat.v1';self.assertTrue(validate(d))
  for id in ['missing',None,[]]:
   d['skeleton_id']=id;self.assertTrue(validate(d))
 def test_llm_contract_is_selected_model(self):
  schema,plan=schemas_for(SKELETONS['human.v1']);properties=schema['properties']
  self.assertEqual(properties['skeleton_id']['enum'],['human.v1'])
  self.assertIn('bone.arm.L.elbow',properties['tracks']['items']['properties']['bone']['enum'])
  self.assertNotIn('bone.tail.01',properties['tracks']['items']['properties']['bone']['enum'])
  self.assertEqual(plan['properties']['anatomy']['maxItems'],len(SKELETONS['human.v1']['bones']))
