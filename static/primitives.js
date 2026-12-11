'use strict';
// Rigid L1 primitive geometry. All motion comes from the skeleton's world transforms.
window.PrimitiveView=class PrimitiveView{
 constructor(canvas){
  const gl=this.gl=canvas.getContext('webgl',{alpha:true,antialias:true,premultipliedAlpha:false});
  if(!gl)throw new Error('This browser does not support WebGL 3D rendering.');
  const vertex=`attribute vec3 aPosition;attribute vec3 aNormal;
   uniform mat3 uBasis;uniform mat3 uNormal;uniform vec3 uCenter;uniform vec2 uCamera;uniform vec2 uProjection;uniform float uDistance;varying vec3 normal;
   void main(){vec3 p=uBasis*aPosition+uCenter;normal=normalize(uNormal*aNormal);
    p.y-=uProjection.y;float cy=cos(uCamera.x),sy=sin(uCamera.x),cp=cos(uCamera.y),sp=sin(uCamera.y);
    vec3 q=vec3(p.x*cy-p.z*sy,p.y,p.x*sy+p.z*cy);
    float y=q.y*cp-q.z*sp;float z=q.y*sp+q.z*cp;float w=uDistance-z;
    gl_Position=vec4(uProjection.x*q.x,uProjection.x*y-.0390625*w,1.004008*w-.2004008,w);
   }`;
  const fragment=`precision mediump float;varying vec3 normal;uniform vec3 uColor;
   void main(){vec3 n=normalize(normal);float diffuse=max(0.,dot(n,normalize(vec3(-.45,.8,1.))));
    float rim=pow(1.-abs(n.z),3.);gl_FragColor=vec4(uColor*(.32+.68*diffuse)+vec3(.05)*rim,1.);}`;
  const shader=(type,source)=>{const s=gl.createShader(type);gl.shaderSource(s,source);gl.compileShader(s);if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw new Error(gl.getShaderInfoLog(s));return s;};
  this.program=gl.createProgram();gl.attachShader(this.program,shader(gl.VERTEX_SHADER,vertex));gl.attachShader(this.program,shader(gl.FRAGMENT_SHADER,fragment));gl.linkProgram(this.program);
  if(!gl.getProgramParameter(this.program,gl.LINK_STATUS))throw new Error(gl.getProgramInfoLog(this.program));
  this.uniforms={};for(const name of ['uBasis','uNormal','uCenter','uCamera','uProjection','uDistance','uColor'])this.uniforms[name]=gl.getUniformLocation(this.program,name);
  this.position=gl.getAttribLocation(this.program,'aPosition');this.normal=gl.getAttribLocation(this.program,'aNormal');this.meshes=new Map();
  gl.enable(gl.DEPTH_TEST);gl.depthFunc(gl.LESS);gl.clearColor(0,0,0,0);
 }
 clear(){this.gl.clear(this.gl.COLOR_BUFFER_BIT|this.gl.DEPTH_BUFFER_BIT);}
 mesh(type,length=0,radius=1){
  const key=type+':'+length.toFixed(6)+':'+radius;if(this.meshes.has(key))return this.meshes.get(key);
  const vertices=[],normals=[],indices=[],segments=12,profile=[];
  if(type==='capsule'){
   for(let i=0;i<=4;i++)profile.push([-Math.PI/2+i*Math.PI/8,-length/2]);
   for(let i=0;i<=4;i++)profile.push([i*Math.PI/8,length/2]);
  }else for(let i=0;i<=8;i++)profile.push([-Math.PI/2+i*Math.PI/8,0]);
  profile.forEach(([a,center],i)=>{for(let j=0;j<=segments;j++){
   const t=2*Math.PI*j/segments,n=[Math.cos(a)*Math.cos(t),Math.sin(a),Math.cos(a)*Math.sin(t)];
   vertices.push(n[0]*radius,n[1]*radius+center,n[2]*radius);normals.push(...n);
   if(i<profile.length-1&&j<segments){const k=i*(segments+1)+j;indices.push(k,k+segments+1,k+1,k+1,k+segments+1,k+segments+2);}
  }});
  return this.upload(key,vertices,indices);
 }
 upload(key,vertices,indices){
  // Separate vertices per face: normals are constant across each triangle.
  const facetedVertices=[],facetedNormals=[],facetedIndices=[];
  for(let i=0;i<indices.length;i+=3){
   const ids=indices.slice(i,i+3),points=ids.map(k=>vertices.slice(k*3,k*3+3));
   const u=points[1].map((v,k)=>v-points[0][k]),v=points[2].map((x,k)=>x-points[0][k]);
   const n=[u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]],length=Math.hypot(...n);
   if(length<1e-10)continue;
   for(const point of points){facetedIndices.push(facetedIndices.length);facetedVertices.push(...point);facetedNormals.push(...n.map(x=>x/length));}
  }
  const gl=this.gl,result={count:facetedIndices.length};
  for(const [name,data,target] of [['vertices',new Float32Array(facetedVertices),gl.ARRAY_BUFFER],['normals',new Float32Array(facetedNormals),gl.ARRAY_BUFFER],['indices',new Uint16Array(facetedIndices),gl.ELEMENT_ARRAY_BUFFER]]){result[name]=gl.createBuffer();gl.bindBuffer(target,result[name]);gl.bufferData(target,data,gl.STATIC_DRAW);}
  this.meshes.set(key,result);return result;
 }
 loftMesh(part,offset){
  const key='loft:'+JSON.stringify([part.rings,part.offset_local,offset]);if(this.meshes.has(key))return this.meshes.get(key);
  const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
  const unit=v=>{const n=Math.hypot(...v);return v.map(x=>x/n);};
  const axis=unit(offset),x=unit(cross(axis,Math.abs(axis[2])>.7?[0,1,0]:[0,0,1])),z=cross(x,axis),shift=part.offset_local||[0,0,0];
  const vertices=[],indices=[],n=8;
  part.rings.forEach(([t,rx,rz],i)=>{for(let j=0;j<n;j++){
   const angle=Math.PI*2*j/n;vertices.push(...offset.map((v,k)=>v*t+shift[k]+x[k]*rx*Math.cos(angle)+z[k]*rz*Math.sin(angle)));
   if(i<part.rings.length-1){const k=i*n+j,next=i*n+(j+1)%n;indices.push(k,k+n,next,next,k+n,next+n);}
  }});
  const last=(part.rings.length-1)*n;
  for(const [ring,t,reverse] of [[0,part.rings[0][0],false],[last,part.rings.at(-1)[0],true]]){
   const center=vertices.length/3;vertices.push(...offset.map((v,k)=>v*t+shift[k]));
   for(let j=0;j<n;j++){const a=ring+j,b=ring+(j+1)%n;indices.push(center,...(reverse?[b,a]:[a,b]));}
  }
  return this.upload(key,vertices,indices);
 }
 render(skeleton,points,rotations,yaw,pitch){
  const gl=this.gl;this.clear();gl.viewport(0,0,gl.canvas.width,gl.canvas.height);gl.useProgram(this.program);gl.uniform2f(this.uniforms.uCamera,yaw,pitch);gl.uniform2f(this.uniforms.uProjection,(skeleton.view?.focal||560)/256,skeleton.view?.target_y??.9);gl.uniform1f(this.uniforms.uDistance,skeleton.view?.distance||8);
  const edges=new Map(skeleton.edges.map(e=>[e.id,e])),bones=new Map(skeleton.bones.map(b=>[b.id,b]));
  const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
  const unit=v=>{const n=Math.hypot(...v);return v.map(x=>x/n);};
  const columns=m=>new Float32Array([m[0][0],m[1][0],m[2][0],m[0][1],m[1][1],m[2][1],m[0][2],m[1][2],m[2][2]]);
  for(const part of skeleton.primitives||[]){
   const edge=edges.get(part.edge),a=points[edge.start],b=points[edge.end];let center,basis,normal,mesh;
   if(part.type==='capsule'){
    const delta=b.map((x,i)=>x-a[i]),length=Math.hypot(...delta);if(length<1e-8)continue;
    const y=unit(delta),x=unit(cross(y,Math.abs(y[2])<.95?[0,0,1]:[1,0,0])),z=cross(x,y);
    basis=[[x[0],y[0],z[0]],[x[1],y[1],z[1]],[x[2],y[2],z[2]]];normal=basis;center=a.map((v,i)=>(v+b[i])/2);mesh=this.mesh('capsule',length,part.radius);
   }else if((part.type==='loft'||part.type==='sections')){
    center=a;basis=rotations[edge.start];normal=basis;mesh=this.loftMesh(part,bones.get(edge.end).offset);
   }else{
    const radii=part.type==='sphere'?[part.radius,part.radius,part.radius]:part.radii;
    const r=rotations[edge.start],t=part.center_fraction;
    const shift=part.offset_local||[0,0,0];center=a.map((v,i)=>v+(b[i]-v)*t+r[i].reduce((sum,x,j)=>sum+x*shift[j],0));basis=r.map(row=>row.map((v,j)=>v*radii[j]));normal=r.map(row=>row.map((v,j)=>v/radii[j]));mesh=this.mesh('sphere');
   }
   gl.uniformMatrix3fv(this.uniforms.uBasis,false,columns(basis));gl.uniformMatrix3fv(this.uniforms.uNormal,false,columns(normal));gl.uniform3fv(this.uniforms.uCenter,center);gl.uniform3fv(this.uniforms.uColor,part.color);
   gl.bindBuffer(gl.ARRAY_BUFFER,mesh.vertices);gl.enableVertexAttribArray(this.position);gl.vertexAttribPointer(this.position,3,gl.FLOAT,false,0,0);
   gl.bindBuffer(gl.ARRAY_BUFFER,mesh.normals);gl.enableVertexAttribArray(this.normal);gl.vertexAttribPointer(this.normal,3,gl.FLOAT,false,0,0);
   gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,mesh.indices);gl.drawElements(gl.TRIANGLES,mesh.count,gl.UNSIGNED_SHORT,0);
  }
 }
};
