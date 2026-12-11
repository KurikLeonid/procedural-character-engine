import concurrent.futures,hashlib,json,threading,time
from pathlib import Path
from .compiler import compile_character
from .protocol import SCHEMA,RULES
from ..llm import request_json
from .spec import validate_spec

POOL=concurrent.futures.ThreadPoolExecutor(max_workers=1,thread_name_prefix='character-build')
JOBS={};LOCK=threading.Lock();ROOT=Path(__file__).resolve().parents[2]

def examples():
    return [dict(id=p.stem,name=json.loads(p.read_text())['name']) for p in sorted((ROOT/'examples').glob('*.json'))]

def load_example(id):
    if id not in {x['id'] for x in examples()}:raise ValueError('Unknown character example.')
    return json.loads((ROOT/'examples'/f'{id}.json').read_text())

def start(spec):
    key=hashlib.sha256(json.dumps(spec,sort_keys=True,separators=(',',':')).encode()).hexdigest()[:20]
    with LOCK:
        if key in JOBS:return key
        if sum(j['state']=='building' for j in JOBS.values())>=2:raise ValueError('Two builds are already active; wait for completion.')
        if len(JOBS)>=8:
            oldest=next((k for k,j in JOBS.items() if j['state']=='done'),None)
            if oldest:JOBS.pop(oldest)
        JOBS[key]=dict(state='building',progress=dict(stage='queued',fraction=0),result=None,files={})
    def run():
        def progress(stage,fraction):
            with LOCK:JOBS[key]['progress']=dict(stage=stage,fraction=round(fraction,3))
        try:report,files=compile_character(spec,progress)
        except Exception as e:report=dict(ok=False,issues=[dict(severity='error',code='BUILD_FAILED',path='$',message=str(e))],stages=[]);files={}
        with LOCK:JOBS[key].update(state='done',result=report,files=files)
    POOL.submit(run);return key

def state(key):
    with LOCK:
        if key not in JOBS:raise ValueError('Unknown build ID.')
        j=JOBS[key];return dict(state=j['state'],progress=j['progress'],result=j['result'])

def file(key,name):
    with LOCK:
        j=JOBS.get(key)
        if not j or name not in j['files']:raise ValueError('Asset file is not available.')
        if name=='character.glb' and not j['result']['ok']:raise ValueError('GLB export is blocked by validation errors.')
        return j['files'][name]
