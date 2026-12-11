"""glTF 2.0 binary export: one textured skinned mesh and baked skeletal animation."""
import json,struct,math
import numpy as np
from .spec import transforms
from ..core import sample


def quaternion(degrees):
    x,y,z=np.radians(degrees)/2;sx,sy,sz=np.sin([x,y,z]);cx,cy,cz=np.cos([x,y,z])
    q=np.array([sx*cy*cz-cx*sy*sz,cx*sy*cz+sx*cy*sz,cx*cy*sz-sx*sy*cz,cx*cy*cz+sx*sy*sz]);return q/np.linalg.norm(q)


def pack_glb(mesh,spec,textures):
    faces=mesh['faces'];vertices=mesh['vertices'];positions=vertices[faces].reshape(-1,3).astype('<f4');joints=mesh['joints'][faces].reshape(-1,4).astype('<u2');weights=mesh['weights'][faces].reshape(-1,4).astype('<f4')
    if textures is None:
        # Area-weighted geometric normals reveal the volume without per-face paint seams.
        tri=vertices[faces];area_normals=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]);smooth=np.zeros_like(vertices)
        for corner in range(3):np.add.at(smooth,faces[:,corner],area_normals)
        smooth/=np.maximum(np.linalg.norm(smooth,axis=1,keepdims=True),1e-12);normals=smooth[faces].reshape(-1,3).astype('<f4');uv=np.zeros((len(positions),2),dtype='<f4')
    else:normals=np.repeat(textures['face_normals'],3,axis=0).astype('<f4');uv=textures['uv'].reshape(-1,2).astype('<f4')
    document=dict(asset=dict(version='2.0',generator='Procedural Character Engine 0.2'),scene=0,scenes=[dict(nodes=[0,1])],nodes=[],bufferViews=[],accessors=[],buffers=[{}],meshes=[],skins=[],animations=[])
    binary=bytearray()
    def view(data,target=None):
        while len(binary)%4:binary.append(0)
        offset=len(binary);binary.extend(data);entry=dict(buffer=0,byteOffset=offset,byteLength=len(data))
        if target:entry['target']=target
        document['bufferViews'].append(entry);return len(document['bufferViews'])-1
    def accessor(array,type,component=5126,target=None,bounds=False):
        a=np.asarray(array);entry=dict(bufferView=view(a.tobytes(),target),componentType=component,count=len(a),type=type)
        if bounds:entry.update(min=a.min(axis=0).reshape(-1).astype(float).tolist(),max=a.max(axis=0).reshape(-1).astype(float).tolist())
        document['accessors'].append(entry);return len(document['accessors'])-1
    attrs=dict(POSITION=accessor(positions,'VEC3',target=34962,bounds=True),NORMAL=accessor(normals,'VEC3',target=34962),JOINTS_0=accessor(joints,'VEC4',5123,34962),WEIGHTS_0=accessor(weights,'VEC4',target=34962))
    if textures is not None:attrs['TEXCOORD_0']=accessor(uv,'VEC2',target=34962)
    document['meshes']=[dict(name=spec['name'],primitives=[dict(attributes=attrs,material=0,mode=4)])]
    document['nodes'].append(dict(name=spec['name']+' surface',mesh=0,skin=0))
    index={b['id']:i+1 for i,b in enumerate(spec['bones'])}
    for b in spec['bones']:
        node=dict(name=b['id'],translation=b['offset'])
        children=[index[c['id']] for c in spec['bones'] if c['parent']==b['id']]
        if children:node['children']=children
        document['nodes'].append(node)
    bind=mesh['field'].P;inverse=np.repeat(np.eye(4)[None,:,:],len(bind),axis=0);inverse[:,:3,3]=-bind
    document['skins']=[dict(name=spec['id']+' rig',joints=list(range(1,len(bind)+1)),skeleton=1,inverseBindMatrices=accessor(inverse.transpose(0,2,1).reshape(-1,16).astype('<f4'),'MAT4'))]
    if textures is not None:
        image0=view(textures['basecolor']);image1=view(textures['orm']);document['images']=[dict(name='baseColor',bufferView=image0,mimeType='image/png'),dict(name='occlusionRoughnessMetallic',bufferView=image1,mimeType='image/png')]
        document['samplers']=[dict(magFilter=9729,minFilter=9729,wrapS=33071,wrapT=33071)];document['textures']=[dict(sampler=0,source=0),dict(sampler=0,source=1)]
        document['materials']=[dict(name='Baked low-poly',pbrMetallicRoughness=dict(baseColorTexture=dict(index=0),metallicRoughnessTexture=dict(index=1),metallicFactor=0,roughnessFactor=1),occlusionTexture=dict(index=1,strength=1),doubleSided=False)]
    else:
        document['materials']=[dict(name='Untextured clay',pbrMetallicRoughness=dict(baseColorFactor=[.55,.59,.63,1],metallicFactor=0,roughnessFactor=.9),doubleSided=False)]
    anim=spec['animation'];count=anim['frame_count'];steps=int(spec['settings'].get('validation_substeps',1));frame_samples=list(np.arange(0,count-1+.5/steps,1/steps))+[count];times=np.asarray(frame_samples,dtype='<f4')/anim['fps'];times[-1]=anim['duration'];time_accessor=accessor(times.reshape(-1,1),'SCALAR',bounds=True);samplers=[];channels=[]
    for track in anim['tracks']:
        bid=track['bone'];rotation=track['channel']=='rotation';values=[];previous=None
        for f in frame_samples:
            value=sample(track,min(f,count-1))
            if rotation:
                value=quaternion(value)
                if previous is not None and np.dot(previous,value)<0:value=-value
                previous=value
            else:value=np.asarray(value)+np.asarray(spec['bones'][index[bid]-1]['offset'])
            values.append(value)
        out=accessor(np.asarray(values,dtype='<f4'),'VEC4' if rotation else 'VEC3')
        samplers.append(dict(input=time_accessor,output=out,interpolation='LINEAR'));channels.append(dict(sampler=len(samplers)-1,target=dict(node=index[bid],path='rotation' if rotation else 'translation')))
    if channels:document['animations']=[dict(name=anim.get('name','Motion'),samplers=samplers,channels=channels)]
    while len(binary)%4:binary.append(0)
    document['buffers'][0]['byteLength']=len(binary)
    encoded=json.dumps(document,separators=(',',':'),ensure_ascii=False).encode();encoded+=b' '*((-len(encoded))%4)
    glb=struct.pack('<III',0x46546c67,2,12+8+len(encoded)+8+len(binary))+struct.pack('<I4s',len(encoded),b'JSON')+encoded+struct.pack('<I4s',len(binary),b'BIN\0')+binary
    return glb,dict(positions=positions,normals=normals,uv=uv,joints=joints,weights=weights)
