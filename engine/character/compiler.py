import base64,hashlib,json,time
import numpy as np
from .spec import validate_spec,issue,transforms
from .geometry import build_mesh,audit_mesh,skin
from .checks import audit_animation
from .textures import bake
from .gltf import pack_glb


def compile_character(spec,progress=None):
    started=time.perf_counter();stages=[]
    def stage(id,fn):
        if progress:progress(id,0)
        t=time.perf_counter();result=fn();stages.append(dict(id=id,status='complete',milliseconds=round((time.perf_counter()-t)*1000,1)))
        if progress:progress(id,1)
        return result
    issues=stage('skeleton',lambda:validate_spec(spec))
    if issues:
        stages[-1]['status']='failed'
        return dict(ok=False,issues=issues,stages=stages),{}
    try:
        mesh=stage('surface',lambda:build_mesh(spec));issues+=audit_mesh(mesh,spec)
        stages[-1]['triangles']=len(mesh['faces']);stages[-1]['vertices']=len(mesh['vertices'])
        if issues:
            stages[-1]['status']='failed'
            return dict(ok=False,issues=issues,stages=stages),{}
        collision_errors,_,coverage=stage('validation',lambda:audit_animation(mesh,spec,progress));issues+=collision_errors
        if collision_errors:stages[-1]['status']='failed'
        textures=stage('textures',lambda:bake(mesh,spec)) if spec['settings'].get('appearance','textured')!='clay' else None
        glb,flat=stage('export',lambda:pack_glb(mesh,spec,textures))
        bind=mesh['field'].P;matrices=[];positions=[]
        for f in range(spec['animation']['frame_count']):
            P,R=transforms(spec,f);m=np.repeat(np.eye(4)[None,:,:],len(P),axis=0);m[:,:3,:3]=R;m[:,:3,3]=P-np.einsum('nij,nj->ni',R,bind);matrices.append(m.transpose(0,2,1).reshape(-1,16).round(7).tolist());positions.append(P.round(7).tolist())
        def arr(value):return value.astype(float).round(7).tolist()
        id=hashlib.sha256(json.dumps(spec,sort_keys=True,separators=(',',':')).encode()).hexdigest()[:20]
        ok=not issues
        if not ok:stages[-1]['status']='blocked_by_validation'
        asset=dict(id=id,name=spec['name'],geometry={k:arr(v) if k!='joints' else v.astype(int).tolist() for k,v in flat.items()},texture=(dict(basecolor='data:image/png;base64,'+base64.b64encode(textures['basecolor']).decode(),orm='data:image/png;base64,'+base64.b64encode(textures['orm']).decode(),size=textures['size']) if textures else None),bone_matrices=matrices,joint_positions=positions,bones=spec['bones'],primitives=spec['primitives'],animation=spec['animation'],bounds=dict(min=mesh['vertices'].min(0).tolist(),max=mesh['vertices'].max(0).tolist()))
        report=dict(ok=ok,asset_id=id,issues=issues,stages=stages,validation=coverage,stats=dict(triangles=len(mesh['faces']),vertices=len(mesh['vertices']),joints=len(spec['bones']),textures=textures['size'] if textures else 0,milliseconds=round((time.perf_counter()-started)*1000,1)),asset=asset)
        files={'character.glb':glb,'character.json':json.dumps(spec,ensure_ascii=False,indent=2).encode(),'validation.json':json.dumps({k:v for k,v in report.items() if k!='asset'},ensure_ascii=False,indent=2).encode()}
        if textures:files.update({'basecolor.png':textures['basecolor'],'orm.png':textures['orm']})
        if not ok:files.pop('character.glb',None)
        return report,files
    except (ValueError,MemoryError,FloatingPointError) as e:
        return dict(ok=False,issues=[issue('COMPILE_ERROR','settings',str(e))],stages=stages),{}
