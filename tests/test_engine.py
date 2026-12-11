import copy,json,math,unittest
from pathlib import Path
from unittest.mock import patch
from io import BytesIO
from engine.core import BONES,compile_animation,pose,sample,validate
from engine.llm import generate
D=json.loads((Path(__file__).resolve().parents[1]/'fixtures/dachshund.animation.json').read_text())
class EngineTests(unittest.TestCase):
 def test_fixture(self):
  r=compile_animation(D);self.assertEqual(r['errors'],[]);self.assertEqual(len(r['frames']),60);self.assertEqual(len(r['frames'][0]),40)
 def test_connected_unique_template(self):
  seen=set()
  for b in BONES:
   self.assertNotIn(b['id'],seen)
   if b['parent']:self.assertIn(b['parent'],seen)
   seen.add(b['id'])
 def test_rigid_lengths(self):
  for f in range(60):
   p=pose(D,f)
   for b in BONES:
    if b['parent']:self.assertAlmostEqual(math.dist(p[b['id']],p[b['parent']]),math.sqrt(sum(x*x for x in b['offset'])),places=10)
 def test_random_access_determinism(self):
  r=compile_animation(D)
  for f in [59,5,40,0,22]:self.assertEqual(pose(D,f),r['frames'][f])
  self.assertEqual(r,compile_animation(D))
 def test_exactly_three_jumps(self):
  ys=[pose(D,f)['bone.root'][1] for f in range(12,31)]
  self.assertEqual([i+12 for i in range(1,len(ys)-1) if ys[i]>ys[i-1] and ys[i]>ys[i+1]],[15,21,27])
  for f in [12,18,24,30]:self.assertEqual(pose(D,f)['bone.root'][1],0)
 def test_full_airborne_flip(self):
  t=next(t for t in D['tracks'] if t['bone']=='bone.root' and t['channel']=='rotation')
  self.assertEqual([sample(t,f)[2] for f in [30,33,36,39,42]],[0,90,180,270,360]);self.assertGreater(pose(D,36)['bone.root'][1],1)
 def test_look_and_wag(self):
  p=pose(D,48);self.assertGreater(p['bone.nose'][2]-p['bone.head'][2],.39)
  self.assertNotEqual(pose(D,50)['bone.tail.tip'],pose(D,52)['bone.tail.tip'])
 def test_hierarchy(self):
  d=copy.deepcopy(D);d['tracks']=[dict(bone='bone.root',channel='rotation',interpolation='linear',keys=[dict(frame=0,value=[0,0,90]),dict(frame=59,value=[0,0,90])])]
  p=pose(d,0);self.assertAlmostEqual(p['bone.pelvis'][0],-.6);self.assertAlmostEqual(p['bone.pelvis'][1],-.55)
 def test_interpolation(self):
  t=dict(keys=[dict(frame=0,value=[0,0,0]),dict(frame=4,value=[4,0,0])],interpolation='linear')
  self.assertEqual(sample(t,1),[1,0,0]);t['interpolation']='smoothstep';self.assertEqual(sample(t,1),[.625,0,0]);self.assertEqual(sample(t,60),[4,0,0])
 def test_validation(self):
  mutations=[lambda d:d.update(fps=24),lambda d:d['tracks'][0].update(bone='unknown'),lambda d:d['tracks'].append(d['tracks'][0]),lambda d:d['tracks'][0]['keys'][0].update(value=[0,float('nan'),0]),lambda d:d['tracks'][0]['keys'][0].update(frame=60),lambda d:d['tracks'][0]['keys'][1].update(frame=0),lambda d:d['tracks'][0]['keys'][0].update(value=[10,0,0]),lambda d:d['tracks'][2]['keys'][0].update(value=[0,-110,0]),lambda d:d['tracks'][0].update(bone='bone.head'),lambda d:d.update(actions=[None]),lambda d:d.update(duration=True)]
  for change in mutations:
   d=copy.deepcopy(D);change(d);self.assertTrue(validate(d));self.assertNotIn('frames',compile_animation(d))
  for d in [None,[],{},dict(D,tracks=None)]:self.assertTrue(validate(d))
 def test_no_key_no_fake_llm(self):
  with patch.dict('os.environ',{},clear=True):
   with self.assertRaisesRegex(ValueError,'OPENAI_API_KEY'):generate('jump')

 def test_llm_plans_anatomy_before_animation(self):
  plan=dict(anatomy=[dict(bone='bone.root',role='body trajectory',movement_constraints='scene bounds')],phases=[dict(label='motion',start=0,end=59,support_bones=[],active_bones=['bone.root'],body_mechanics='planned orientation',joint_mechanics='planned articulation',transition='settle')])
  def response(content):
   return BytesIO(json.dumps(dict(model='test',usage=dict(total_tokens=10),choices=[dict(finish_reason='stop',message=dict(content=json.dumps(content)))])).encode())
  with patch.dict('os.environ',{'OPENAI_API_KEY':'test-only'}),patch('urllib.request.urlopen',side_effect=[response(plan),response(D)]) as call:
   d,meta=generate('user scenario');self.assertEqual(d,D);self.assertEqual(meta['motion_plan'],plan);self.assertEqual(meta['usage']['total_tokens'],20)
   first,second=[json.loads(c.args[0].data) for c in call.call_args_list]
   self.assertEqual(first['response_format']['json_schema']['name'],'anatomical_motion_plan')
   self.assertEqual(first['messages'][1]['content'],'user scenario')
   self.assertEqual(json.loads(second['messages'][1]['content'])['anatomical_plan'],plan)
   self.assertTrue(second['response_format']['json_schema']['strict'])
 def test_action_names_and_types_never_change_motion(self):
  d=copy.deepcopy(D)
  for a in d['actions']:a['kind']='custom';a['label']='arbitrary metadata'
  self.assertEqual(compile_animation(d)['frames'],compile_animation(D)['frames'])
 def test_invalid_plan_prevents_animation_request(self):
  response=BytesIO(json.dumps(dict(model='test',choices=[dict(finish_reason='stop',message=dict(content='{"anatomy":[],"phases":[]}'))])).encode())
  with patch.dict('os.environ',{'OPENAI_API_KEY':'test-only'}),patch('urllib.request.urlopen',return_value=response) as call:
   with self.assertRaisesRegex(ValueError,'анатомию'):generate('anything')
   self.assertEqual(call.call_count,1)
