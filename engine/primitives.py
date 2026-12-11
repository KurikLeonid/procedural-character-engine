"""L1 primitive binding and envelope validation. No motion generation."""
import math
from .safety import segment_distance


def validate_primitives(skeleton):
    edges={e['id']:e for e in skeleton['edges']};bones={b['id']:b for b in skeleton['bones']};seen=set();errors=[]
    for part in skeleton.get('primitives',[]):
        id=part.get('id');edge=edges.get(part.get('edge'))
        if not isinstance(id,str) or id in seen or edge is None or part.get('layer')!='layer.primitives':errors.append(str(id)+': invalid binding or duplicate ID');continue
        seen.add(id)
        if part.get('type') not in ('capsule','ellipsoid','sphere','loft'):errors.append(id+': unknown primitive');continue
        shift=part.get('offset_local',[0,0,0])
        if not isinstance(shift,list) or len(shift)!=3 or any(type(x) not in (int,float) or not math.isfinite(x) for x in shift):errors.append(id+': invalid offset');continue
        if part['type']=='loft':
            color=part.get('color')
            if not isinstance(color,list) or len(color)!=3 or any(type(x) not in (int,float) or not math.isfinite(x) or not 0<=x<=1 for x in color):errors.append(id+': invalid color');continue
            rings=part.get('rings')
            if not isinstance(rings,list) or len(rings)!=2 or any(not isinstance(row,list) or len(row)!=3 or any(type(x) not in (int,float) or not math.isfinite(x) for x in row) or row[1]<=0 or row[2]<=0 for row in rings) or rings[0][0]>=rings[1][0]:errors.append(id+': invalid convex loft');continue
            offset=bones[edge['end']]['offset']
            if any(segment_distance([0,0,0],offset,v,v)>edge['radius']+1e-7 for v in local_loft_vertices(part,offset)):errors.append(id+': exceeds primitive envelope')
            continue
        radii=part.get('radii') if part['type']=='ellipsoid' else [part.get('radius')]*3
        if not isinstance(radii,list) or len(radii)!=3 or any(type(r) not in (int,float) or not math.isfinite(r) or r<=0 for r in radii):errors.append(id+': invalid size');continue
        if part['type']!='capsule' and (type(part.get('center_fraction')) not in (int,float) or not 0<=part['center_fraction']<=1):errors.append(id+': invalid center');continue
        color=part.get('color')
        if not isinstance(color,list) or len(color)!=3 or any(type(x) not in (int,float) or not 0<=x<=1 for x in color):errors.append(id+': invalid color');continue
        if part['type']=='capsule':
            if part['radius']>edge['radius']+1e-8:errors.append(id+': exceeds primitive envelope')
        else:
            # The rendered convex tessellation must lie inside its capsule budget.
            offset=bones[edge['end']]['offset'];center=[x*part['center_fraction'] for x in offset]
            for i in range(17):
                a=-math.pi/2+i*math.pi/16
                for j in range(25):
                    t=2*math.pi*j/24
                    p=[shift[0]+center[0]+radii[0]*math.cos(a)*math.cos(t),shift[1]+center[1]+radii[1]*math.sin(a),shift[2]+center[2]+radii[2]*math.cos(a)*math.sin(t)]
                    if segment_distance([0,0,0],offset,p,p)>edge['radius']+1e-7:errors.append(id+': exceeds primitive envelope');break
                else:continue
                break
    return errors


def local_loft_vertices(part,offset):
    def cross(a,b):return [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]
    def unit(v):
        length=math.sqrt(sum(x*x for x in v));return [x/length for x in v]
    axis=unit(offset);reference=[0,1,0] if abs(axis[2])>.7 else [0,0,1]
    x=unit(cross(axis,reference));z=cross(x,axis);shift=part.get('offset_local',[0,0,0]);vertices=[]
    for t,rx,rz in part['rings']:
        for j in range(8):
            a=math.pi*2*j/8
            vertices.append([offset[k]*t+shift[k]+x[k]*rx*math.cos(a)+z[k]*rz*math.sin(a) for k in range(3)])
    return vertices


def world_shapes(skeleton,points,rotations):
    edges={e['id']:e for e in skeleton['edges']};bones={b['id']:b for b in skeleton['bones']};result={}
    def transform(r,v):return [sum(r[i][j]*v[j] for j in range(3)) for i in range(3)]
    for part in skeleton.get('primitives',[]):
        edge=edges[part['edge']];a,b=points[edge['start']],points[edge['end']];r=rotations[edge['start']]
        shift=transform(r,part.get('offset_local',[0,0,0]));t=part.get('center_fraction',.5)
        shape=dict(id=part['id'],edge=part['edge'],type=part['type'],rotation=r,center=[a[i]+(b[i]-a[i])*t+shift[i] for i in range(3)])
        if part['type']=='capsule':shape.update(a=a,b=b,radius=part['radius'])
        elif part['type']=='loft':
            local=local_loft_vertices(part,bones[edge['end']]['offset']);shape['vertices']=[[a[i]+v[i] for i in range(3)] for v in [transform(r,p) for p in local]]
            shape['center']=[sum(v[i] for v in shape['vertices'])/len(shape['vertices']) for i in range(3)]
        else:shape['radii']=part['radii'] if part['type']=='ellipsoid' else [part['radius']]*3
        result.setdefault(edge['id'],[]).append(shape)
    return result


def shape_support(shape,direction,padding=0):
    length=math.sqrt(sum(x*x for x in direction));unit=[x/length for x in direction] if length>1e-15 else [1,0,0]
    if shape['type']=='capsule':
        endpoint=max([shape['a'],shape['b']],key=lambda v:sum(v[i]*direction[i] for i in range(3)))
        return [endpoint[i]+unit[i]*(shape['radius']+padding) for i in range(3)]
    if shape['type']=='loft':
        point=max(shape['vertices'],key=lambda v:sum(v[i]*direction[i] for i in range(3)))
        return [point[i]+unit[i]*padding for i in range(3)]
    r=shape['rotation'];radii=shape['radii'];local=[sum(r[j][i]*direction[j] for j in range(3)) for i in range(3)]
    denom=math.sqrt(sum((radii[i]*local[i])**2 for i in range(3)))
    v=[radii[i]**2*local[i]/denom for i in range(3)] if denom>1e-15 else [0,0,0]
    return [shape['center'][i]+sum(r[i][j]*v[j] for j in range(3))+unit[i]*padding for i in range(3)]


def shapes_overlap(a,b,padding=.014):
    """GJK test for convex primitive volumes, including reserved outer-layer padding."""
    def sub(a,b):return [a[i]-b[i] for i in range(3)]
    def neg(v):return [-x for x in v]
    def dot(a,b):return sum(x*y for x,y in zip(a,b))
    def cross(a,b):return [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]
    def support(d):return sub(shape_support(a,d,padding),shape_support(b,neg(d),padding))
    def line(simplex):
        A,B=simplex[-1],simplex[-2];AB=sub(B,A);AO=neg(A)
        if dot(AB,AO)>0:return [B,A],cross(cross(AB,AO),AB)
        return [A],AO
    def triangle(simplex):
        A,B,C=simplex[-1],simplex[-2],simplex[-3];AB,AC,AO=sub(B,A),sub(C,A),neg(A);n=cross(AB,AC)
        if dot(cross(n,AC),AO)>0:
            if dot(AC,AO)>0:return [C,A],cross(cross(AC,AO),AC)
            return line([B,A])
        if dot(cross(AB,n),AO)>0:return line([B,A])
        return ([C,B,A],n) if dot(n,AO)>0 else ([B,C,A],neg(n))
    d=sub(b['center'],a['center'])
    if dot(d,d)<1e-16:d=[1,0,0]
    simplex=[support(d)];d=neg(simplex[0])
    for _ in range(64):
        if dot(d,d)<1e-18:return True
        p=support(d)
        if dot(p,d)<-1e-10:return False
        if any(dot(sub(p,q),sub(p,q))<1e-20 for q in simplex):return True
        simplex.append(p)
        if len(simplex)==2:simplex,d=line(simplex)
        elif len(simplex)==3:simplex,d=triangle(simplex)
        else:
            A,B,C,D=simplex[-1],simplex[-2],simplex[-3],simplex[-4];AO=neg(A);outside=False
            for u,v,opposite in [(B,C,D),(C,D,B),(D,B,C)]:
                n=cross(sub(u,A),sub(v,A))
                if dot(n,sub(opposite,A))>0:n=neg(n)
                if dot(n,AO)>1e-10:simplex,d=triangle([v,u,A]);outside=True;break
            if not outside:return True
    return True  # Fail closed if convergence is inconclusive.
