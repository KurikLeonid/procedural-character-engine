import json,threading,time,unittest,urllib.request,urllib.error
from http.server import ThreadingHTTPServer
from server import Handler
from test_character_pipeline import capsule_spec
class CharacterHttpTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.server=ThreadingHTTPServer(('127.0.0.1',0),Handler);cls.url='http://127.0.0.1:'+str(cls.server.server_port);cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start()
 @classmethod
 def tearDownClass(cls):cls.server.shutdown();cls.server.server_close();cls.thread.join()
 def test_examples_rules_and_export(self):
  with urllib.request.urlopen(self.url+'/api/character/examples') as r:self.assertEqual({e['id'] for e in json.load(r)['examples']},{'human','animal','alien'})
  with urllib.request.urlopen(self.url+'/api/character/rules') as r:self.assertIn('bones',json.load(r)['schema']['properties'])
  req=urllib.request.Request(self.url+'/api/character/compile',json.dumps(dict(spec=capsule_spec())).encode(),{'Content-Type':'application/json'})
  with urllib.request.urlopen(req) as r:id=json.load(r)['job_id']
  deadline=time.monotonic()+15
  while time.monotonic()<deadline:
   with urllib.request.urlopen(self.url+'/api/character/job?id='+id) as r:job=json.load(r)
   if job['state']=='done':break
   time.sleep(.03)
  self.assertEqual(job['state'],'done');self.assertTrue(job['result']['ok'],job['result']['issues'])
  with urllib.request.urlopen(self.url+'/api/character/file?id='+id+'&name=character.glb') as r:self.assertEqual(r.read(4),b'glTF')
 def test_failed_validation_cannot_export(self):
  d=capsule_spec();d['bones'][1]['parent']='missing';req=urllib.request.Request(self.url+'/api/character/compile',json.dumps(dict(spec=d)).encode(),{'Content-Type':'application/json'})
  with urllib.request.urlopen(req) as r:id=json.load(r)['job_id']
  for _ in range(50):
   with urllib.request.urlopen(self.url+'/api/character/job?id='+id) as r:job=json.load(r)
   if job['state']=='done':break
   time.sleep(.02)
  self.assertFalse(job['result']['ok'])
  with self.assertRaises(urllib.error.HTTPError) as e:urllib.request.urlopen(self.url+'/api/character/file?id='+id+'&name=character.glb')
  self.assertEqual(e.exception.code,400);e.exception.close()
