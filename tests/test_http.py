import json,threading,unittest,urllib.request,urllib.error
from http.server import ThreadingHTTPServer
from server import Handler
class HttpTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.server=ThreadingHTTPServer(('127.0.0.1',0),Handler);cls.url='http://127.0.0.1:'+str(cls.server.server_port);cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start()
 @classmethod
 def tearDownClass(cls):cls.server.shutdown();cls.server.server_close();cls.thread.join()
 def test_roundtrip(self):
  with urllib.request.urlopen(self.url+'/api/fixture') as r:d=json.load(r)
  self.assertEqual(d['source'],'fixture');self.assertEqual(len(d['frames']),60)
  req=urllib.request.Request(self.url+'/api/compile',json.dumps(d['animation']).encode(),{'Content-Type':'application/json'})
  with urllib.request.urlopen(req) as r:self.assertEqual(json.load(r)['frames'],d['frames'])
  with urllib.request.urlopen(self.url) as r:self.assertIn('Character Engine',r.read().decode())
 def test_bad_json_origin(self):
  for body,headers,code in [(b'{',{},400),(b'{}',{'Origin':'https://untrusted.invalid'},403)]:
   with self.assertRaises(urllib.error.HTTPError) as e:urllib.request.urlopen(urllib.request.Request(self.url+'/api/compile',body,headers))
   self.assertEqual(e.exception.code,code)

 def test_model_catalog_and_saved_clips(self):
  with urllib.request.urlopen(self.url+'/api/models') as r:models=json.load(r)['models']
  self.assertEqual({m['id'] for m in models},{'dachshund.v1','cat.v1','human.v1'})
  for id in ['cat.v1','human.v1']:
   with urllib.request.urlopen(self.url+'/api/animation?skeleton_id='+id) as r:d=json.load(r)
   self.assertEqual(d['animation']['skeleton_id'],id);self.assertEqual(d['skeleton']['id'],id);self.assertTrue(d['safety']['valid'])
  with self.assertRaises(urllib.error.HTTPError) as e:urllib.request.urlopen(self.url+'/api/animation?skeleton_id=unknown')
  self.assertEqual(e.exception.code,400);e.exception.close()

 def test_complex_scene_catalog_and_selection(self):
  with urllib.request.urlopen(self.url+'/api/models') as r:models=json.load(r)['models']
  human=next(m for m in models if m['id']=='human.v1');self.assertEqual({c['id'] for c in human['clips']},{'basic','combo','dance'})
  for clip in ['combo','dance']:
   with urllib.request.urlopen(self.url+'/api/animation?skeleton_id=human.v1&clip='+clip) as r:d=json.load(r)
   self.assertEqual(d['clip'],clip);self.assertTrue(d['safety']['valid'])
  for model,clip in [('human.v1','unknown'),('cat.v1','combo')]:
   with self.assertRaises(urllib.error.HTTPError) as e:urllib.request.urlopen(self.url+'/api/animation?skeleton_id='+model+'&clip='+clip)
   self.assertEqual(e.exception.code,400);e.exception.close()
