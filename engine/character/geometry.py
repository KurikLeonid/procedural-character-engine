"""Deterministic implicit union -> watertight low-poly mesh -> four-joint weights."""
import math
from collections import Counter
import numpy as np
from .spec import transforms,issue
from ..primitives import local_loft_vertices


def edge_id(b):return 'edge.'+(b['id'][5:] if b['id'].startswith('bone.') else b['id'])


class Field:
    def __init__(self,spec):
        self.spec=spec;self.P,self.R=transforms(spec);self.index={b['id']:i for i,b in enumerate(spec['bones'])};self.parts=[];bounds=[]
        edges={edge_id(b):b for b in spec['bones'] if b['parent'] is not None}
        for p in spec['primitives']:
            b=edges[p['edge']];j=self.index[b['id']];parent=self.index[b['parent']];a=self.P[parent];end=self.P[j];off=np.asarray(b['offset']);shift=np.asarray(p.get('offset_local',[0,0,0]));center=a+(end-a)*p.get('center_fraction',.5)+shift
            part=dict(p=p,a=a,b=end,offset=off,center=center,parent=parent,joint=j)
            if p['type'] in ('loft','sections'):
                axis=off/np.linalg.norm(off);ref=np.array([0,1,0] if abs(axis[2])>.7 else [0,0,1]);x=np.cross(axis,ref);x/=np.linalg.norm(x);z=np.cross(x,axis)
                part.update(axis=axis,x=x,z=z,shift=shift,length=np.linalg.norm(off))
                pts=np.asarray(local_loft_vertices(p,off))+a;bounds.extend([pts.min(0),pts.max(0)])
            elif p['type']=='capsule':bounds.extend([np.minimum(a,end)-p['radius'],np.maximum(a,end)+p['radius']])
            else:
                radii=np.asarray(p['radii'] if p['type']=='ellipsoid' else [p['radius']]*3);part['radii']=radii;bounds.extend([center-radii,center+radii])
            self.parts.append(part)
        bounds=np.asarray(bounds);self.low=bounds.min(0);self.high=bounds.max(0);self.blend=spec['settings']['blend']

    def distances(self,points):
        pts=np.asarray(points);result=[]
        for part in self.parts:
            p=part['p'];kind=p['type']
            if kind=='capsule':
                ab=part['b']-part['a'];t=np.clip((pts-part['a'])@ab/max(ab@ab,1e-12),0,1);d=np.linalg.norm(pts-part['a']-t[:,None]*ab,axis=1)-p['radius']
            elif kind in ('sphere','ellipsoid'):
                q=pts-part['center'];r=part['radii'];k0=np.linalg.norm(q/r,axis=1);k1=np.linalg.norm(q/(r*r),axis=1);d=k0*(k0-1)/np.maximum(k1,1e-12);d=np.where(k0<1e-10,-r.min(),d)
            else:
                q=pts-part['a']-part['shift'];length=part['length'];s=q@part['axis'];t=s/length;rings=np.asarray(p['rings']);t0=rings[0,0];t1=rings[-1,0]
                rx=np.interp(t,rings[:,0],rings[:,1]);rz=np.interp(t,rings[:,0],rings[:,2])
                radial=(np.sqrt((q@part['x']/rx)**2+(q@part['z']/rz)**2)-1)*np.minimum(rx,rz)
                axial=np.maximum(t0*length-s,s-t1*length);outside=np.sqrt(np.maximum(radial,0)**2+np.maximum(axial,0)**2);d=outside+np.minimum(np.maximum(radial,axial),0)
            result.append(d)
        return np.stack(result,axis=1)

    def __call__(self,points):
        ds=self.distances(points);value=ds[:,0]
        for other in ds[:,1:].T:
            h=np.maximum(self.blend-np.abs(value-other),0)/self.blend
            value=np.minimum(value,other)-h*h*self.blend*.25
        return value

    def gradient(self,points):
        eps=.002;out=[]
        for i in range(3):
            v=np.zeros(3);v[i]=eps;out.append((self(points+v)-self(points-v))/(2*eps))
        return np.stack(out,axis=1)

    def skin_weights(self,vertices):
        distances=self.distances(vertices);minimum=distances.min(axis=1,keepdims=True)
        sectioned=any(p['p']['type']=='sections' for p in self.parts)
        influence=np.maximum(0,1-(distances-minimum)/(.12 if sectioned else .16))**3
        if sectioned:
            # Euclidean proximity alone must not bind one leg to the other leg.
            # Allow the nearest anatomical segment and its graph neighbours only.
            neighbours=np.eye(len(self.spec['bones']),dtype=bool)
            for b in self.spec['bones']:
                if b['parent'] is not None:
                    a=self.index[b['id']];c=self.index[b['parent']];neighbours[a,c]=neighbours[c,a]=True
            connected=np.zeros((len(self.parts),len(self.parts)),dtype=bool)
            for a,pa in enumerate(self.parts):
                for b,pb in enumerate(self.parts):
                    connected[a,b]=neighbours[np.ix_([pa['parent'],pa['joint']],[pb['parent'],pb['joint']])].any()
            ownership=np.maximum(0,1-(distances-minimum)/.04)**3;ownership/=ownership.sum(axis=1,keepdims=True)
            influence*=ownership@connected
        weights=np.zeros((len(vertices),len(self.spec['bones'])))
        for part_id,part in enumerate(self.parts):
            ab=part['b']-part['a'];t=np.clip((vertices-part['a'])@ab/max(ab@ab,1e-12),0,1)
            beta=np.clip((t-.72)/.28,0,1);beta=beta*beta*(3-2*beta)
            if sectioned:beta=np.zeros_like(t)
            weights[:,part['parent']]+=influence[:,part_id]*(1-beta)
            weights[:,part['joint']]+=influence[:,part_id]*beta
        # Optional support joints are ordinary exported bones. Their explicit half-angle
        # tracks preserve joint volume with standard linear skinning, including in GLB.
        for support in self.spec.get('joint_supports',[]):
            j=self.index[support['bone']];distance=np.linalg.norm(vertices-self.P[j],axis=1)
            alpha=np.clip((1-distance/support['radius'])/.45,0,1);alpha=alpha*alpha*(3-2*alpha)
            allowed=[self.index[b] for b in support['influences']]
            available=weights[:,allowed].sum(axis=1);transfer=weights[:,allowed]*alpha[:,None]
            weights[:,allowed]-=transfer;weights[:,j]+=available*alpha
        joints=np.argsort(-weights,axis=1)[:,:4]
        selected=np.take_along_axis(weights,joints,axis=1)
        if joints.shape[1]<4:
            padding=4-joints.shape[1];joints=np.pad(joints,((0,0),(0,padding)));selected=np.pad(selected,((0,0),(0,padding)))
        selected/=np.maximum(selected.sum(axis=1,keepdims=True),1e-12)
        # Unused joint slots are zero weight and unique where possible.
        joints[selected==0]=0
        return joints.astype(np.uint16),selected.astype(np.float32)


def build_mesh(spec):
    field=Field(spec);h=spec['settings']['voxel'];margin=h*3+field.blend;low=np.floor((field.low-margin)/h)*h;high=field.high+margin
    axes=[np.arange(low[i],high[i]+h,h) for i in range(3)];shape=tuple(len(a) for a in axes)
    if np.prod(shape)>350000:raise ValueError('Grid exceeds 350000 points; increase settings.voxel or reduce character dimensions.')
    grid=np.stack(np.meshgrid(*axes,indexing='ij'),axis=-1).reshape(-1,3);values=field(grid).reshape(shape)
    values[np.abs(values)<1e-10]=1e-10
    corners=np.array([[0,0,0],[1,0,0],[1,1,0],[0,1,0],[0,0,1],[1,0,1],[1,1,1],[0,1,1]])
    corner_values=np.stack([values[x:shape[0]-1+x,y:shape[1]-1+y,z:shape[2]-1+z] for x,y,z in corners],axis=-1)
    cells=np.argwhere((corner_values.min(-1)<0)&(corner_values.max(-1)>0));tets=[(0,5,1,6),(0,1,2,6),(0,2,3,6),(0,3,7,6),(0,7,4,6),(0,4,5,6)]
    verts=[];faces=[];cache={};flat=values.ravel()
    def intersection(a,b):
        key=(min(a,b),max(a,b))
        if key not in cache:
            u=flat[a]/(flat[a]-flat[b]);snap=a if u<1e-5 else b if u>1-1e-5 else None
            node_key=('node',snap) if snap is not None else key
            if node_key not in cache:cache[node_key]=len(verts);verts.append(grid[snap].copy() if snap is not None else grid[a]+u*(grid[b]-grid[a]))
            cache[key]=cache[node_key]
        return cache[key]
    for cell in cells:
        indices=np.ravel_multi_index((cell+corners).T,shape)
        for tet in tets:
            inside=[int(indices[k]) for k in tet if flat[indices[k]]<0];outside=[int(indices[k]) for k in tet if flat[indices[k]]>=0]
            if not inside or not outside:continue
            if len(inside)==1:faces.append([intersection(inside[0],b) for b in outside])
            elif len(inside)==3:faces.append([intersection(outside[0],a) for a in inside])
            else:
                a,b=inside;c,d=outside;quad=[intersection(a,c),intersection(a,d),intersection(b,d),intersection(b,c)];faces.extend([[quad[0],quad[1],quad[2]],[quad[0],quad[2],quad[3]]])
    v=np.asarray(verts);f=np.asarray(faces,dtype=np.int32)
    if not len(f):raise ValueError('No surface found; reduce voxel size or enlarge primitives.')
    normal=np.cross(v[f[:,1]]-v[f[:,0]],v[f[:,2]]-v[f[:,0]]);keep=np.linalg.norm(normal,axis=1)>1e-12;f=f[keep];normal=normal[keep]
    gradient=field.gradient(v[f].mean(axis=1));flip=(normal*gradient).sum(axis=1)<0;f[flip]=f[flip][:,[0,2,1]]
    # Relax marching-tetrahedra slivers along the implicit surface, without shrinking
    # its authored cross sections. Topology stays welded and is audited afterwards.
    if spec['settings'].get('surface_relaxation',0):
        links=np.unique(np.sort(np.concatenate([f[:,[0,1]],f[:,[1,2]],f[:,[2,0]]]),axis=1),axis=0)
        degree=np.bincount(links.ravel(),minlength=len(v))[:,None]
        for _ in range(spec['settings']['surface_relaxation']):
            total=np.zeros_like(v);np.add.at(total,links[:,0],v[links[:,1]]);np.add.at(total,links[:,1],v[links[:,0]])
            delta=.45*(total/np.maximum(degree,1)-v);g=field.gradient(v);g/=np.maximum(np.linalg.norm(g,axis=1,keepdims=True),1e-12)
            delta-=g*(delta*g).sum(1,keepdims=True);v+=delta
            for _ in range(2):
                g=field.gradient(v);v-=g*(field(v)/np.maximum((g*g).sum(1),1e-12))[:,None]
    joints,weights=field.skin_weights(v)
    return dict(vertices=v,faces=f,joints=joints,weights=weights,field=field,grid_points=int(np.prod(shape)))


def audit_mesh(mesh,spec):
    v,f=mesh['vertices'],mesh['faces'];edges=Counter(tuple(sorted((int(a),int(b)))) for face in f for a,b in zip(face,np.roll(face,-1)));errors=[]
    bad=[e for e,count in edges.items() if count!=2]
    if bad:errors.append(issue('NON_MANIFOLD','settings.voxel','Surface is not watertight.',edges=[list(e) for e in bad[:12]],count=len(bad)))
    parent=list(range(len(v)))
    def find(x):
        while parent[x]!=x:parent[x]=parent[parent[x]];x=parent[x]
        return x
    for a,b in edges:
        ra,rb=find(a),find(b)
        if ra!=rb:parent[rb]=ra
    groups=Counter(find(int(i)) for i in np.unique(f))
    if len(groups)>1:
        details=[]
        for group,count in sorted(groups.items(),key=lambda x:-x[1]):
            ids=np.array([i for i in np.unique(f) if find(int(i))==group]);owners=np.unique(np.argmin(np.abs(mesh['field'].distances(v[ids])),axis=1));details.append(dict(vertices=count,primitives=[spec['primitives'][int(k)]['id'] for k in owners]))
        errors.append(issue('DISCONNECTED_SURFACE','primitives','Body volumes do not form one connected surface. Enlarge or reposition the responsible connectors.',components=details))
    if len(f)>spec['settings']['max_triangles']:errors.append(issue('POLYGON_BUDGET','settings.max_triangles','Mesh exceeds the requested triangle budget. Increase voxel size or the budget.',actual=len(f)))
    if not np.all(np.isfinite(v)) or not np.allclose(mesh['weights'].sum(axis=1),1,atol=1e-6):errors.append(issue('SKIN_WEIGHTS','bones','Invalid vertex data or skin weights.'))
    return errors


def skin(mesh,spec,frame):
    P,R=transforms(spec,frame);bindP=mesh['field'].P;v=mesh['vertices'];result=np.zeros_like(v)
    for slot in range(4):
        ids=mesh['joints'][:,slot];weight=mesh['weights'][:,slot,None]
        result+=(np.einsum('nij,nj->ni',R[ids],v-bindP[ids])+P[ids])*weight
    return result
