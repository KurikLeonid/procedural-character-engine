"""Post-skinning triangle collision checks with spatial hashing and local feedback."""
import time
import numpy as np
from .geometry import skin
from .spec import issue,transforms


def triangle_pairs(vertices,faces,cell_size=.16,active=None):
    tri=vertices[faces];low=tri.min(axis=1);high=tri.max(axis=1);cells={};pairs=set()
    for i,(a,b) in enumerate(zip(np.floor(low/cell_size).astype(int),np.floor(high/cell_size).astype(int))):
        if np.prod(b-a+1)>512:raise ValueError('A deformed triangle is excessively stretched.')
        for x in range(a[0],b[0]+1):
            for y in range(a[1],b[1]+1):
                for z in range(a[2],b[2]+1):
                    bucket=cells.setdefault((x,y,z),[])
                    for j in bucket:
                        if active is None or active[i] or active[j]:pairs.add((j,i))
                    bucket.append(i)
    if not pairs:return np.empty((0,2),dtype=np.int32)
    pairs=np.asarray(sorted(pairs),dtype=np.int32)
    shared=(faces[pairs[:,0],:,None]==faces[pairs[:,1],None,:]).any(axis=(1,2))
    overlap=(high[pairs[:,0]]>=low[pairs[:,1]]-1e-8).all(axis=1)&(high[pairs[:,1]]>=low[pairs[:,0]]-1e-8).all(axis=1)
    return pairs[~shared&overlap]


def triangle_hits(a,b):
    hit=np.zeros(len(a),dtype=bool)
    for source,target in [(a,b),(b,a)]:
        e1=target[:,1]-target[:,0];e2=target[:,2]-target[:,0]
        for i in range(3):
            start=source[:,i];direction=source[:,(i+1)%3]-start;h=np.cross(direction,e2);det=np.einsum('ij,ij->i',e1,h);valid=np.abs(det)>1e-10
            inv=np.divide(1,det,out=np.zeros_like(det),where=valid);s=start-target[:,0];u=inv*np.einsum('ij,ij->i',s,h);q=np.cross(s,e1);v=inv*np.einsum('ij,ij->i',direction,q);t=inv*np.einsum('ij,ij->i',e2,q)
            hit|=valid&(u>=-1e-7)&(v>=-1e-7)&(u+v<=1+1e-7)&(t>1e-6)&(t<1-1e-6)
    # Coplanar interior overlaps need in-plane axes; touching boundaries are allowed.
    na=np.cross(a[:,1]-a[:,0],a[:,2]-a[:,0]);nb=np.cross(b[:,1]-b[:,0],b[:,2]-b[:,0]);la=np.linalg.norm(na,axis=1);lb=np.linalg.norm(nb,axis=1)
    cop=(np.linalg.norm(np.cross(na,nb),axis=1)<1e-7*la*lb)&(np.abs(np.einsum('ij,ij->i',b[:,0]-a[:,0],na))<1e-8*la)
    for axis in range(3):
        ids=np.where(cop&(np.argmax(np.abs(na),axis=1)==axis))[0]
        if not len(ids):continue
        aa=np.delete(a[ids],axis,axis=2);bb=np.delete(b[ids],axis,axis=2);inside=np.ones(len(ids),dtype=bool)
        for t in (aa,bb):
            for i in range(3):
                edge=t[:,(i+1)%3]-t[:,i];normal=np.stack([-edge[:,1],edge[:,0]],axis=1);pa=np.einsum('nij,nj->ni',aa,normal);pb=np.einsum('nij,nj->ni',bb,normal)
                inside&=np.minimum(pa.max(1),pb.max(1))-np.maximum(pa.min(1),pb.min(1))>1e-9
        hit[ids]|=inside
    return hit


def audit_animation(mesh,spec,progress=None):
    f=mesh['faces'];count=spec['animation']['frame_count'];steps=int(spec['settings'].get('validation_substeps',2));steps=max(1,min(4,steps));errors=[];samples=[];deadline=time.perf_counter()+90
    for sample in range((count-1)*steps+1):
        frame=sample/steps;v=skin(mesh,spec,frame)
        if sample%steps==0:samples.append(v.astype(np.float32))
        if progress and sample%max(1,steps*6)==0:progress('validation',sample/((count-1)*steps+1))
        low=float(v[:,1].min())
        if low<-.003:errors.append(issue('FLOOR_PENETRATION','animation.tracks','Skinned mesh crosses the floor.',frame=frame,vertex=int(np.argmin(v[:,1])),penetration=round(-low,5)))
        P,R=transforms(spec,frame);root=next(i for i,b in enumerate(spec['bones']) if b['parent'] is None)
        relative=(v-P[root])@R[root]+mesh['field'].P[root]
        active=None if sample==0 else (np.linalg.norm(relative-mesh['vertices'],axis=1)>1e-7)[f].any(axis=1)
        try:pairs=triangle_pairs(relative,f,active=active)
        except ValueError as e:errors.append(issue('DEFORMATION','bones',str(e),frame=frame));break
        if len(pairs)>200000:errors.append(issue('CHECK_BUDGET','settings.voxel','Too many triangle pairs to verify safely. Reduce mesh detail.',frame=frame));break
        if len(pairs):
            hit=triangle_hits(relative[f[pairs[:,0]]],relative[f[pairs[:,1]]]);collisions=pairs[hit]
            if len(collisions):
                for a,b in collisions[:3]:
                    vertex_ids=np.unique(f[[a,b]]);joint_ids=np.unique(mesh['joints'][vertex_ids][mesh['weights'][vertex_ids]>0])
                    repair_paths=[f'animation.tracks[{i}]' for i,t in enumerate(spec['animation']['tracks']) if t['bone'] in {spec['bones'][j]['id'] for j in joint_ids}]
                    errors.append(issue('MESH_SELF_INTERSECTION','animation.tracks','Deformed non-adjacent triangles intersect. Adjust pose, volumes or joint weights.',frame=frame,triangles=[int(a),int(b)],bones=[spec['bones'][j]['id'] for j in joint_ids],repair_paths=repair_paths))
        if time.perf_counter()>deadline:errors.append(issue('CHECK_TIMEOUT','settings','Validation time budget exceeded; result is not approved. Use fewer triangles or samples.',checked_until=frame));break
        if len(errors)>=60:break
    checked=sample+1
    return errors,samples,dict(checked_poses=checked,expected_poses=(count-1)*steps+1,substeps=steps,continuous=False,triangle_tests=True)
