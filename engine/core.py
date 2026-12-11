"""Pure deterministic skeleton runtime. Units: meters; Y up; Euler XYZ degrees."""
import math


def bone(id, parent, offset, limits=None):
    return dict(id='bone.'+id, parent='bone.'+parent if parent else None,
                offset=offset, limits=limits or [[-180,180]]*3)

BONES = [bone('root',None,[0,0,0],[[-180,180],[-180,180],[-720,720]]),
 bone('pelvis','root',[-.55,.6,0]), bone('lumbar','pelvis',[.27,0,0],[[-15,15],[-20,20],[-25,25]]), bone('spine','lumbar',[.28,0,0]),
 bone('thorax','spine',[.3,0,0],[[-15,15],[-20,20],[-25,25]]), bone('chest','thorax',[.3,0,0]),
 bone('neck.base','chest',[.09,.065,0]), bone('neck','neck.base',[.09,.065,0]),
 bone('head','neck',[.19,.12,0],[[-35,35],[-100,100],[-45,45]]),
 bone('nose','head',[.4,-.02,0]),
 bone('ear.L','head',[0,0,.15]), bone('ear_tip.L','ear.L',[-.06,-.32,.03]),
 bone('ear.R','head',[0,0,-.15]), bone('ear_tip.R','ear.R',[-.06,-.32,-.03]),
 bone('tail.01','pelvis',[-.16,.08,0],[[-60,60],[-65,65],[-60,60]]),
 bone('tail.02','tail.01',[-.28,.13,0],[[-60,60],[-65,65],[-60,60]]),
 bone('tail.03','tail.02',[-.12,.07,0],[[-60,60],[-65,65],[-60,60]]),
 bone('tail.tip','tail.03',[-.12,.07,0])]
for end, parent in [('front','chest'),('back','pelvis')]:
    for side,z in [('L',.19),('R',-.19)]:
        name=f'{end}.{side}'
        if end=='front':
            BONES.append(bone(name+'.scapula',parent,[0,0,z],[[-15,15],[-15,15],[-30,30]]))
            parent_id=name+'.scapula'; upper_offset=[0,-.04,0]
        else: parent_id=parent; upper_offset=[0,-.04,z]
        BONES += [bone(name+'.upper',parent_id,upper_offset,[[-35,35],[-25,25],[-70,70]]),
                  bone(name+'.lower',name+'.upper',[0,-.25,0],[[-15,15],[-15,15],[-85,85]]),
                  bone(name+'.ankle',name+'.lower',[0,-.22,0],[[-20,20],[-20,20],[-65,65]]),
                  bone(name+'.paw',name+'.ankle',[.035,-.09,0],[[-20,20],[-20,20],[-60,60]]),
                  bone(name+'.toe',name+'.paw',[.08,0,0])]
BONE_MAP={b['id']:b for b in BONES}
from .safety import build_contract, check_animation
SKELETON=dict(id='dachshund.v1',units='meters',coordinates='Y_UP_RIGHT_HANDED',bones=BONES,**build_contract(BONES))
SKELETON['name']='Такса'
SKELETON['forward']='+X'
SKELETON['namespace']=SKELETON['id']
import json
from pathlib import Path
SKELETONS={SKELETON['id']:SKELETON}
for template_path in sorted((Path(__file__).resolve().parents[1]/'templates').glob('*.json')):
    template=json.loads(template_path.read_text())
    template['forward']='+Z' if template['id']=='human.v1' else '+X'
    template['namespace']=template['id']
    seen=set()
    for b in template['bones']:
        if b['id'] in seen or (b['parent'] and b['parent'] not in seen):raise ValueError('Invalid template hierarchy: '+template['id'])
        seen.add(b['id'])
    SKELETONS[template['id']]=dict(template,units='meters',coordinates='Y_UP_RIGHT_HANDED',**build_contract(template['bones'],template.get('primitive_radii')))
    from .primitives import validate_primitives
    primitive_errors=validate_primitives(SKELETONS[template['id']])
    if primitive_errors:raise ValueError('; '.join(primitive_errors))


SKELETON=SKELETONS['dachshund.v1']


def get_skeleton(id):
    if not isinstance(id,str) or id not in SKELETONS:raise ValueError('Неизвестный skeleton_id')
    return SKELETONS[id]



def number(x):
    return type(x) in (int,float) and math.isfinite(x)


def validate(data):
    errors=[]
    def err(path,message): errors.append(dict(path=path,message=message))
    if not isinstance(data,dict): return [dict(path='$',message='Ожидается объект JSON')]
    try:skeleton=get_skeleton(data.get('skeleton_id'))
    except ValueError:return [dict(path='skeleton_id',message='Неизвестная модель скелета')]
    bones=skeleton['bones'];bone_map={b['id']:b for b in bones}
    expected={'schema_version','skeleton_id','duration','fps','frame_count','actions','tracks'}
    if set(data)!=expected: err('$','Поля должны соответствовать Animation JSON v1')
    for key,value in [('schema_version','1.0'),('duration',5),('fps',12),('frame_count',60)]:
        if data.get(key)!=value or (key in ('duration','fps','frame_count') and not number(data.get(key))): err(key,f'Ожидается {value}')
    actions=data.get('actions')
    if not isinstance(actions,list) or not 1<=len(actions)<=64: err('actions','Нужно 1–64 действия')
    else:
        for i,a in enumerate(actions):
            if not isinstance(a,dict) or set(a) not in ({'label','start','end'},{'label','start','end','kind'}) or not isinstance(a.get('label'),str) or not a['label'] or len(a['label'])>100 or type(a.get('start'))!=int or type(a.get('end'))!=int or not 0<=a['start']<a['end']<=59:
                err(f'actions[{i}]','Нужны label и целые 0 ≤ start < end ≤ 59')
            elif a.get('kind','custom') not in ('custom','run','jump','flip','look','wag'): err(f'actions[{i}].kind','Неизвестное действие')
    tracks=data.get('tracks')
    if not isinstance(tracks,list) or not 1<=len(tracks)<=len(bones)*2:
        err('tracks','Некорректное количество дорожек'); return errors
    seen=set()
    for i,t in enumerate(tracks):
        p=f'tracks[{i}]'
        if not isinstance(t,dict) or set(t)!={'bone','channel','interpolation','keys'}: err(p,'Некорректные поля дорожки'); continue
        bid=t['bone']; channel=t['channel']
        if not isinstance(bid,str) or bid not in bone_map: err(p+'.bone','Неизвестный ID кости'); continue
        if channel not in ('rotation','translation'): err(p+'.channel','rotation или translation'); continue
        if channel=='translation' and bid!='bone.root': err(p,'Перемещать разрешено только root')
        ident=(bid,channel)
        if ident in seen: err(p,'Повторная дорожка')
        seen.add(ident)
        if t['interpolation'] not in ('linear','smoothstep'): err(p+'.interpolation','linear или smoothstep')
        keys=t['keys']
        if not isinstance(keys,list) or not 2<=len(keys)<=60: err(p+'.keys','Нужно 2–60 ключей'); continue
        previous=-1
        for j,k in enumerate(keys):
            kp=f'{p}.keys[{j}]'
            if not isinstance(k,dict) or set(k)!={'frame','value'}: err(kp,'Нужны frame и value'); continue
            f=k['frame']; v=k['value']
            if type(f)!=int or not previous<f<=59: err(kp+'.frame','Кадры должны строго возрастать в диапазоне 0…59')
            if type(f)==int: previous=f
            if not isinstance(v,list) or len(v)!=3 or not all(number(x) for x in v): err(kp+'.value','Ожидаются три конечных числа'); continue
            limits=bone_map[bid]['limits'] if channel=='rotation' else [[-5,5],[0,4],[-3,3]]
            if any(not lo<=x<=hi for x,(lo,hi) in zip(v,limits)): err(kp+'.value','Нарушено ограничение кости или сцены')
    return errors


def sample(track,frame):
    keys=track['keys']
    if frame<=keys[0]['frame']: return keys[0]['value'][:]
    for a,b in zip(keys,keys[1:]):
        if frame<=b['frame']:
            t=(frame-a['frame'])/(b['frame']-a['frame'])
            if track['interpolation']=='smoothstep': t=t*t*(3-2*t)
            return [x+(y-x)*t for x,y in zip(a['value'],b['value'])]
    return keys[-1]['value'][:]


def mul(a,b): return [[sum(a[i][k]*b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
def apply(m,v): return [sum(m[i][j]*v[j] for j in range(3)) for i in range(3)]
def rotation(v):
    x,y,z=map(math.radians,v); cx,sx=math.cos(x),math.sin(x); cy,sy=math.cos(y),math.sin(y); cz,sz=math.cos(z),math.sin(z)
    return mul(mul([[cz,-sz,0],[sz,cz,0],[0,0,1]],[[cy,0,sy],[0,1,0],[-sy,0,cy]]),[[1,0,0],[0,cx,-sx],[0,sx,cx]])


def pose_with_rotations(data,frame):
    """Random access: no previous-frame state; parent rotation transforms child offset."""
    channels={(t['bone'],t['channel']):sample(t,frame) for t in data['tracks']}
    world={}; matrices={}
    for b in get_skeleton(data['skeleton_id'])['bones']:
        id=b['id']; parent=b['parent']; local=rotation(channels.get((id,'rotation'),[0,0,0]))
        if parent:
            offset=apply(matrices[parent],b['offset'])
            world[id]=[a+c for a,c in zip(world[parent],offset)]
            matrices[id]=mul(matrices[parent],local)
        else:
            world[id]=channels.get((id,'translation'),[0,0,0]); matrices[id]=local
    return world,matrices


def pose(data,frame):
    return pose_with_rotations(data,frame)[0]


def compile_animation(data):
    errors=validate(data)
    if errors: return dict(errors=errors)
    skeleton=get_skeleton(data['skeleton_id'])
    sampled=[pose_with_rotations(data,f) for f in range(60)]
    return dict(errors=[],skeleton=skeleton,frames=[p for p,r in sampled],rotations=[r for p,r in sampled] if skeleton.get('primitives') else [],safety=check_animation(data,skeleton,pose,pose_with_rotations))
