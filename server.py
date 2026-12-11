"""Local-only HTTP lab. Python standard library, no installation required."""
import argparse
import json
import os
from pathlib import Path
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from urllib.error import HTTPError, URLError
from engine import compile_animation
from engine.core import SKELETONS
from urllib.parse import urlsplit,parse_qs
from engine.llm import generate

ROOT=Path(__file__).resolve().parent
CLIPS={
 'dachshund.v1':{'basic':('Dachshund: original scene',ROOT/'generated')},
 'cat.v1':{'basic':('Cat: jumps and flip',ROOT/'generated/cat')},
 'human.v1':{'basic':('Arm gestures, turn and crouch',ROOT/'generated/human'),
             'combo':('Lunge, turn and jump',ROOT/'generated/human/combo'),
             'dance':('Dance and balance',ROOT/'generated/human/dance')}
}
class Handler(SimpleHTTPRequestHandler):
    def __init__(self,*a,**kw): super().__init__(*a,directory=str(ROOT/'static'),**kw)
    def send_json(self,data,status=200):
        body=json.dumps(data,ensure_ascii=False,allow_nan=False).encode()
        self.send_response(status); self.send_header('Content-Type','application/json; charset=utf-8'); self.send_header('Content-Length',str(len(body))); self.send_header('Cache-Control','no-store'); self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        parsed=urlsplit(self.path);path=parsed.path
        if path.startswith('/api/character/'):
            from engine.character import web
            try:
                if path=='/api/character/rules':return self.send_json(dict(rules=web.RULES,schema=web.SCHEMA))
                if path=='/api/character/examples':return self.send_json(dict(examples=web.examples()))
                if path=='/api/character/example':return self.send_json(dict(spec=web.load_example(parse_qs(parsed.query).get('id',['human'])[0])))
                if path=='/api/character/job':return self.send_json(web.state(parse_qs(parsed.query).get('id',[''])[0]))
                if path=='/api/character/file':
                    query=parse_qs(parsed.query);name=query.get('name',['character.glb'])[0];data=web.file(query.get('id',[''])[0],name)
                    mime='model/gltf-binary' if name.endswith('.glb') else 'image/png' if name.endswith('.png') else 'application/json'
                    self.send_response(200);self.send_header('Content-Type',mime);self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store');self.send_header('Content-Disposition','attachment; filename="'+name+'"');self.end_headers();self.wfile.write(data);return
            except ValueError as e:return self.send_json(dict(error=str(e)),400)
        if path=='/' and 'model' in parse_qs(parsed.query):
            self.path='/lab.html';return super().do_GET()
        if path=='/api/status': return self.send_json(dict(llm_available=bool(os.environ.get('OPENAI_API_KEY'))))
        if path=='/api/models':
            return self.send_json(dict(models=[dict(id=id,name=s['name'],bone_count=len(s['bones']),clips=[dict(id=clip,name=label) for clip,(label,folder) in CLIPS[id].items()]) for id,s in SKELETONS.items()]))
        if path=='/api/animation':
            id=parse_qs(parsed.query).get('skeleton_id',['dachshund.v1'])[0]
            if id not in CLIPS:return self.send_json(dict(errors=[dict(path='skeleton_id',message='Unknown model')]),400)
            clip=parse_qs(parsed.query).get('clip',['basic'])[0]
            if clip not in CLIPS[id]:return self.send_json(dict(errors=[dict(path='clip',message='Unknown clip for this model')]),400)
            folder=CLIPS[id][clip][1]
            data=json.loads((folder/'animation.json').read_text())
            plan=json.loads((folder/'motion-plan.json').read_text())
            return self.send_json(dict(animation=data,clip=clip,camera=plan.get('camera',dict(yaw=0,pitch=.28)),scenario=plan['scenario'],source='assistant_llm',provider=dict(model='LLM authored in chat',motion_plan=plan),**compile_animation(data)))
        if path=='/api/fixture':
            data=json.loads((ROOT/'fixtures/dachshund.animation.json').read_text())
            return self.send_json(dict(animation=data,scenario=(ROOT/'fixtures/scenario.txt').read_text().strip(),source='fixture',**compile_animation(data)))
        return super().do_GET()
    def do_POST(self):
        # Restrict browser requests to the same local origin; never expose server key.
        if self.headers.get('Origin') and self.headers['Origin']!='http://'+self.headers.get('Host',''):
            return self.send_json(dict(errors=[dict(path='$',message='Invalid Origin')]),403)
        try:
            size=int(self.headers.get('Content-Length',0))
            if not 0<size<=1000000: raise ValueError('Request body must be 1–1000000 bytes')
            body=json.loads(self.rfile.read(size))
            if not isinstance(body,dict):raise ValueError('Expected a JSON object.')
            if self.path=='/api/character/compile':
                from engine.character import web
                return self.send_json(dict(job_id=web.start(body.get('spec'))))
            if self.path=='/api/character/generate':
                import os
                from engine.character.protocol import SCHEMA,RULES
                from engine.llm import request_json
                prompt=body.get('prompt')
                if not isinstance(prompt,str) or not 1<=len(prompt.strip())<=6000:raise ValueError('Description must be 1–6000 characters.')
                key=os.environ.get('OPENAI_API_KEY')
                if not key:raise ValueError('External LLM is not connected. Character JSON may be authored in this chat without an API.')
                spec,usage=request_json(key,RULES,prompt,SCHEMA,'character_spec')
                return self.send_json(dict(spec=spec,source='llm_api',provider=usage))
            if self.path=='/api/compile':
                return self.send_json(compile_animation(body))
            if self.path=='/api/generate':
                scenario=body.get('scenario') if isinstance(body,dict) else None
                if not isinstance(scenario,str) or not 1<=len(scenario.strip())<=4000: raise ValueError('Scenario must contain 1–4000 characters')
                data,meta=generate(scenario,body.get("skeleton_id","dachshund.v1"))
                return self.send_json(dict(animation=data,source='llm',provider=meta,**compile_animation(data)))
            self.send_json(dict(errors=[dict(path='$',message='Unknown API endpoint')]),404)
        except HTTPError as e: self.send_json(dict(errors=[dict(path='llm',message=f'Provider HTTP error {e.code}; check the model, key and limits.')]),502)
        except (ValueError,KeyError,TypeError,URLError,TimeoutError) as e: self.send_json(dict(errors=[dict(path='$',message=str(e))]),400)

if __name__=='__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('--port',type=int,default=8765); args=parser.parse_args()
    server=ThreadingHTTPServer(('127.0.0.1',args.port),Handler)
    print(f'Animation Lab: http://127.0.0.1:{args.port}',flush=True)
    try: server.serve_forever()
    except KeyboardInterrupt: server.server_close()
