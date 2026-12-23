import * as THREE from 'three';
import {Reflector} from 'three/addons/objects/Reflector.js';
import {EffectComposer} from 'three/addons/postprocessing/EffectComposer.js';
import {RenderPass} from 'three/addons/postprocessing/RenderPass.js';
import {UnrealBloomPass} from 'three/addons/postprocessing/UnrealBloomPass.js';
import {OutputPass} from 'three/addons/postprocessing/OutputPass.js';
import {RoomEnvironment} from 'three/addons/environments/RoomEnvironment.js';
import {toCreasedNormals} from 'three/addons/utils/BufferGeometryUtils.js';
const W=1920,H=1080,V3=THREE.Vector3,C=x=>new THREE.Color(x);
const clamp=(x,a=0,b=1)=>Math.min(b,Math.max(a,x)),ss=(a,b,x)=>{x=clamp((x-a)/(b-a));return x*x*(3-2*x)},lerp=(a,b,k)=>a+(b-a)*k;
let seed=7;const rnd=()=>{seed=(seed*16807)%2147483647;return seed/2147483647};
const r=new THREE.WebGLRenderer({antialias:true,alpha:true});r.setSize(W,H,false);r.toneMapping=THREE.ACESFilmicToneMapping;r.setClearColor(0,0);
const out=document.createElement('canvas');out.width=W;out.height=H;out.style.width='100vw';document.body.append(out);const g=out.getContext('2d');
const scene=new THREE.Scene(),cam=new THREE.PerspectiveCamera(40,W/H,.05,200);
const env=new THREE.PMREMGenerator(r).fromScene(new RoomEnvironment(),.04).texture;scene.environment=env;scene.fog=new THREE.FogExp2(0x050b18,.018);scene.background=C(0x050b18);
const hemi=new THREE.HemisphereLight(0x6f9cff,0x0a1020,.5),key=new THREE.DirectionalLight(0xa8c4ff,.9);key.position.set(-8,16,10);scene.add(hemi,key);
const comp=new EffectComposer(r,new THREE.WebGLRenderTarget(W,H,{type:THREE.HalfFloatType,samples:4}));comp.setPixelRatio(1);
const bloom=new UnrealBloomPass(new THREE.Vector2(W/2,H/2),.55,.55,.9);comp.addPass(new RenderPass(scene,cam));comp.addPass(bloom);comp.addPass(new OutputPass());
const tex=(w,h,f)=>{const c=document.createElement('canvas');c.width=w;c.height=h;f(c.getContext('2d'),w,h);const t=new THREE.CanvasTexture(c);t.colorSpace=THREE.SRGBColorSpace;t.anisotropy=8;return t};
const rad=tex(256,256,(x)=>{const q=x.createRadialGradient(128,128,0,128,128,128);q.addColorStop(0,'rgba(255,255,255,1)');q.addColorStop(.35,'rgba(255,255,255,.42)');q.addColorStop(.7,'rgba(255,255,255,.09)');q.addColorStop(1,'rgba(255,255,255,0)');x.fillStyle=q;x.fillRect(0,0,256,256)});
// floor
const fu={color:{value:null},tDiffuse:{value:null},textureMatrix:{value:null},day:{value:0}};
const floor=new Reflector(new THREE.PlaneGeometry(90,90),{textureWidth:W,textureHeight:H,clipBias:.002,shader:{name:'F',uniforms:fu,
vertexShader:`uniform mat4 textureMatrix;varying vec4 u;varying vec3 w;void main(){u=textureMatrix*vec4(position,1.);w=(modelMatrix*vec4(position,1.)).xyz;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}`,
fragmentShader:`uniform sampler2D tDiffuse;uniform float day;varying vec4 u;varying vec3 w;
float h(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5);}float n(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h(i),h(i+vec2(1,0)),f.x),mix(h(i+vec2(0,1)),h(i+vec2(1,1)),f.x),f.y);}
void main(){float nz=n(w.xz*.7)*.5+n(w.xz*3.)*.3+n(w.xz*11.)*.2;vec2 q=u.xy/u.w;vec3 s=vec3(0);float tw=0.;for(int i=-4;i<=4;i++)for(int j=-1;j<=1;j++){float k=exp(-float(i*i)*.12);s+=min(texture2D(tDiffuse,q+vec2(float(j)*.0012,float(i)*.0035)).rgb,vec3(3.))*k;tw+=k;}s/=tw;
vec3 v=normalize(cameraPosition-w);float fr=.16+.6*pow(1.-max(v.y,0.),3.);
float pool=0.;for(int i=-1;i<=1;i++){pool+=exp(-pow((w.x-float(i)*11.)/4.5,2.));}
vec3 base=mix(vec3(.011,.018,.034)+vec3(.012,.022,.045)*pool,vec3(.2,.16,.125)+vec3(.12,.075,.035)*pool,day)*(.72+.5*nz);
vec2 jt=abs(fract(w.xz/6.)-.5);base*=1.-.45*smoothstep(.494,.499,max(jt.x,jt.y));
vec3 c=base+s*fr*(.65+.5*nz);float d=length(cameraPosition-w);float f=1.-exp(-pow(d*mix(.018,.012,day),2.));c=mix(c,mix(vec3(.0015,.0033,.0091),vec3(.55,.33,.18),day),f);gl_FragColor=vec4(c,1.);}`}});
floor.material.uniforms.day={value:0};floor.rotation.x=-Math.PI/2;scene.add(floor);
// helpers
const std=(c,ro=.5,m=0,o={})=>new THREE.MeshStandardMaterial({color:c,roughness:ro,metalness:m,...o});
const box=(p,w,h,d,x,y,z,m)=>{const a=new THREE.Mesh(new THREE.BoxGeometry(w,h,d),m);a.position.set(x,y,z);p.add(a);return a};
const glowM=c=>new THREE.MeshBasicMaterial({map:rad,color:c,transparent:true,blending:THREE.AdditiveBlending,depthWrite:false,fog:false});
function rr(w,d,h,rad,b=.03){const s=new THREE.Shape(),x=w/2-b,y=d/2-b,q=rad;s.moveTo(-x+q,-y);s.lineTo(x-q,-y);s.quadraticCurveTo(x,-y,x,-y+q);s.lineTo(x,y-q);s.quadraticCurveTo(x,y,x-q,y);s.lineTo(-x+q,y);s.quadraticCurveTo(-x,y,-x,y-q);s.lineTo(-x,-y+q);s.quadraticCurveTo(-x,-y,-x+q,-y);const e=new THREE.ExtrudeGeometry(s,{depth:h-2*b,bevelEnabled:true,bevelSize:b,bevelThickness:b,bevelSegments:4,curveSegments:10});e.rotateX(-Math.PI/2);e.translate(0,b,0);return toCreasedNormals(e,.7)}
// robots
const N=112,inst=[];const im=(geo,mat)=>{const m=new THREE.InstancedMesh(geo,mat,N);m.frustumCulled=false;scene.add(m);inst.push(m);return m};
const cyl=(a,h,y,z=0)=>{const q=new THREE.CylinderGeometry(a,a,h,28);q.translate(0,y,z);return q};
const gt=(q,y,z=0,x=0)=>{q.translate(x,y,z);return q};
im(gt(rr(1.12,1.42,.2,.3),.05),std(0x1c2026,.45,.4));
im(gt(rr(1.2,1.5,.22,.34,.07),.27),std(0xe9edf2,.3,.05));
im(gt(rr(.86,1.1,.045,.22,.015),.485),std(0x15181d,.22,.5));
im(cyl(.17,.12,.58,-.36),std(0x0d0f12,.15,.6));
im(cyl(.175,.018,.60,-.36),std(0x9aa4b2,.2,.9));
im(gt(new THREE.BoxGeometry(.5,.07,.03),.375,-.75),std(0x050608,.08,.3));
const led=im(gt(rr(1.215,1.515,.045,.34,.012),.237),new THREE.MeshBasicMaterial({color:0xffffff}));
const sg=new THREE.PlaneGeometry(1,1);sg.rotateX(-Math.PI/2);
const sh=im(sg.clone().scale(2.3,1,2.6).translate(0,.008,0),new THREE.MeshBasicMaterial({map:rad,color:0,transparent:true,opacity:.95,depthWrite:false}));
const gl=im(sg.clone().scale(4.2,1,4.5).translate(0,.014,0),glowM(0xffffff));
const BL=C(0x1a6bff),RD=C(0xff1a22),GR=C(0x12e070),OFF=C(0x05070a);const _m=new THREE.Matrix4(),_q=new THREE.Quaternion(),_c=new THREE.Color(),Y=new V3(0,1,0),one=new V3(1,1,1);
function setRobots(a){inst.forEach(m=>m.count=a.length);a.forEach((b,i)=>{_m.compose(new V3(b.x,0,b.z),_q.setFromAxisAngle(Y,b.h||0),one);inst.forEach(m=>m.setMatrixAt(i,_m));const k=b.k??1;led.setColorAt(i,_c.copy(OFF).lerp(b.c,k).multiplyScalar(1+2.4*k));gl.setColorAt(i,_c.copy(b.c).multiplyScalar(.5*k*(b.gk??1)))});inst.forEach(m=>m.instanceMatrix.needsUpdate=true);led.instanceColor.needsUpdate=gl.instanceColor.needsUpdate=true}
const grid=[];for(let j=0;j<10;j++)for(let i=0;i<10;i++)grid.push({x:(i-4.5)*2.6,z:11-j*2.5});
// building
const wallM=std(0x27303f,.85),dark=std(0x10151e,.6,.3),yel=std(0xd9a21b,.6);
box(scene,60,11,.4,0,5.5,-24.4,wallM);box(scene,.4,11,60,-27,5.5,0,wallM);box(scene,.4,11,60,27,5.5,0,wallM);const ceil=new THREE.Group();scene.add(ceil);box(ceil,60,.3,60,0,11.2,0,dark);
for(let i=-5;i<=5;i++)box(scene,.25,11,.3,i*5.2+2.6,5.5,-24.1,dark);for(let i=-4;i<=4;i++)box(ceil,54,.35,.25,0,10.7,i*6,dark);
const strip=new THREE.MeshBasicMaterial({color:0x9fc0ff});for(const x of[-11,0,11])for(let z=-18;z<=20;z+=6)box(ceil,.22,.06,3.4,x,10.35,z,strip);
const winM=new THREE.MeshBasicMaterial({color:0x0a1a38,fog:false});for(let i=-5;i<5;i++)box(scene,3.6,2.3,.1,i*5.2+5.2,8.3,-24.12,winM);
const sign=(s,bg,fg,w=512,h=256)=>new THREE.MeshBasicMaterial({map:tex(w,h,(x)=>{x.fillStyle=bg;x.fillRect(0,0,w,h);x.fillStyle=fg;x.font=`800 ${h*.72}px "Helvetica Neue"`;x.textAlign='center';x.textBaseline='middle';x.fillText(s,w/2,h*.54)})});
function door(x,s,open){const f=std(0x3b4658,.5,.5);box(scene,.25,3.6,.5,x-1.95,1.8,-24,f);box(scene,.25,3.6,.5,x+1.95,1.8,-24,f);box(scene,4.15,.28,.5,x,3.7,-24,f);if(open){box(scene,3.65,3.5,.06,x,1.75,-24.16,new THREE.MeshBasicMaterial({color:0x123a7a}));}else{for(let i=0;i<7;i++)box(scene,3.65,.46,.12,x,.26+i*.5,-24.08,std(i%2?0x465268:0x404b60,.45,.5));}
const p=new THREE.Mesh(new THREE.PlaneGeometry(1.5,1.1),sign(s,'#e8eef8','#0a1428',330,242));p.position.set(x,4.6,-23.9);scene.add(p);for(const k of[-1.95,1.95])for(let i=0;i<4;i++)box(scene,.27,.28,.52,x+k,.2+i*.56,-23.98,yel)}
door(0,'B');door(12,'C',true);
{const x=-12,red=std(0x7c8797,.45,.4);box(scene,2.9,3,.3,x,1.5,-24.1,std(0x3b4658,.5,.5));for(const k of[-.66,.66]){box(scene,1.26,2.8,.12,x+k,1.4,-23.9,red);box(scene,.95,.09,.12,x+k,1.15,-23.78,std(0xc6ccd4,.25,.8))}
const p=new THREE.Mesh(new THREE.PlaneGeometry(2.1,.75),sign('EXIT','#05a653','#ffffff',600,214));p.position.set(x,3.6,-23.85);scene.add(p);const q=new THREE.Mesh(new THREE.PlaneGeometry(7,5),glowM(0x0a6a3a));q.position.set(x,3.5,-23.8);scene.add(q);
for(let i=0;i<9;i++){const a=box(scene,.28,.006,.9,x-2+i*.5,.012,-21.9,yel);a.rotation.y=.6}}
// racks
{const ups=[],bms=[],bx=[];for(const x of[-23.5,-19.5,-16,16,19.5,23.5])for(let z=-20;z<21;z+=3.2){for(const a of[-.6,.6])ups.push([x+a,3.6,z]);for(let l=0;l<4;l++){bms.push([x,.35+l*1.9,z+1.6]);for(let k=0;k<2;k++)if(rnd()>.14)bx.push([x,.42+l*1.9,z+.85+k*1.5,.9+rnd()*.2,.8+rnd()*.65,1+rnd()*.3,rnd()])}}
const mk=(a,geo,m,f)=>{const q=new THREE.InstancedMesh(geo,m,a.length);a.forEach((b,i)=>f(q,b,i));q.frustumCulled=false;scene.add(q)};const u=new THREE.BoxGeometry(1,1,1);
mk(ups,u,std(0x1d3f8a,.5,.4),(q,b,i)=>q.setMatrixAt(i,_m.compose(new V3(...b),_q.identity(),new V3(.1,7.2,.1))));
mk(bms,u,std(0xb5581c,.5,.3),(q,b,i)=>q.setMatrixAt(i,_m.compose(new V3(...b),_q.identity(),new V3(1.3,.12,3.15))));
mk(bx,u,std(0xffffff,.85),(q,b,i)=>{q.setMatrixAt(i,_m.compose(new V3(b[0],b[1]+b[4]/2,b[2]),_q.identity(),new V3(b[3],b[4],b[5])));q.setColorAt(i,C(b[6]>.75?0x6f7d92:0x8a6a48).multiplyScalar(.65+b[6]*.5))})}
// obstacles
const cardT=tex(256,256,x=>{x.fillStyle='#b98d5d';x.fillRect(0,0,256,256);for(let i=0;i<500;i++){x.fillStyle=`rgba(70,40,10,${rnd()*.09})`;x.fillRect(0,rnd()*256,256,1)}x.fillStyle='#d8c19a';x.fillRect(112,0,32,256);x.fillStyle='#5a3d1e';x.fillRect(22,190,54,5);x.fillRect(22,204,38,5)});
const card=std(0xffffff,.85,0,{map:cardT});const crates=new THREE.Group();scene.add(crates);
for(const[x,y,z,s,a]of[[-1.15,0,-22.3,1.15,.1],[.2,0,-22.1,1.3,-.16],[1.45,0,-22.5,1,.3],[-.5,1.2,-22.3,1,.35],[.65,1.31,-22.3,.8,-.2],[-1.6,0,-21.2,.7,.6],[1.2,0,-21.35,.62,-.5]]){const b=box(crates,s*1.1,s,s,x,y+s/2,z,card);b.rotation.y=a}
const pal=new THREE.Group(),wood=std(0xa67a48,.85);for(let i=0;i<7;i++)box(pal,2.5,.05,.23,0,.16,-.95+i*.317,wood);for(let i=0;i<5;i++)box(pal,2.5,.05,.23,0,-.06,-.9+i*.45,wood);for(const x of[-1.15,0,1.15])box(pal,.14,.18,2.1,x,.05,0,wood);pal.position.set(-12.1,1.02,-22.75);pal.rotation.set(1.08,.1,.1);scene.add(pal);
{const b=box(scene,.95,.75,.8,-10.75,.375,-21.9,card);b.rotation.y=.5;const c=box(scene,.7,.55,.6,-13.5,.275,-21.7,card);c.rotation.y=-.5}
// docks
const docks=new THREE.Group();scene.add(docks);const dm=std(0x2a3342,.5,.4);for(const p of grid){const a=new THREE.Mesh(rr(1.5,1.85,.02,.3,.005),dm);a.position.set(p.x,0,p.z);docks.add(a);box(docks,.7,.55,.16,p.x,.27,p.z-1.0,dm)}
// network
const edges=[];for(let j=0;j<10;j++)for(let i=0;i<10;i++){const a=grid[j*10+i];if(i<9)edges.push([a,grid[j*10+i+1]]);if(j<9)edges.push([a,grid[j*10+i+10]])}
const net=new THREE.InstancedMesh(new THREE.BoxGeometry(1,.012,.045),new THREE.MeshBasicMaterial({transparent:true,blending:THREE.AdditiveBlending,depthWrite:false,fog:false}),edges.length);net.frustumCulled=false;scene.add(net);
edges.forEach(([a,b],i)=>{const dx=b.x-a.x,dz=b.z-a.z;net.setMatrixAt(i,_m.compose(new V3((a.x+b.x)/2,.66,(a.z+b.z)/2),_q.setFromAxisAngle(Y,Math.atan2(-dz,dx)),new V3(Math.hypot(dx,dz),1,1)));net.setColorAt(i,C(0))});
const ring=new THREE.Mesh(sg,new THREE.MeshBasicMaterial({map:tex(1024,1024,x=>{const q=x.createRadialGradient(512,512,330,512,512,510);q.addColorStop(0,'rgba(255,255,255,0)');q.addColorStop(.85,'rgba(255,255,255,.4)');q.addColorStop(.95,'rgba(255,255,255,1)');q.addColorStop(1,'rgba(255,255,255,0)');x.fillStyle=q;x.fillRect(0,0,1024,1024)}),color:0x2d7dff,transparent:true,blending:THREE.AdditiveBlending,depthWrite:false,fog:false}));ring.position.y=.03;scene.add(ring);
// sunbeams
const beams=new THREE.Group(),bt=tex(64,256,x=>{const q=x.createLinearGradient(0,0,0,256);q.addColorStop(0,'rgba(255,200,130,.55)');q.addColorStop(1,'rgba(255,180,100,0)');x.fillStyle=q;x.fillRect(0,0,64,256)});for(let i=-5;i<5;i++){const p=new THREE.Mesh(new THREE.PlaneGeometry(3.6,19),new THREE.MeshBasicMaterial({map:bt,transparent:true,opacity:.3,blending:THREE.AdditiveBlending,depthWrite:false,side:THREE.DoubleSide,fog:false}));p.position.set(i*5.2+5.2,4.2,-15.6);p.rotation.x=-1.12;beams.add(p)}scene.add(beams);
function day(d){floor.material.uniforms.day.value=d;hemi.intensity=d?.75:.5;hemi.color.set(d?0xffd9b0:0x6f9cff);hemi.groundColor.set(d?0x6a4a34:0x0a1020);key.color.set(d?0xffc58a:0xa8c4ff);key.intensity=d?1.1:.9;key.position.set(d?4:-8,d?10:16,d?-16:10);scene.environmentIntensity=d?.32:.22;scene.fog.color.set(d?0xc59a77:0x050b18);scene.fog.density=d?.012:.018;scene.background.copy(scene.fog.color);winM.color.set(d?0xffd6a0:0x0a1a38).multiplyScalar(d?2.2:1);beams.visible=!!d;docks.visible=!!d;strip.color.set(d?0xffe9cc:0x9fc0ff);bloom.strength=d?.22:.55;bloom.threshold=d?1.3:.9}
// foreground scenes
const bed=new THREE.Scene();bed.environment=env;bed.environmentIntensity=.035;bed.background=C(0x03060d);
const bh=new THREE.HemisphereLight(0x5577bb,0x05070c,.35),moon=new THREE.DirectionalLight(0x7fa5ff,.55);moon.position.set(-3,4,-2);const pl=new THREE.PointLight(0xa9c6ff,0,6,1.6);pl.position.set(0,.6,.1);bed.add(bh,moon,pl);
const woodT=tex(1024,512,(x,w,h)=>{x.fillStyle='#5d4029';x.fillRect(0,0,w,h);for(let i=0;i<420;i++){x.strokeStyle=`rgba(${rnd()>.5?'25,12,4':'150,105,65'},${rnd()*.16})`;x.lineWidth=1+rnd()*2;x.beginPath();let y=rnd()*h;x.moveTo(0,y);x.bezierCurveTo(w*.3,y+rnd()*14-7,w*.7,y+rnd()*14-7,w,y+rnd()*10-5);x.stroke()}});
{const t=new THREE.Mesh(rr(4.2,2.6,.12,.18,.03),std(0x8a7768,.45,0));t.position.y=-.12;bed.add(t);const t2=new THREE.Mesh(new THREE.PlaneGeometry(4,2.4),std(0xffffff,.42,0,{map:woodT}));t2.rotation.x=-Math.PI/2;t2.position.y=.002;bed.add(t2);
const s=new THREE.Mesh(new THREE.SphereGeometry(1,48,32),std(0xaebbd0,.95));s.scale.set(2.3,.5,1.1);s.position.set(.6,-.25,-2.7);bed.add(s);const d=new THREE.Mesh(new THREE.SphereGeometry(1,48,32),std(0x55698c,.95));d.scale.set(4,.8,1.6);d.position.set(3.6,-.9,-1.9);bed.add(d);
const lb=new THREE.Mesh(new THREE.CylinderGeometry(.34,.38,.07,40),std(0xb08a52,.25,.8));lb.position.set(-1.35,.035,-.55);const ls=new THREE.Mesh(new THREE.CylinderGeometry(.03,.03,1.4,16),std(0xb08a52,.25,.8));ls.position.set(-1.35,.7,-.55);bed.add(lb,ls);
const gg=new THREE.Mesh(new THREE.CylinderGeometry(.17,.145,.42,40,1,true),new THREE.MeshPhysicalMaterial({color:0xbfd6ff,roughness:.05,transparent:true,opacity:.28,side:THREE.DoubleSide}));gg.position.set(1.2,.21,-.5);const wt=new THREE.Mesh(new THREE.CylinderGeometry(.155,.145,.26,40),new THREE.MeshPhysicalMaterial({color:0x88aadd,roughness:.02,transparent:true,opacity:.35}));wt.position.set(1.2,.14,-.5);bed.add(gg,wt)}
const F=(x,s,w=700)=>x.font=`${w} ${s}px "Helvetica Neue"`;const RR=(x,a,b,w,h,q)=>{x.beginPath();x.roundRect(a,b,w,h,q)};
function mark(x,cx,cy,s){x.save();x.translate(cx,cy);const q=x.createLinearGradient(-s,-s,s,s);q.addColorStop(0,'#7db4ff');q.addColorStop(1,'#1a6bff');x.fillStyle=q;x.beginPath();x.arc(0,0,s,-.95,2.52,false);x.arc(s*.42*-1,-s*.36,s*.83,2.15,-.62,true);x.closePath();x.fill();x.fillStyle='#fff';x.beginPath();x.arc(-s*.28,-s*.28,s*.2,0,7);x.fill();x.restore()}
const phT=tex(1240,620,(x,w,h)=>{const q=x.createLinearGradient(0,0,w,h);q.addColorStop(0,'#0c1d42');q.addColorStop(1,'#16356f');x.fillStyle=q;x.fillRect(0,0,w,h);x.textAlign='center';x.fillStyle='#fff';F(x,120,300);x.fillText('02:10',w/2,160);x.fillStyle='rgba(240,245,255,.96)';RR(x,50,235,w-100,310,44);x.fill();mark(x,165,390,58);x.textAlign='left';x.fillStyle='#55627a';F(x,38,600);x.fillText('NightShift',270,310);x.textAlign='right';x.fillText('now',w-95,310);x.textAlign='left';x.fillStyle='#d3121b';F(x,76,800);x.fillText('Fire exit blocked.',270,398);x.fillStyle='#0b1424';F(x,64,600);x.fillText('Action needed.',270,484)});
const phone=new THREE.Group();{const b=new THREE.Mesh(rr(1.72,.9,.075,.11,.02),std(0x14171d,.25,.8));const s=new THREE.Mesh(new THREE.PlaneGeometry(1.6,.8),new THREE.MeshBasicMaterial({map:phT,toneMapped:false}));s.rotation.x=-Math.PI/2;s.position.y=.078;phone.add(b,s);phone.scr=s;phone.position.set(0,0,.12);phone.rotation.y=.09;bed.add(phone)}
const tabS=new THREE.Scene();tabS.environment=env;tabS.environmentIntensity=.55;const tk=new THREE.DirectionalLight(0xffc890,2.2);tk.position.set(3,4,-2);tabS.add(tk,new THREE.HemisphereLight(0xffe2c4,0x6a4a34,1));
const rp=tex(1600,1100,(x,w,h)=>{x.fillStyle='#f5f7fb';x.fillRect(0,0,w,h);mark(x,110,105,42);x.fillStyle='#0b1424';F(x,62,800);x.fillText('Morning report',180,127);x.fillStyle='#69758b';F(x,38,500);x.textAlign='right';x.fillText('Night shift · 100 robots',w-70,122);x.textAlign='left';
[['Needs you','1','#e02530','Fire exit: move the fallen pallet'],['Solved','1','#0aa657','Door B blocked: 12 robots rerouted'],['Robots to watch','1','#1a6bff','Robot 27: check after exit stop']].forEach(([a,n,c,d],i)=>{const y=195+i*292;x.fillStyle='#fff';RR(x,60,y,w-120,262,30);x.fill();x.strokeStyle='#dde3ee';x.lineWidth=3;x.stroke();x.fillStyle=c;RR(x,60,y,20,262,[30,0,0,30]);x.fill();F(x,78,800);x.fillText(a,130,y+112);x.fillStyle='#2b3750';F(x,52,500);x.fillText(d,130,y+196);x.fillStyle=c;x.beginPath();x.arc(w-190,y+131,68,0,7);x.fill();x.fillStyle='#fff';x.textAlign='center';F(x,82,800);x.fillText(n,w-190,y+161);x.textAlign='left'})});
const tab=new THREE.Group();{const b=new THREE.Mesh(rr(3.4,2.4,.09,.14,.025),std(0x22262d,.3,.7));const s=new THREE.Mesh(new THREE.PlaneGeometry(3.2,2.2),new THREE.MeshBasicMaterial({map:rp,toneMapped:false,color:0xf4f4f4}));s.rotation.x=-Math.PI/2;s.position.y=.094;tab.add(b,s);tab.rotation.x=1.22;tab.position.set(-.25,1.17,0);tabS.add(tab);
const dk=new THREE.Mesh(new THREE.BoxGeometry(14,.2,4),std(0xffffff,.45,0,{map:woodT}));dk.position.set(0,-.1,.4);tabS.add(dk);
const mg=new THREE.Group(),mm=std(0x17356e,.28);const c=new THREE.Mesh(new THREE.CylinderGeometry(.36,.33,.82,48,1,true),std(0x17356e,.28,0,{side:THREE.DoubleSide}));c.position.y=.41;const cf=new THREE.Mesh(new THREE.CircleGeometry(.345,40),std(0x2a1408,.15));cf.rotation.x=-Math.PI/2;cf.position.y=.72;const hd=new THREE.Mesh(new THREE.TorusGeometry(.22,.055,16,40),mm);hd.position.set(.42,.42,0);mg.add(c,cf,hd);mg.position.set(2.35,0,.55);mg.rotation.y=-.35;tabS.add(mg)}
// 2D
function caption(s,t,a,b,cx=W/2,y=945,size=84){const k=ss(a,a+.3,t)*(1-ss(b-.25,b,t));if(k<=0)return;g.save();g.globalAlpha=k;F(g,size,800);g.textAlign='center';g.fillStyle='#fff';g.shadowColor='rgba(0,5,20,.9)';g.shadowBlur=28;const yy=y+(1-ss(a,a+.45,t))*18;g.fillText(s,cx,yy);g.fillText(s,cx,yy);g.restore()}
const shade=(a)=>{const q=g.createLinearGradient(0,640,0,H);q.addColorStop(0,'rgba(2,6,16,0)');q.addColorStop(1,`rgba(2,6,16,${a})`);g.fillStyle=q;g.fillRect(0,640,W,H-640)};
const view=(p,l,f=40)=>{cam.fov=f;cam.position.set(...p);cam.up.set(0,1,0);cam.lookAt(...l);cam.clearViewOffset();cam.updateProjectionMatrix()};
const mix3=(a,b,k)=>a.map((v,i)=>lerp(v,b[i],k));
const draw=()=>{comp.render();g.drawImage(r.domElement,0,0)};
const PX=19.2,mx=x=>W/2+x*PX,my=z=>H/2+z*PX;
const al=[];for(let i=0;i<40;i++){const a=rnd()*6.28,q=2+Math.sqrt(rnd())*8.5;al.push({x:Math.cos(a)*q*1.35,z:-17.5+Math.abs(Math.sin(a))*q-2,d:rnd()*.5,s:rnd()*.7})}
function map(t){const z=1+.22*ss(11.3,13.5,t);g.save();g.fillStyle='#040a17';g.fillRect(0,0,W,H);g.translate(W/2,70);g.scale(z,z);g.translate(-W/2,-70);
g.strokeStyle='rgba(60,110,200,.13)';g.lineWidth=1;for(let i=-30;i<=30;i++){g.beginPath();g.moveTo(mx(i*2),0);g.lineTo(mx(i*2),H);g.stroke();g.beginPath();g.moveTo(0,my(i*2));g.lineTo(W,my(i*2));g.stroke()}
g.strokeStyle='#3d6fc4';g.lineWidth=3;g.strokeRect(mx(-27),my(-24.2),54*PX,48.4*PX);g.fillStyle='rgba(50,95,180,.28)';for(const x of[-23.5,-19.5,-16,16,19.5,23.5]){RR(g,mx(x)-13,my(-20),26,41*PX,5);g.fill()}
for(const[x,s,c]of[[-12,'EXIT','#17c873'],[0,'Door B','#ff3b44'],[12,'Door C','#4d93ff']]){g.fillStyle=c;g.fillRect(mx(x)-38,my(-24.2)-5,76,10);F(g,21,700);g.textAlign='center';g.fillText(s,mx(x),my(-24.2)-15)}
g.fillStyle='#4d93ff';g.shadowColor='#2d7dff';g.shadowBlur=16;for(const p of grid){g.beginPath();g.arc(mx(p.x),my(p.z),6.5,0,7);g.fill()}
const k0=ss(13.2,13.7,t);g.shadowColor='#ff2a33';for(const a of al){const ap=ss(11.2+a.s,11.4+a.s,t),k=ss(12.3+a.d,13.1+a.d,t);if(ap<=0||k0>=1)continue;g.globalAlpha=ap*(1-k0);g.fillStyle='#ff3b44';g.beginPath();g.arc(lerp(mx(a.x),mx(0),k),lerp(my(a.z),my(-20.5),k),8*(1.6-.6*ap),0,7);g.fill()}
if(k0>0){g.globalAlpha=k0;const p=(t*1.1)%1;g.strokeStyle=`rgba(255,59,68,${1-p})`;g.lineWidth=4;g.beginPath();g.arc(mx(0),my(-20.5),24+p*46,0,7);g.stroke();g.fillStyle='#ff3b44';g.beginPath();g.arc(mx(0),my(-20.5),25,0,7);g.fill();g.shadowBlur=0;g.fillStyle='#fff';F(g,30,800);g.textAlign='center';g.fillText('1',mx(0),my(-20.5)+11)}
g.restore();g.globalAlpha=1;
const card=(x,n,l,c,k)=>{if(k<=0)return;g.globalAlpha=k;g.fillStyle='rgba(9,20,44,.94)';RR(g,x,330,350,250,26);g.fill();g.strokeStyle=c;g.lineWidth=3;g.stroke();g.fillStyle=c;F(g,130,800);g.textAlign='center';g.fillText(n,x+175,470);g.fillStyle='#dce8ff';F(g,42,600);g.fillText(l,x+175,538);g.globalAlpha=1};
card(60,String(Math.round(40*ss(11.2,12.05,t))),'alerts','#ff5a62',ss(11.1,11.4,t));card(W-410,'1','incident','#4d93ff',ss(13.2,13.6,t))}
function panel(t){const k=ss(15,15.35,t);g.save();g.translate(-640*(1-k),0);g.fillStyle='#060d1d';g.fillRect(0,0,640,H);g.fillStyle='#2d7dff';g.fillRect(637,0,3,H);mark(g,92,122,32);g.fillStyle='#fff';F(g,46,800);g.textAlign='left';g.fillText('NightShift agent',146,138);
[['Door B blocked',15.5,'#ff3b44','!'],['Reroute 12 robots',16.5,'#2d7dff','→'],['Solved',18.5,'#12c768','✓']].forEach(([s,a,c,ic],i)=>{const q=ss(a,a+.3,t),y=240+i*215;if(i<2){g.fillStyle='#1b2a4a';g.fillRect(111,y+150,4,65)}g.globalAlpha=.28+.72*q;g.fillStyle=q>.5?'#0f2045':'#0a142b';RR(g,48,y,544,150,26);g.fill();g.strokeStyle=q>.5?c:'#22335a';g.lineWidth=3;g.stroke();g.fillStyle=q>.5?c:'#22335a';g.beginPath();g.arc(113,y+75,35,0,7);g.fill();g.fillStyle='#fff';F(g,42,800);g.textAlign='center';g.fillText(ic,113,y+90);g.textAlign='left';F(g,44,700);g.fillText(s,172,y+91);g.globalAlpha=1});g.restore()}
// convoy path
const path=new THREE.CurvePath();{const v=(x,z)=>new V3(x,0,z);path.add(new THREE.LineCurve3(v(0,8),v(0,-11)));path.add(new THREE.QuadraticBezierCurve3(v(0,-11),v(0,-16),v(5,-16)));path.add(new THREE.LineCurve3(v(5,-16),v(7.5,-16)));path.add(new THREE.QuadraticBezierCurve3(v(7.5,-16),v(12,-16),v(12,-20.5)));path.add(new THREE.LineCurve3(v(12,-20.5),v(12,-40)))}const PL=path.getLength();
const wave=(p,t,t0,sp,ox=0,oz=0)=>ss(0,.25,t-t0-Math.hypot(p.x-ox,p.z-oz)/sp);
const dist2=(a,b,k)=>_c.copy(a).lerp(b,k).clone();
function render(t){day(t>=24);net.visible=ring.visible=false;crates.visible=t<24;g.globalAlpha=1;g.filter='none';ceil.visible=true;scene.fog.density=t<24?.018:.012;
if(t<3){setRobots(grid.map(p=>({...p,h:Math.PI,c:BL,k:ss(0,.3,t-.35-(11-p.z)*.07-Math.abs(p.x-1.3)*.035)})));const k=t/3;view([2.9-.35*k,.62+.1*k,15.6-1.3*k],[-.2,.55,4],38);draw();shade(.75);caption('100 robots. 1 human.',t,.8,3)}
else if(t<5){const u=ss(3,4.25,t),red=ss(4.2,4.4,t);const bl=red*(.6+.4*Math.cos((t-4.4)*14));setRobots([{x:0,z:lerp(-13.5,-19.4,u),h:0,c:dist2(BL,RD,red),k:red?Math.max(.45,bl):1,gk:1.6},...grid.filter(p=>p.z<-7).map(p=>({...p,x:p.x+1.3,z:p.z+6,c:BL}))]);const k=(t-3)/2;view([4.6-.5*k,2.2-.2*k,-13.2-.7*k],[-.1,1.15,-21.5],42);draw();shade(.75);caption('Every problem becomes an alarm.',t,3.5,9)}
else if(t<7){setRobots([{x:0,z:-19.4,c:RD},...grid.map(p=>{const w=wave(p,t,5.05,20,0,-19);return{...p,c:dist2(BL,RD,w),k:w>.9?.72+.28*Math.sin(t*16+p.x*3+p.z):1}})]);const k=ss(4.6,7.4,t);view(mix3([-9,9,15],[1,17,18],k),mix3([0,0,-9],[0,0,-3],k),42);ceil.visible=false;draw();shade(.8);caption('Every problem becomes an alarm.',t,0,7.05)}
else if(t<10){ceil.visible=false;const rr0=Math.max(0,t-7.35)*17;setRobots([{x:0,z:-19.4,c:dist2(RD,BL,wave({x:0,z:-19.4},t,7.35,17))},...grid.map(p=>({...p,c:dist2(RD,BL,wave(p,t,7.35,17)),k:t<7.35?.75:1}))]);net.visible=ring.visible=true;edges.forEach(([a,b],i)=>net.setColorAt(i,_c.set(0x2d7dff).multiplyScalar(1.5*wave({x:(a.x+b.x)/2,z:(a.z+b.z)/2},t,7.4,17))));net.instanceColor.needsUpdate=true;ring.scale.setScalar(Math.max(.01,rr0*2));ring.material.opacity=1-ss(26,40,rr0);
const k=ss(7,10,t);view(mix3([1,17,18],[0,20,17],k),[0,0,-3],42);draw();const d=ss(7.7,8.4,t);const q=g.createRadialGradient(W/2,H/2,60,W/2,H/2,900);q.addColorStop(0,`rgba(2,7,20,${.9*d})`);q.addColorStop(.5,`rgba(2,7,20,${.68*d})`);q.addColorStop(1,'rgba(2,7,20,0)');g.fillStyle=q;g.fillRect(0,0,W,H);g.globalAlpha=d;mark(g,W/2,H/2-125,92);g.globalAlpha=1;caption('Meet NightShift.',t,7.8,10.2,W/2,H/2+110,136)}
else if(t<15){if(t<11.6){ceil.visible=false;const k=ss(10,11.4,t);scene.fog.density=.018*(1-k);net.visible=true;edges.forEach((e,i)=>net.setColorAt(i,_c.set(0x2d7dff).multiplyScalar(1.5*(1-k))));net.instanceColor.needsUpdate=true;setRobots(grid.map(p=>({...p,c:BL})));const h=lerp(20,H/(2*PX*Math.tan(Math.PI/9)),k*k);view([0,h,lerp(17,.02,k)],[0,0,lerp(-3,0,k)],lerp(42,40,k));draw()}const m=ss(11,11.6,t);if(m>0){if(m<1){const s=document.createElement('canvas');s.width=W;s.height=H;s.getContext('2d').drawImage(out,0,0);map(t);g.globalAlpha=1-m;g.drawImage(s,0,0);g.globalAlpha=1}else map(t)}shade(.95);caption('Monitor. Cluster. Understand.',t,10.4,15)}
else if(t<20){const go=clamp(t-16.5,0,3.5),tr=go<1?go*go*2.2:2.2+(go-1)*4.4,L=[];for(let i=0;i<6;i++)for(const l of[-.8,.8]){const s=18.6-i*1.85+tr,u=clamp(s/PL,0,.999),p=path.getPointAt(u),d=path.getTangentAt(u);const ap=ss(16.5,16.8,t),gr=ss(18.4+i*.05,18.7+i*.05,t);L.push({x:p.x-d.z*l,z:p.z+d.x*l,h:Math.atan2(-d.x,-d.z),c:gr>0?dist2(BL,GR,gr):dist2(RD,BL,ap),k:ap?1:.65+.35*Math.sin(t*12)})}setRobots(L);const k=(t-15)/5;view(mix3([3,10.5,5],[6,9.5,2],k),mix3([2.6,0,-12.5],[5.6,0,-15],k),46);cam.setViewOffset(W,H,-320,0,W,H);ceil.visible=false;draw();shade(.8);panel(t);caption('The agent decides. Robots act.',t,15.6,20,1280,935,72)}
else if(t<22){const u=ss(20,21,t),red=ss(21,21.15,t);setRobots([{x:-11.9,z:lerp(-15.5,-19.6,u),c:dist2(BL,RD,red),k:red?.7+.3*Math.cos((t-21)*14):1,gk:1.7}]);const k=(t-20)/2;view([-8.6-.3*k,1.75,-14-.5*k],[-12.2,1.45,-22],44);draw();shade(.75);caption('Calls you only when it matters.',t,20.5,30)}
else if(t<24){const on=ss(22.45,22.6,t),vb=on*(1-ss(23.1,23.3,t));phone.scr.material.color.setScalar(.012+.988*on);pl.intensity=2.6*on;phone.position.x=Math.sin(t*150)*.006*vb;const k=ss(22.2,24.3,t);cam.clearViewOffset();view(mix3([.15,2.3,2.7],[.05,2.05,1.95],k),[0,-.06,.06],36);r.setRenderTarget(null);r.render(bed,cam);g.drawImage(r.domElement,0,0);shade(.8);caption('Calls you only when it matters.',t,10,24.1)}
else if(t<27){const k=(t-24)/3;setRobots(grid.map(p=>({...p,c:BL,k:.7})));view([-3+k*.8,3.2,19],[0,2.6,-10],40);comp.render();g.filter='blur(9px)';g.drawImage(r.domElement,-20,-12,W+40,H+24);g.filter='none';view(mix3([.5,1.9,6.1],[.15,1.75,5.5],k),[.25,.86,0],36);r.setRenderTarget(null);r.setClearColor(0,0);r.clear();r.render(tabS,cam);g.drawImage(r.domElement,0,0);shade(.85);caption('One morning report.',t,24.4,27,W/2,965);g.fillStyle=`rgba(255,214,160,${.5*(1-ss(24,24.4,t))})`;g.fillRect(0,0,W,H)}
else{const k=(t-27)/3;setRobots(grid.map((p,i)=>{const u=ss(0,1,(t-26.9-(i%10)*.02-Math.floor(i/10)*.03)/1.1);return{...p,z:p.z+2.2*(1-u),c:BL,gk:.25,k:.5-.4*ss(27.9,28.6,t)}}));ceil.visible=true;view([0,5.2+1.6*k,20+2.2*k],[0,1.6,-8],46);draw();const f=ss(28,28.6,t);g.fillStyle=`rgba(4,11,28,${f})`;g.fillRect(0,0,W,H);const l=ss(28.35,28.75,t);g.globalAlpha=l;mark(g,W/2-345,H/2-58,72);g.fillStyle='#fff';F(g,140,800);g.textAlign='left';g.fillText('NightShift.',W/2-235,H/2-8);g.globalAlpha=1;caption('Only the calls that matter.',t,28.5,40,W/2,H/2+135,74)}
// label
const s='Product concept · Simulated data';F(g,27,600);const w=g.measureText(s).width;g.fillStyle='rgba(3,9,22,.62)';RR(g,W-w-72,H-66,w+40,44,12);g.fill();g.fillStyle='rgba(235,242,255,.92)';g.textAlign='left';g.fillText(s,W-w-52,H-35)}
window.frame=t=>{render(t);return out.toDataURL('image/jpeg',.94)};window.ready=true;
