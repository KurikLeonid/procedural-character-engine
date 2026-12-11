'use strict';
const $=id=>document.getElementById(id), ctx=$('scene').getContext('2d');
let primitiveView=null,primitiveError='';try{primitiveView=new PrimitiveView($('volume'));}catch(e){primitiveError=e.message;}
let frames=[],skeleton,animation,frame=0,playing=false,epoch=0,startFrame=0,yaw=0,pitch=.28,drag=null,source='fixture',safety=null,loadRequest=0,catalog=[],rotations=[],defaultCamera={yaw:0,pitch:.28};
async function api(url,body){const res=await fetch(url,body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});return res.json();}
function errors(items){$('validation').className=items.length?'error':'ok';$('validation').replaceChildren();if(!items.length){$('validation').textContent='✓ Valid JSON · 60 frames computed';return;}const title=document.createElement('div');title.textContent='Playback stopped. Fix these errors:';$('validation').append(title);for(const e of items){const p=document.createElement('div');p.textContent=e.path+': '+e.message;$('validation').append(p);}}
function pause(){playing=false;$('play').textContent='Play';}
function accept(data,kind){pause();if(data.camera){defaultCamera=data.camera;yaw=defaultCamera.yaw;pitch=defaultCamera.pitch;}safety=data.safety||null;$('planDetails').hidden=!data.provider?.motion_plan;$('motionPlan').textContent=data.provider?.motion_plan?JSON.stringify(data.provider.motion_plan,null,2):'';if(data.animation)$('json').value=JSON.stringify(data.animation,null,2);if(data.errors?.length){frames=[];errors(data.errors);draw();return;}animation=data.animation||JSON.parse($('json').value);frames=data.frames;rotations=data.rotations||[];const previousModel=skeleton?.id;skeleton=data.skeleton;const hasPrimitives=!!primitiveView&&!!skeleton.primitives?.length;$('layer').disabled=!hasPrimitives;$('layer').querySelector('option[value=primitives]').disabled=!hasPrimitives;if(!hasPrimitives)$('layer').value='skeleton';else if(previousModel!==skeleton.id)$('layer').value=new URLSearchParams(location.search).get('layer')==='skeleton'?'skeleton':'primitives';$('layerStatus').textContent=primitiveError||(hasPrimitives?'Shapes: '+skeleton.primitives.length+' · bound to bones':'Only the skeleton is available for this model.');$('model').value=skeleton.id;setClipOptions(skeleton.id,data.clip||$('clip').value);$('boneCount').textContent=skeleton.bones.length;$('fixture').hidden=skeleton.id!=='dachshund.v1';source=kind;$('source').textContent=kind==='fixture'?'FIXTURE · predefined':kind==='assistant_llm'?'LLM · authored in chat':kind==='llm'?'LLM · API response':'JSON · manual';$('bones').textContent='Edges and zones:\n'+skeleton.edges.map(e=>`${e.id}: ${e.start} → ${e.end}; zone ${e.safe_radius} m`).join('\n')+'\n\nBones:\n'+skeleton.bones.map(b=>`${b.id} ← ${b.parent||'—'}\n  XYZ: ${JSON.stringify(b.limits)}`).join('\n');$('actions').replaceChildren();animation.actions.forEach(a=>{const b=document.createElement('button');b.textContent=a.label;b.title=`Frames ${a.start}–${a.end}`;b.onclick=()=>{pause();seek(a.start);};$('actions').append(b);});errors([]);showSafety();$('metrics').textContent=kind==='assistant_llm'?'Plan and poses authored by an LLM in chat · no API':data.provider?`Model: ${data.provider.model}; tokens: ${data.provider.usage?.total_tokens??'—'}`:'Deterministic computation · no random numbers';seek(0);}
async function load(endpoint){const ticket=++loadRequest;pause();try{const d=await api(endpoint||'/api/animation?skeleton_id='+encodeURIComponent($('model').value||'dachshund.v1')+'&clip='+encodeURIComponent($('clip').value||'basic'));if(ticket!==loadRequest)return;$('scenario').value=d.scenario||'';accept(d,d.source);}catch(e){if(ticket===loadRequest)errors([{path:'network',message:e.message}]);}}
function setClipOptions(model,selected='basic'){
 const clips=catalog.find(m=>m.id===model)?.clips||[];$('clip').replaceChildren();
 for(const c of clips){const option=document.createElement('option');option.value=c.id;option.textContent=c.name;$('clip').append(option);}
 $('clip').value=clips.some(c=>c.id===selected)?selected:'basic';$('clipField').hidden=clips.length<2;
}
$('model').onchange=()=>{setClipOptions($('model').value);load();};
$('clip').onchange=()=>load();
function seek(n){frame=Math.max(0,Math.min(59,n));$('timeline').value=frame;$('time').textContent=`${String(frame).padStart(2,'0')} / 59 · ${(frame/12).toFixed(3)} s`;const a=animation?.actions.filter(a=>a.start<=frame&&a.end>=frame).at(-1);$('action').textContent=a?.label||'Pose';[...$('actions').children].forEach((b,i)=>b.classList.toggle('active',animation.actions[i]===a));draw();}
function project(v){const x=v[0],y=v[1]-(skeleton?.view?.target_y??.9),z=v[2],xx=x*Math.cos(yaw)-z*Math.sin(yaw),zz=x*Math.sin(yaw)+z*Math.cos(yaw),yy=y*Math.cos(pitch)-zz*Math.sin(pitch),depth=y*Math.sin(pitch)+zz*Math.cos(pitch),scale=(skeleton?.view?.focal||560)/(8-depth);return [256+xx*scale,266-yy*scale,depth];}
function line(a,b,color,width){const p=project(a),q=project(b);ctx.beginPath();ctx.moveTo(p[0],p[1]);ctx.lineTo(q[0],q[1]);ctx.strokeStyle=color;ctx.lineWidth=width;ctx.stroke();}
function showSafety(){
 $('play').disabled=!!safety&&!safety.valid;
 if(!safety)return;
 if(safety.valid){$('validation').textContent+=` · Safety zones: ${safety.checked_poses} poses without conflicts`;return;}
 $('validation').className='error';$('validation').textContent='Volume constraints violated. Playback is blocked; frames remain available for inspection.';
 const groups=new Map();for(const v of safety.violations){const key=v.elements.join(' / ');if(!groups.has(key))groups.set(key,[]);groups.get(key).push(v);}
 for(const [key,vs] of groups){const button=document.createElement('button');button.textContent=`${key}: frames ${vs[0].frame}–${vs.at(-1).frame}, envelope penetration up to ${(Math.max(...vs.map(v=>v.penetration))*1000).toFixed(1)} mm`;button.style.display='block';button.style.marginTop='8px';button.onclick=()=>{pause();seek(Math.floor(vs[0].frame));};$('validation').append(button);}
}
function draw(){
 if(primitiveView)primitiveView.clear();
 ctx.clearRect(0,0,512,512);for(let i=-5;i<=5;i++){line([i,0,-4],[i,0,4],'#282620',1);line([-5,0,i],[5,0,i],'#282620',1);}
 line([0,0,0],[1,0,0],'#af6464',2);line([0,0,0],[0,1,0],'#72ad7e',2);line([0,0,0],[0,0,1],'#6a93cf',2);
 if(!frames.length)return;
 if($('layer').value==='primitives'&&primitiveView&&skeleton.primitives?.length&&!$('safezones').checked){primitiveView.render(skeleton,frames[frame],rotations[frame],yaw,pitch);return;}
 const pose=frames[frame],pixels=ctx.getImageData(0,0,512,512),depth=new Float32Array(512*512);depth.fill(-Infinity);
 const conflicts=new Set((safety?.violations||[]).filter(v=>Math.floor(v.frame)===frame).flatMap(v=>v.elements));
 function segment(a,b,r,color){
  const p=project(a),q=project(b),dx=q[0]-p[0],dy=q[1]-p[1],len=dx*dx+dy*dy;
  const x0=Math.max(0,Math.floor(Math.min(p[0],q[0])-r)),x1=Math.min(511,Math.ceil(Math.max(p[0],q[0])+r));
  const y0=Math.max(0,Math.floor(Math.min(p[1],q[1])-r)),y1=Math.min(511,Math.ceil(Math.max(p[1],q[1])+r));
  for(let y=y0;y<=y1;y++)for(let x=x0;x<=x1;x++){
   const t=len?Math.max(0,Math.min(1,((x+.5-p[0])*dx+(y+.5-p[1])*dy)/len)):0;
   const distance=(x+.5-p[0]-t*dx)**2+(y+.5-p[1]-t*dy)**2;if(distance>r*r)continue;
   // Perspective-correct depth per pixel, not ordering by bone endpoints.
   const z=8-1/((1-t)/(8-p[2])+t/(8-q[2])),index=y*512+x;
   if(z<depth[index])continue;depth[index]=z;
   const n=index*4;pixels.data[n]=color[0];pixels.data[n+1]=color[1];pixels.data[n+2]=color[2];pixels.data[n+3]=255;
  }
 }
 for(const e of skeleton.edges){
  const color=conflicts.has(e.id)?[255,100,100]:e.id.includes('tail')?[212,175,55]:/head|ear|nose/.test(e.id)?[237,184,125]:[167,200,232];
  const p=pose[e.start],q=pose[e.end],scale=(skeleton.view?.focal||560)/(8-(project(p)[2]+project(q)[2])/2);
  segment(p,q,$('safezones').checked?e.safe_radius*scale:2,color);
  if(!$('safezones').checked)segment(q,q,3.5,color);
 }
 ctx.putImageData(pixels,0,0);
}
$('safezones').onchange=draw;$('layer').onchange=draw;
$('fixture').onclick=()=>load('/api/fixture');
$('compile').onclick=async()=>{pause();try{const parsed=JSON.parse($('json').value);accept(await api('/api/compile',parsed),'manual');}catch(e){frames=[];draw();errors([{path:'JSON',message:e.message}]);}};
$('generate').onclick=async()=>{pause();$('generate').disabled=true;$('availability').textContent='LLM: anatomy plan, then key poses…';try{accept(await api('/api/generate',{scenario:$('scenario').value,skeleton_id:$('model').value}),'llm');}catch(e){errors([{path:'llm',message:e.message}]);}finally{$('generate').disabled=false;$('availability').textContent='LLM: server-side OpenAI integration. The fixture is available separately.';}};
$('play').onclick=()=>{if(playing){pause();return;}if(!frames.length)return;if(frame===59)seek(0);playing=true;startFrame=frame;epoch=performance.now();$('play').textContent='Pause';};
$('prev').onclick=()=>{pause();seek(frame-1);};$('next').onclick=()=>{pause();seek(frame+1);};$('timeline').oninput=e=>{pause();seek(+e.target.value);};$('reset').onclick=()=>{yaw=defaultCamera.yaw;pitch=defaultCamera.pitch;draw();};
$('scene').onpointerdown=e=>{drag=[e.clientX,e.clientY];$('scene').setPointerCapture(e.pointerId);};$('scene').onpointermove=e=>{if(!drag)return;yaw+=(e.clientX-drag[0])*.009;pitch=Math.max(-1,Math.min(1,pitch+(e.clientY-drag[1])*.006));drag=[e.clientX,e.clientY];draw();};$('scene').onpointerup=$('scene').onpointercancel=()=>drag=null;
function tick(now){if(playing){const elapsed=startFrame+Math.floor((now-epoch)*12/1000);if(elapsed>=60){seek(59);pause();}else if(frame!==elapsed%60)seek(elapsed%60);}requestAnimationFrame(tick);}requestAnimationFrame(tick);
for(const n of [0,12,24,36,48,59]){const s=document.createElement('span');s.textContent=n;$('ruler').append(s);}
api('/api/status').then(s=>{$('generate').disabled=!s.llm_available;$('availability').textContent=s.llm_available?'LLM connected · requests are sent only on button click':'For a new scenario without an API, use an LLM in chat. The API button requires OPENAI_API_KEY.';}).catch(e=>errors([{path:'network',message:e.message}]));
api('/api/models').then(d=>{catalog=d.models;for(const m of d.models){const option=document.createElement('option');option.value=m.id;option.textContent=m.name+' · '+m.bone_count+' bones';$('model').append(option);}const requested=new URLSearchParams(location.search).get('model');if(d.models.some(m=>m.id===requested))$('model').value=requested;setClipOptions($('model').value,new URLSearchParams(location.search).get('scene')||'basic');load();}).catch(e=>errors([{path:'models',message:e.message}]));
