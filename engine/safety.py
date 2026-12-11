"""Geometric constraints only. Never changes authored joint poses."""
import math


def sub(a,b): return [x-y for x,y in zip(a,b)]
def dot(a,b): return sum(x*y for x,y in zip(a,b))
def clamp(v): return max(0.,min(1.,v))


def segment_distance(p,q,r,s):
    """Minimum 3D distance between finite segments, including degenerate ones."""
    u,v,w=sub(q,p),sub(s,r),sub(p,r)
    a,b,c,d,e=dot(u,u),dot(u,v),dot(v,v),dot(u,w),dot(v,w)
    if a<1e-16 and c<1e-16: return math.dist(p,r)
    if a<1e-16: x,y=0.,clamp(e/c)
    elif c<1e-16: x,y=clamp(-d/a),0.
    else:
        denom=a*c-b*b
        x=clamp((b*e-c*d)/denom) if denom>1e-16 else 0.
        y=(b*x+e)/c
        if y<0: y=0.;x=clamp(-d/a)
        elif y>1: y=1.;x=clamp((b-d)/a)
    return math.sqrt(sum((w[i]+x*u[i]-y*v[i])**2 for i in range(3)))


def build_contract(bones,primitive_radii=None):
    primitive_radii=primitive_radii or {}
    edges=[]
    for b in bones:
        if not b['parent'] or b['parent']=='bone.root': continue
        id=b['id'];radius=.03
        if any(k in id for k in ('lumbar','spine','thorax','chest')): radius=.065
        elif 'neck' in id: radius=.035
        elif id=='bone.head' or id=='bone.nose':radius=.05
        elif 'ear' in id:radius=.018
        elif 'tail' in id:radius=.018 if '01' in id else .012
        elif '.paw' in id or '.toe' in id:radius=.018
        skeleton_radius=radius
        radius=primitive_radii.get('edge.'+id[5:],radius)
        edges.append(dict(id='edge.'+id[5:],start=b['parent'],end=id,skeleton_radius=skeleton_radius,
                          radius=radius,safe_radius=radius+.012,clearance=.004))
    # Shared anatomical joints and short merged joint collars are explicit permitted unions.
    allowed=[]
    offsets={b['id']:math.sqrt(dot(b['offset'],b['offset'])) for b in bones}
    for i,a in enumerate(edges):
        for b in edges[i+1:]:
            if {a['start'],a['end']}&{b['start'],b['end']}: allowed.append([a['id'],b['id']]);continue
            # A very short anatomical connector merges its two joint collars.
            required=a['safe_radius']+b['safe_radius']+max(a['clearance'],b['clearance'])
            starts={a['start'],a['end']};ends={b['start'],b['end']}
            joined=False
            for e in edges:
                for start,end in [(e['start'],e['end']),(e['end'],e['start'])]:
                    if start not in starts:continue
                    if end in ends and offsets[e['end']]<required:joined=True
                    for other in edges:
                        if other['id']==e['id']:continue
                        if end==other['start']:target=other['end']
                        elif end==other['end']:target=other['start']
                        else:continue
                        if target in ends and offsets[e['end']]+offsets[other['end']]<required:joined=True
            if joined:allowed.append([a['id'],b['id']])

    return dict(edges=edges,safety_zones=[dict(id='zone.'+e['id'][5:],edge=e['id'],shape='capsule',layer_radii={'layer.skeleton':e['skeleton_radius'],'layer.primitives':e['radius'],'layer.skin':e['radius']+.008,'layer.detail':e['safe_radius']}) for e in edges],layers=[
        dict(id='layer.skeleton',parent=None,extra_radius=0),
        dict(id='layer.primitives',parent='layer.skeleton',extra_radius=None),
        dict(id='layer.skin',parent='layer.primitives',extra_radius=.008),
        dict(id='layer.detail',parent='layer.skin',extra_radius=.004)],
        safety=dict(allowed_joint_overlaps=allowed,substeps=4,floor_y=0,
                    note='Reserved capsule envelopes; future geometry must fit inside them or revalidate a larger contract.'))


def check_pose(points,edges,allowed,shapes=None):
    violations=[]
    for i,a in enumerate(edges):
        p,q=points[a['start']],points[a['end']];ra=a['safe_radius']
        penetration=ra-min(p[1],q[1])
        if shapes and a['id'] in shapes:
            from .primitives import shape_support
            for shape in shapes[a['id']]:
                penetration=.012-shape_support(shape,[0,-1,0])[1]
                if penetration>1e-7:violations.append(dict(code='floor',elements=[a['id'],'plane.floor'],primitives=[shape['id']],penetration=round(penetration,6)))
        elif penetration>1e-7:
            violations.append(dict(code='floor',elements=[a['id'],'plane.floor'],penetration=round(penetration,6)))
        for b in edges[i+1:]:
            if (a['id'],b['id']) in allowed: continue
            r,s=points[b['start']],points[b['end']]
            required=ra+b['safe_radius']+max(a['clearance'],b['clearance'])
            if any(max(p[k],q[k])+required<min(r[k],s[k]) or max(r[k],s[k])+required<min(p[k],q[k]) for k in range(3)):continue
            distance=segment_distance(p,q,r,s)
            if distance<required-1e-7:
                if shapes and a['id'] in shapes and b['id'] in shapes:
                    from .primitives import shapes_overlap
                    collisions=[(sa['id'],sb['id']) for sa in shapes[a['id']] for sb in shapes[b['id']] if shapes_overlap(sa,sb)]
                    if not collisions:continue
                violations.append(dict(code='capsule_overlap',elements=[a['id'],b['id']],penetration=round(required-distance,6)))
    return violations


def check_animation(data,skeleton,pose_fn,transform_fn=None):
    edges=skeleton['edges'];allowed={tuple(pair) for pair in skeleton['safety']['allowed_joint_overlaps']}
    steps=skeleton['safety']['substeps'];violations=[]
    for index in range(59*steps+1):
        frame=index/steps
        points=pose_fn(data,frame);shapes=None
        if skeleton.get('primitives') and transform_fn:
            from .primitives import world_shapes
            points,rotations=transform_fn(data,frame);shapes=world_shapes(skeleton,points,rotations)
        for v in check_pose(points,edges,allowed,shapes):
            violations.append(dict(frame=frame,**v))
    return dict(valid=not violations,checked_poses=59*steps+1,substeps=steps,violations=violations)


def validate_layer_vertices(points,edge,zone,layer,vertices):
    """Future layer vertices must stay inside their declared capsule budget."""
    radius=zone['layer_radii'][layer]
    a,b=points[edge['start']],points[edge['end']]
    return [i for i,v in enumerate(vertices) if not isinstance(v,(list,tuple)) or len(v)!=3 or any(type(x) not in (int,float) or not math.isfinite(x) for x in v) or segment_distance(a,b,v,v)>radius+1e-7]
