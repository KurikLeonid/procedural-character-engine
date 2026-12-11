"""Deterministic per-face UV atlas, albedo paint and geometric ambient occlusion."""
import math,struct,zlib
import numpy as np


def png(array):
    a=np.asarray(array,dtype=np.uint8);h,w,c=a.shape
    def chunk(name,data):return struct.pack('>I',len(data))+name+data+struct.pack('>I',zlib.crc32(name+data)&0xffffffff)
    raw=b''.join(b'\x00'+row.tobytes() for row in a)
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,8,6 if c==4 else 2,0,0,0))+chunk(b'IDAT',zlib.compress(raw,7))+chunk(b'IEND',b'')


def bake(mesh,spec):
    field=mesh['field'];v=mesh['vertices'];f=mesh['faces'];tri=v[f];centers=tri.mean(axis=1);n=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]);n/=np.maximum(np.linalg.norm(n,axis=1,keepdims=True),1e-12)
    size=int(spec['settings']['texture_size']);columns=math.ceil(math.sqrt(len(f)));tile=size//columns
    if tile<6:raise ValueError('Texture atlas is too small for this many faces; increase texture_size or voxel size.')
    atlas=np.full((size,size,4),255,dtype=np.uint8);orm=np.full((size,size,4),255,dtype=np.uint8);orm[:,:,1]=215;orm[:,:,2]=0
    uv=np.zeros((len(f),3,2),dtype=np.float32)
    tangent=np.cross(n,np.where(np.abs(n[:,1,None])<.9,np.array([0,1,0]),np.array([1,0,0])));tangent/=np.maximum(np.linalg.norm(tangent,axis=1,keepdims=True),1e-12);bitangent=np.cross(n,tangent)
    occlusion=np.zeros(len(f))
    for direction in [n,(n+tangent)/math.sqrt(2),(n-tangent)/math.sqrt(2),(n+bitangent)/math.sqrt(2),(n-bitangent)/math.sqrt(2)]:
        for distance in [.035,.08,.16]:occlusion+=np.clip(1-field(centers+direction*distance)/distance,0,1)/15
    ao=np.clip(1-.55*occlusion,.4,1)
    palette=np.asarray([part['p']['color'] for part in field.parts]);roughness=float(spec['settings'].get('roughness',.85));roughness=max(.1,min(1,roughness))
    for i,face in enumerate(tri):
        x=(i%columns)*tile;y=(i//columns)*tile;gutter=1.5
        coordinates=np.array([[x+gutter,y+gutter],[x+tile-gutter,y+gutter],[x+gutter,y+tile-gutter]])
        uv[i]=coordinates/size
        yy,xx=np.meshgrid(np.arange(y,y+tile)+.5,np.arange(x,x+tile)+.5,indexing='ij');a=np.clip((xx-coordinates[0,0])/(tile-2*gutter),0,1);b=np.clip((yy-coordinates[0,1])/(tile-2*gutter),0,1);total=np.maximum(a+b,1);a/=total;b/=total
        positions=face[0]+a[...,None]*(face[1]-face[0])+b[...,None]*(face[2]-face[0]);points=positions.reshape(-1,3)
        material=np.argmin(np.abs(field.distances(points)),axis=1);color=palette[material].copy()
        for mark in spec['paint']:
            j=field.index[mark['bone']];q=points-field.P[j]-np.asarray(mark['center']);d=np.linalg.norm(q/np.asarray(mark['radii']),axis=1);alpha=np.clip((1-d)*10,0,1)[:,None];color=color*(1-alpha)+np.asarray(mark['color'])*alpha
        # Low-frequency tonal variation; no time-varying image generation or random noise.
        variation=1+.025*np.sin(points[:,0]*13+points[:,1]*7)*np.cos(points[:,2]*11)
        rgb=np.clip(color*variation[:,None],0,1)**(1/2.2)
        atlas[y:y+tile,x:x+tile,:3]=(rgb.reshape(tile,tile,3)*255).astype(np.uint8)
        orm[y:y+tile,x:x+tile,0]=round(255*float(ao[i]));orm[y:y+tile,x:x+tile,1]=round(255*roughness)
    return dict(basecolor=png(atlas),orm=png(orm),uv=uv,face_normals=n.astype(np.float32),size=size)
