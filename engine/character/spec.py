import math
import numpy as np
from ..core import rotation,sample


def issue(code,path,message,**context):
    return dict(severity='error',code=code,path=path,message=message,**context)


def finite_vector(v,n=3):
    return isinstance(v,list) and len(v)==n and all(type(x) in (int,float) and math.isfinite(x) for x in v)


def validate_spec(d):
    errors=[]
    if not isinstance(d,dict):return [issue('SPEC_TYPE','$','Expected a JSON object.')]
    for key in ['version','id','name','bones','primitives','animation','settings','paint']:
        if key not in d:errors.append(issue('REQUIRED',key,'Required field is missing.'))
    if errors:return errors
    if d['version']!='character.v1':errors.append(issue('VERSION','version','Expected character.v1.'))
    if not isinstance(d['id'],str) or not d['id'] or len(d['id'])>80:errors.append(issue('ID','id','Expected a non-empty ID, at most 80 characters.'))
    if not isinstance(d['name'],str) or not 1<=len(d['name'])<=100:errors.append(issue('NAME','name','Use a name with 1–100 characters.'))
    bones=d['bones'];prims=d['primitives'];seen=set();roots=[]
    if not isinstance(bones,list) or not 1<=len(bones)<=48:return errors+[issue('BONE_COUNT','bones','Use 1–48 bones.')]
    bone_map={}
    for i,b in enumerate(bones):
        p=f'bones[{i}]'
        if not isinstance(b,dict) or not isinstance(b.get('id'),str):errors.append(issue('BONE_ID',p,'Expected a bone object with a string ID.'));continue
        id=b['id'];parent=b.get('parent')
        if id in seen:errors.append(issue('DUPLICATE_ID',p+'.id','Bone IDs must be unique.',bone=id))
        if parent is None:roots.append(id)
        elif not isinstance(parent,str) or parent not in seen:errors.append(issue('HIERARCHY',p+'.parent','Parent must precede child; cycles and unknown parents are forbidden.',bone=id))
        seen.add(id);bone_map[id]=b
        if len(id)>80:errors.append(issue('BONE_ID',p+'.id','Bone ID exceeds 80 characters.'))
        if not finite_vector(b.get('offset')) or any(abs(x)>8 for x in b['offset']):errors.append(issue('OFFSET',p+'.offset','Use three finite meter values in [-8,8].'))
        limits=b.get('limits')
        if not isinstance(limits,list) or len(limits)!=3 or any(not finite_vector(a,2) or a[0]>a[1] for a in limits):errors.append(issue('LIMITS',p+'.limits','Provide XYZ angle intervals in degrees.'))
    if len(roots)!=1:errors.append(issue('ROOT','bones','Exactly one skeleton root is required.'))
    if errors:return errors
    if not isinstance(prims,list) or not 1<=len(prims)<=96:return errors+[issue('PRIMITIVE_COUNT','primitives','Use 1–96 volumes.')]
    edges={('edge.'+b['id'][5:] if b['id'].startswith('bone.') else 'edge.'+b['id']):b for b in bones if isinstance(b,dict) and b.get('parent')}
    pids=set()
    for i,p in enumerate(prims):
        path=f'primitives[{i}]'
        if not isinstance(p,dict):errors.append(issue('PRIMITIVE_TYPE',path,'Expected an object.'));continue
        if not isinstance(p.get('id'),str) or p['id'] in pids:errors.append(issue('DUPLICATE_ID',path+'.id','Primitive IDs must be unique.'))
        else:pids.add(p['id'])
        if not isinstance(p.get('edge'),str) or p['edge'] not in edges:errors.append(issue('BINDING',path+'.edge','Primitive must bind to an existing bone edge.'))
        kind=p.get('type')
        if kind not in ('capsule','sphere','ellipsoid','loft','sections'):errors.append(issue('SHAPE',path+'.type','Allowed: capsule, sphere, ellipsoid, loft, sections.'))
        if kind in ('capsule','sphere') and (type(p.get('radius')) not in (int,float) or not math.isfinite(p['radius']) or not .003<=p['radius']<=2):errors.append(issue('SIZE',path+'.radius','Radius must be 0.003–2 meters.'))
        if kind=='ellipsoid' and (not finite_vector(p.get('radii')) or any(not .003<=x<=2 for x in p['radii'])):errors.append(issue('SIZE',path+'.radii','Radii must be finite and positive, at most 2 meters.'))
        if kind in ('loft','sections'):
            if isinstance(p.get('edge'),str) and p['edge'] in edges and finite_vector(edges[p['edge']].get('offset')) and sum(x*x for x in edges[p['edge']]['offset'])<1e-12:errors.append(issue('ZERO_EDGE',path+'.edge','A loft needs a nonzero edge length.'))
            rings=p.get('rings')
            if not isinstance(rings,list) or not 2<=len(rings)<=24 or (kind=='loft' and len(rings)!=2) or not all(finite_vector(a) and -1<=a[0]<=2 and .003<=a[1]<=2 and .003<=a[2]<=2 for a in rings) or any(a[0]>=b[0] for a,b in zip(rings,rings[1:])):errors.append(issue('SECTIONS',path+'.rings','Use 2–24 strictly ordered sections [t, radius_x, radius_z]; loft uses exactly two.'))
        if not finite_vector(p.get('color')) or any(not 0<=x<=1 for x in p['color']):errors.append(issue('MATERIAL',path+'.color','Linear RGB values must be in [0,1].'))
        if kind in ('sphere','ellipsoid') and (type(p.get('center_fraction')) not in (int,float) or not math.isfinite(p['center_fraction']) or not -.5<=p['center_fraction']<=1.5):errors.append(issue('CENTER',path+'.center_fraction','Expected a finite position fraction in [-0.5,1.5].'))
        if 'offset_local' in p and not finite_vector(p['offset_local']):errors.append(issue('OFFSET',path+'.offset_local','Expected a finite local XYZ offset.'))
    supports=d.get('joint_supports',[])
    if not isinstance(supports,list) or len(supports)>16:errors.append(issue('JOINT_SUPPORT','joint_supports','Use at most 16 support joints.'))
    else:
        for i,s in enumerate(supports):
            if not isinstance(s,dict) or not isinstance(s.get('bone'),str) or s['bone'] not in bone_map or type(s.get('radius')) not in (int,float) or not math.isfinite(s['radius']) or not .01<=s['radius']<=.25 or not isinstance(s.get('influences'),list) or not 1<=len(s['influences'])<=4 or any(not isinstance(b,str) or b not in bone_map or b==s['bone'] for b in s['influences']):errors.append(issue('JOINT_SUPPORT',f'joint_supports[{i}]','Declare a support bone, radius and 1–4 source influence bones.'))
    settings=d['settings']
    if not isinstance(settings,dict):return errors+[issue('SETTINGS','settings','Expected an object.')]
    for key,lo,hi in [('voxel',.025,.15),('blend',.005,.12),('texture_size',256,2048),('max_triangles',500,20000)]:
        value=settings.get(key)
        if type(value) not in (int,float) or not math.isfinite(value) or not lo<=value<=hi:errors.append(issue('SETTING','settings.'+key,f'Expected {lo}–{hi}.'))
    if type(settings.get('roughness',.85)) not in (int,float) or not math.isfinite(settings.get('roughness',.85)) or not .1<=settings.get('roughness',.85)<=1:errors.append(issue('ROUGHNESS','settings.roughness','Use 0.1–1.'))
    if type(settings.get('validation_substeps',1))!=int or not 1<=settings.get('validation_substeps',1)<=4:errors.append(issue('SUBSTEPS','settings.validation_substeps','Use 1–4 validation samples per frame.'))
    if settings.get('texture_size') not in (256,512,1024,2048):errors.append(issue('TEXTURE_SIZE','settings.texture_size','Choose 256,512,1024 or 2048.'))
    if settings.get('appearance','textured') not in ('textured','clay'):errors.append(issue('APPEARANCE','settings.appearance','Use textured or clay.'))
    if type(settings.get('surface_relaxation',0))!=int or not 0<=settings.get('surface_relaxation',0)<=6:errors.append(issue('RELAXATION','settings.surface_relaxation','Use 0–6 tangential relaxation steps.'))
    anim=d['animation']
    if not isinstance(anim,dict):return errors+[issue('ANIMATION','animation','Expected an animation object.')]
    fps=anim.get('fps');duration=anim.get('duration');count=anim.get('frame_count')
    if type(fps)!=int or not 1<=fps<=60 or type(duration) not in (int,float) or not math.isfinite(duration) or not .1<=duration<=20 or type(count)!=int or count!=round(fps*duration) or not 2<=count<=240:errors.append(issue('TIMING','animation','Use 2–240 frames, fps 1–60, and frame_count = duration × fps.'))
    valid_count=count if type(count)==int else 0
    tracks=anim.get('tracks')
    if not isinstance(tracks,list) or len(tracks)>len(bones)*2:return errors+[issue('TRACKS','animation.tracks','Invalid track array.')]
    used=set()
    for i,t in enumerate(tracks):
        path=f'animation.tracks[{i}]'
        if not isinstance(t,dict) or not isinstance(t.get('bone'),str) or t['bone'] not in bone_map or t.get('channel') not in ('rotation','translation'):errors.append(issue('TRACK_REF',path,'Unknown bone or channel.'));continue
        bid=t['bone'];channel=t['channel'];key=(bid,channel)
        if key in used:errors.append(issue('TRACK_DUPLICATE',path,'A bone/channel may have only one track.'))
        used.add(key)
        if channel=='translation' and bid not in roots:errors.append(issue('ROOT_MOTION',path,'Only the root may translate.'))
        if t.get('interpolation') not in ('linear','smoothstep'):errors.append(issue('INTERPOLATION',path,'Use linear or smoothstep.'))
        keys=t.get('keys');previous=-1
        if not isinstance(keys,list) or not 2<=len(keys)<=241:errors.append(issue('KEYS',path+'.keys','Use 2–241 keys.'));continue
        for j,k in enumerate(keys):
            kp=f'{path}.keys[{j}]'
            if not isinstance(k,dict) or type(k.get('frame'))!=int or not previous<k['frame']<=valid_count or not finite_vector(k.get('value')):errors.append(issue('KEY',kp,'Keys must have increasing frame indices and finite XYZ values.'));continue
            previous=k['frame'];v=k['value']
            limits=bone_map[bid].get('limits') if channel=='rotation' else [[-8,8],[0,8],[-8,8]]
            if isinstance(limits,list) and len(limits)==3 and all(finite_vector(a,2) for a in limits) and any(not lo<=x<=hi for x,(lo,hi) in zip(v,limits)):errors.append(issue('JOINT_LIMIT',kp+'.value','Pose violates the declared limits.',bone=bid,frame=k['frame']))
    paint=d['paint']
    if not isinstance(paint,list) or len(paint)>64:errors.append(issue('PAINT','paint','Use at most 64 analytic paint marks.'))
    else:
        for i,p in enumerate(paint):
            if not isinstance(p,dict) or not isinstance(p.get('bone'),str) or p['bone'] not in bone_map or not finite_vector(p.get('center')) or not finite_vector(p.get('radii')) or any(x<=0 for x in p.get('radii',[])) or not finite_vector(p.get('color')):errors.append(issue('PAINT',f'paint[{i}]','Invalid bone-local paint region.'))
    return errors


def transforms(spec,frame=None):
    bones=spec['bones'];n=len(bones);index={b['id']:i for i,b in enumerate(bones)}
    R=np.zeros((n,3,3));P=np.zeros((n,3));channels={}
    if frame is not None:channels={(t['bone'],t['channel']):sample(t,frame) for t in spec['animation']['tracks']}
    for i,b in enumerate(bones):
        local=np.array(rotation(channels.get((b['id'],'rotation'),[0,0,0])),dtype=float)
        if b['parent'] is None:P[i]=np.asarray(b['offset'])+channels.get((b['id'],'translation'),[0,0,0]);R[i]=local
        else:
            parent=index[b['parent']];R[i]=R[parent]@local;P[i]=P[parent]+R[parent]@np.asarray(b['offset'])
    return P,R
