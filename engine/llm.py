"""Optional real provider adapter. Never substitutes a fixture for a provider result."""
import json
import os
import urllib.request
from .core import BONES, SKELETON, get_skeleton


def obj(properties):
    return dict(type='object',properties=properties,required=list(properties),additionalProperties=False)

def array(items,**kw): return dict(type='array',items=items,**kw)
SCHEMA=obj(dict(schema_version=dict(type='string',enum=['1.0']),skeleton_id=dict(type='string',enum=['dachshund.v1']),
 duration=dict(type='integer',enum=[5]),fps=dict(type='integer',enum=[12]),frame_count=dict(type='integer',enum=[60]),
 actions=array(obj(dict(label=dict(type='string'),kind=dict(type='string',enum=['custom','run','jump','flip','look','wag']),start=dict(type='integer',minimum=0,maximum=58),end=dict(type='integer',minimum=1,maximum=59))),minItems=1,maxItems=64),
 tracks=array(obj(dict(bone=dict(type='string',enum=[b['id'] for b in BONES]),channel=dict(type='string',enum=['translation','rotation']),
 interpolation=dict(type='string',enum=['linear','smoothstep']),keys=array(obj(dict(frame=dict(type='integer',minimum=0,maximum=59),value=array(dict(type='number'),minItems=3,maxItems=3))),minItems=2,maxItems=60))),minItems=1,maxItems=len(BONES)*2)))


PLAN_SCHEMA=obj(dict(
 anatomy=array(obj(dict(bone=dict(type='string',enum=[b['id'] for b in BONES]),
                         role=dict(type='string'),movement_constraints=dict(type='string'))),minItems=1,maxItems=len(BONES)),
 phases=array(obj(dict(label=dict(type='string'),start=dict(type='integer',minimum=0,maximum=58),
                       end=dict(type='integer',minimum=1,maximum=59),
                       support_bones=array(dict(type='string',enum=[b['id'] for b in BONES])),
                       active_bones=array(dict(type='string',enum=[b['id'] for b in BONES]),minItems=1),
                       body_mechanics=dict(type='string'),joint_mechanics=dict(type='string'),
                       transition=dict(type='string'))),minItems=1,maxItems=60)))

COORDINATES=(
 'Use only the selected skeleton template; no geometry or hierarchy changes. '
 'Y up, meters, forward axis declared by selected template, camera on +Z. '
 'Local Euler XYZ degrees composed Rz @ Ry @ Rx; angles are absolute from rest, not additive. '
 '60 frames at 12 FPS, 5 seconds, frame indices 0..59. '
 'Only root translates: X[-5,5], Y[0,4], Z[-3,3]. '
 'Each bone offset is transformed by its parent world rotation; bone local rotation affects descendants. '
 'Each rotation must respect supplied per-axis limits. '
)
ANATOMY_RULES=(
 'Apply anatomical reasoning to EVERY motion and EVERY transition throughout the complete scenario. '
 'Do not treat any action as rigid movement of the entire skeleton. '
 'Derive functional joint roles and permitted flexion directions from the template, its hierarchy and offsets. '
 'Plan support contacts, weight transfer, anticipation, propulsion, airborne posture, recovery and settling where applicable. '
 'Coordinate shoulder/scapula, forelimb elbow/wrist, hip, hindlimb knee/hock, paws, spinal chain and head. '
 'Account for body orientation and motion phase, including inverted postures, rather than applying the same limb pose everywhere. '
 'Specify what each supporting or moving limb does; preserve continuity across actions. '
 'Ear and tail follow-through must also be authored in the plan if needed; no physics runs later. '
 'Each edge has a capsule safety zone including reserved skin and detail layers; keep non-permitted pairs separated by their radii plus clearance and keep complete envelopes above the floor. Only explicitly listed joint unions may overlap. Reserve these volumes during ALL poses and transitions. '
 'These are general planning rules; choose concrete timing, poses and articulation from the user scenario yourself. '
)


def validate_plan(plan,skeleton=SKELETON):
    if not isinstance(plan,dict) or set(plan)!={'anatomy','phases'}:
        raise ValueError('Некорректный анатомический план LLM')
    known={b['id'] for b in skeleton['bones']}; described=set()
    if not isinstance(plan['anatomy'],list) or not isinstance(plan['phases'],list) or not plan['phases']:
        raise ValueError('LLM не описала анатомию или фазы движения')
    for a in plan['anatomy']:
        if not isinstance(a,dict) or a.get('bone') not in known or a['bone'] in described or not a.get('role') or not a.get('movement_constraints'):
            raise ValueError('Некорректные анатомические роли костей')
        described.add(a['bone'])
    previous=0
    for phase in plan['phases']:
        if not isinstance(phase,dict): raise ValueError('Некорректная фаза LLM')
        start,end=phase.get('start'),phase.get('end')
        if type(start)!=int or type(end)!=int or not 0<=start<end<=59 or start!=previous:
            raise ValueError('Фазы LLM должны непрерывно покрывать кадры 0…59')
        previous=end
        for key in ('label','body_mechanics','joint_mechanics','transition'):
            if not isinstance(phase.get(key),str) or not phase[key].strip(): raise ValueError('LLM не описала механику фазы')
        for key in ('support_bones','active_bones'):
            ids=phase.get(key)
            if not isinstance(ids,list) or any(not isinstance(b,str) or b not in known for b in ids): raise ValueError('Неизвестная кость в плане LLM')
        if not phase['active_bones'] or any(b not in described for b in phase['active_bones']+phase['support_bones']):
            raise ValueError('Для задействованных костей не описаны анатомические роли')
    if previous!=59: raise ValueError('Анатомический план LLM не покрывает конец сцены')


def request_json(key,system,user,schema,name):
    payload=dict(model=os.environ.get('OPENAI_MODEL','gpt-4.1-mini'),
      messages=[dict(role='system',content=system),dict(role='user',content=user)],
      response_format=dict(type='json_schema',json_schema=dict(name=name,strict=True,schema=schema)))
    req=urllib.request.Request('https://api.openai.com/v1/chat/completions',data=json.dumps(payload).encode(),
      headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=60) as res: result=json.load(res)
    choice=result['choices'][0]
    if choice.get('finish_reason')!='stop': raise ValueError('LLM не завершила ответ: '+str(choice.get('finish_reason')))
    message=choice['message']
    if message.get('refusal'): raise ValueError('LLM отклонила запрос: '+message['refusal'])
    return json.loads(message['content']),dict(model=result.get('model'),usage=result.get('usage'))


def schemas_for(skeleton):
    animation=json.loads(json.dumps(SCHEMA));plan=json.loads(json.dumps(PLAN_SCHEMA))
    ids=[b['id'] for b in skeleton['bones']]
    animation['properties']['skeleton_id']['enum']=[skeleton['id']]
    animation['properties']['tracks']['maxItems']=len(ids)*2
    animation['properties']['tracks']['items']['properties']['bone']['enum']=ids
    plan['properties']['anatomy']['maxItems']=len(ids)
    plan['properties']['anatomy']['items']['properties']['bone']['enum']=ids
    for field in ('active_bones','support_bones'):plan['properties']['phases']['items']['properties'][field]['items']['enum']=ids
    return animation,plan


def generate(scenario,skeleton_id='dachshund.v1'):
    key=os.environ.get('OPENAI_API_KEY')
    if not key: raise ValueError('Настоящий LLM недоступен: задайте OPENAI_API_KEY на сервере.')
    selected=get_skeleton(skeleton_id)
    animation_schema,plan_schema=schemas_for(selected)
    skeleton='Skeleton hierarchy, rest offsets, axis limits and safety zones: '+json.dumps(selected)
    plan,planning=request_json(key,
      COORDINATES+ANATOMY_RULES+
      'First produce an anatomical motion plan for the entire scenario. Describe roles and constraints for every bone you use. '
      'Return consecutive phases spanning frame 0 to frame 59, sharing boundary frames. '
      'For each phase state supports (empty while airborne), active bones, body mechanics, joint mechanics and transition. '+skeleton,
      scenario,plan_schema,'anatomical_motion_plan')
    validate_plan(plan,selected)
    animation,execution=request_json(key,
      COORDINATES+ANATOMY_RULES+
      'Translate the supplied anatomical plan into explicit Animation JSON key poses for ALL motions. '
      'Runtime only interpolates tracks and applies hierarchical transforms. '
      'Action kind and label are metadata only; they NEVER animate joints. There are NO hidden motion presets or procedural anatomical corrections. '
      'Author all required root, spine, scapula, limb, head, ear and tail keys yourself. '
      'Use enough coordinated keys to express every phase and maintain pose continuity between actions. '
      'Untracked joints stay at rest. Do not rely on the engine to bend limbs or fix contacts. '
      'Use unwrapped angles for full rotations, not shortest-arc interpolation. '
      'Check that rotated descendant offsets produce the intended supports in world space. '+skeleton,
      json.dumps(dict(scenario=scenario,anatomical_plan=plan),ensure_ascii=False),animation_schema,'animation')
    from .core import validate
    problems=validate(animation)
    if problems: raise ValueError('Animation JSON LLM не прошёл проверку: '+json.dumps(problems,ensure_ascii=False))
    total=sum((m.get('usage') or {}).get('total_tokens',0) for m in (planning,execution))
    return animation,dict(model=execution['model'],usage=dict(total_tokens=total),
                           motion_plan=plan,stages=dict(planning=planning,animation=execution))
