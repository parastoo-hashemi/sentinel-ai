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
const BL=C(0x08b8c4),AM=C(0xff9a1a),RD=C(0xff1a22),GR=C(0x12e070),OFF=C(0x05070a);const _m=new THREE.Matrix4(),_q=new THREE.Quaternion(),_c=new THREE.Color(),Y=new V3(0,1,0),one=new V3(1,1,1);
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
function mark(x,cx,cy,s){x.save();x.translate(cx,cy);x.lineCap='round';x.strokeStyle='#19c3cf';x.lineWidth=s*.24;x.beginPath();x.arc(0,0,s*.85,-.25,5.0);x.stroke();x.fillStyle='#ff9f2e';x.beginPath();x.arc(s*.6,-s*.6,s*.25,0,7);x.fill();x.restore()}
const phT=tex(1240,620,(x,w,h)=>{const q=x.createLinearGradient(0,0,w,h);q.addColorStop(0,'#0c1d42');q.addColorStop(1,'#16356f');x.fillStyle=q;x.fillRect(0,0,w,h);x.textAlign='center';x.fillStyle='#fff';F(x,120,300);x.fillText('02:10',w/2,160);x.fillStyle='rgba(240,245,255,.96)';RR(x,50,235,w-100,310,44);x.fill();mark(x,165,390,58);x.textAlign='left';x.fillStyle='#55627a';F(x,38,600);x.fillText('NightShift',270,310);x.textAlign='right';x.fillText('now',w-95,310);x.textAlign='left';x.fillStyle='#d3121b';F(x,76,800);x.fillText('Fire exit blocked.',270,398);x.fillStyle='#0b1424';F(x,64,600);x.fillText('Action needed.',270,484)});
const phone=new THREE.Group();{const b=new THREE.Mesh(rr(1.72,.9,.075,.11,.02),std(0x14171d,.25,.8));const s=new THREE.Mesh(new THREE.PlaneGeometry(1.6,.8),new THREE.MeshBasicMaterial({map:phT,toneMapped:false}));s.rotation.x=-Math.PI/2;s.position.y=.078;phone.add(b,s);phone.scr=s;phone.position.set(0,0,.12);phone.rotation.y=.09;bed.add(phone)}
const tabS=new THREE.Scene();tabS.environment=env;tabS.environmentIntensity=.55;const tk=new THREE.DirectionalLight(0xffc890,2.2);tk.position.set(3,4,-2);tabS.add(tk,new THREE.HemisphereLight(0xffe2c4,0x6a4a34,1));
const rp=tex(1600,1100,(x,w,h)=>{x.fillStyle='#f5f7fb';x.fillRect(0,0,w,h);mark(x,112,108,40);x.fillStyle='#0b1424';F(x,64,800);x.fillText('Shift handover',185,130);x.fillStyle='#5b677c';F(x,40,500);x.textAlign='right';x.fillText('240 robots',w-70,126);x.textAlign='left';
[['8 routine exceptions handled','Approved actions, all robots back to work','#0aa657','✓'],['1 physical fault escalated','R-173: arrange technician inspection','#e02530','!'],['Incident evidence linked','Logs, alarms and actions for every case','#0b93a0','≡']].forEach(([a,d,c,n],i)=>{const y=195+i*292;x.fillStyle='#fff';RR(x,60,y,w-120,262,30);x.fill();x.strokeStyle='#dde3ee';x.lineWidth=3;x.stroke();x.fillStyle=c;x.beginPath();x.arc(175,y+131,66,0,7);x.fill();x.fillStyle='#fff';x.textAlign='center';F(x,80,800);x.fillText(n,175,y+159);x.textAlign='left';x.fillStyle='#0b1424';F(x,74,800);x.fillText(a,285,y+118);x.fillStyle='#48546b';F(x,48,500);x.fillText(d,285,y+194)})});
const tab=new THREE.Group();{const b=new THREE.Mesh(rr(3.4,2.4,.09,.14,.025),std(0x22262d,.3,.7));const s=new THREE.Mesh(new THREE.PlaneGeometry(3.2,2.2),new THREE.MeshBasicMaterial({map:rp,toneMapped:false,color:0xf4f4f4}));s.rotation.x=-Math.PI/2;s.position.y=.094;tab.add(b,s);tab.rotation.x=1.22;tab.position.set(-.25,1.17,0);tabS.add(tab);
const dk=new THREE.Mesh(new THREE.BoxGeometry(14,.2,4),std(0xffffff,.45,0,{map:woodT}));dk.position.set(0,-.1,.4);tabS.add(dk);
const mg=new THREE.Group(),mm=std(0x17356e,.28);const c=new THREE.Mesh(new THREE.CylinderGeometry(.36,.33,.82,48,1,true),std(0x17356e,.28,0,{side:THREE.DoubleSide}));c.position.y=.41;const cf=new THREE.Mesh(new THREE.CircleGeometry(.345,40),std(0x2a1408,.15));cf.rotation.x=-Math.PI/2;cf.position.y=.72;const hd=new THREE.Mesh(new THREE.TorusGeometry(.22,.055,16,40),mm);hd.position.set(.42,.42,0);mg.add(c,cf,hd);mg.position.set(2.35,0,.55);mg.rotation.y=-.35;tabS.add(mg)}
// V2
crates.visible=false;pal.visible=false;
const booth=new THREE.Group();{const fr=std(0x202a3a,.5,.4),X=6;box(booth,8,.25,2.4,X,4.1,-23,fr);box(booth,8,.25,2.4,X,7.1,-23,fr);for(const k of[-4,4])box(booth,.25,3.2,2.4,X+k,5.6,-23,fr);box(booth,8,.95,.15,X,4.6,-21.9,fr);
const bw=new THREE.Mesh(new THREE.PlaneGeometry(7.8,2.9),new THREE.MeshBasicMaterial({fog:false,map:tex(512,192,(x,w,h)=>{const q=x.createRadialGradient(w/2,h*.55,10,w/2,h*.55,w*.55);q.addColorStop(0,'#8fd9dc');q.addColorStop(.5,'#2f7f8c');q.addColorStop(1,'#0d2c3c');x.fillStyle=q;x.fillRect(0,0,w,h)})}));bw.position.set(X,5.6,-23.95);booth.add(bw);
const sil=new THREE.MeshBasicMaterial({color:0x04080e,fog:false});const hd=new THREE.Mesh(new THREE.SphereGeometry(.235,32,24),sil);hd.scale.set(.86,1.1,.9);hd.position.set(X,6.28,-22.9);const nk=new THREE.Mesh(new THREE.CylinderGeometry(.09,.12,.25,20),sil);nk.position.set(X,6,-22.9);const tr=new THREE.Mesh(new THREE.CapsuleGeometry(.3,.6,12,28),sil);tr.scale.set(1.25,1,.7);tr.position.set(X,5.4,-22.9);booth.add(hd,nk,tr);
for(const k of[-1.7,1.7]){const m=new THREE.Mesh(new THREE.BoxGeometry(1.5,.85,.06),sil);m.position.set(X+k,5.6,-22.5);m.rotation.y=-k*.2;booth.add(m);const e=new THREE.Mesh(new THREE.PlaneGeometry(1.58,.93),new THREE.MeshBasicMaterial({color:0x3fe0e6,fog:false}));e.position.set(X+k,5.6,-22.54);e.rotation.y=-k*.2;booth.add(e)}
const gg=new THREE.Mesh(new THREE.PlaneGeometry(9,5),glowM(0x0b4a52));gg.position.set(X,3.6,-21.7);booth.add(gg)}scene.add(booth);
const TE='#19c3cf',AMB='#ffa62e',RE='#ff4650',GN='#22d07a',END=28.5;
// state arithmetic
const BEFORE={total:240,work:231,agents:8,human:1},AFTER={total:240,work:239,agents:0,human:1};for(const s of[BEFORE,AFTER])if(s.work+s.agents+s.human!==s.total)throw Error('state counts do not add up');
const RED_ID=173,AMBER=[14,37,62,88,121,149,196,225];if(AMBER.length!==BEFORE.agents||AMBER.includes(RED_ID))throw Error('exceptions');
const lanes=(t,f=()=>true)=>{const a=[];for(let i=0;i<12;i++)for(let k=0;k<8;k++){const x=(i-5.5)*2.4,d=i%2?1:-1;let z=((k*5.1+i*1.7+d*t*1.5)%40.8+40.8)%40.8-19.5;const e=Math.min(z+19.5,21.3-z);if(f(x,z))a.push({x,z,h:d>0?Math.PI:0,c:BL,k:ss(0,1.2,e)*(t<3.8||(t>=15.5&&t<17.5)?.5:1),gk:t<3.8||(t>=15.5&&t<17.5)?.8:1})}return a};
const shade=(a,y=700)=>{const q=g.createLinearGradient(0,y,0,H);q.addColorStop(0,'rgba(2,6,16,0)');q.addColorStop(1,`rgba(2,6,16,${a})`);g.fillStyle=q;g.fillRect(0,y,W,H-y)};
const view=(p,l,f=40)=>{cam.fov=f;cam.position.set(...p);cam.lookAt(...l);cam.clearViewOffset();cam.updateProjectionMatrix()};const mix3=(a,b,k)=>a.map((v,i)=>lerp(v,b[i],k));const draw=()=>{comp.render();g.drawImage(r.domElement,0,0)};
const tx=(s,x,y,z,w=700,c='#fff',al='left')=>{F(g,z,w);g.fillStyle=c;g.textAlign=al;g.fillText(s,x,y)};
const cardB=(x,y,w,h,c='#1c3350',f='rgba(9,20,38,.95)')=>{g.fillStyle=f;RR(g,x,y,w,h,20);g.fill();g.strokeStyle=c;g.lineWidth=2.5;g.stroke()};
function title(s,t,a,b,y,z){const k=ss(a,a+.35,t)*(1-ss(b-.25,b,t));if(k<=0)return;g.save();g.globalAlpha=k;g.shadowColor='rgba(0,5,20,.95)';g.shadowBlur=30;tx(s,W/2,y+(1-ss(a,a+.5,t))*16,z,800,'#fff','center');g.fillText(s,W/2,y+(1-ss(a,a+.5,t))*16);g.restore()}
const MX=60,MY=305,CW=147,CH=196;const loop=(cx,cy,u)=>{const w=86,h=132,p=2*(w+h);let d=((u%1)+1)%1*p;if(d<w)return[cx-w/2+d,cy-h/2,0,-1];d-=w;if(d<h)return[cx+w/2,cy-h/2+d,1,0];d-=h;if(d<w)return[cx+w/2-d,cy+h/2,0,1];d-=w;return[cx-w/2,cy+h/2-d,-1,0]};
function dash(t,s,after){g.fillStyle='#050c18';g.fillRect(0,0,W,H);mark(g,92,70,27);tx('Sentinel.ai',136,86,46,800);tx('Fleet monitor',410,85,32,500,'#8fa6c4');tx('02:10',W-60,86,40,600,'#c9d8ec','right');
const K=after?[['240','robots','#fff'],[s.work,'working',TE],[s.human,'human action',RE],['8','resolved this shift',GN]]:[['240','robots','#fff'],[s.work,'working',TE],[s.agents,'handled by agents',AMB],[s.human,'human action',RE]];
K.forEach(([n,l,c],i)=>{const x=60+i*455;cardB(x,125,435,140,i&&c===RE?RE:'#1c3350');tx(String(n),x+28,222,82,800,c);F(g,82,800);const w=g.measureText(String(n)).width;tx(l,x+46+w,218,l.length>13?28:34,600,'#d5e1f2')});
cardB(MX,MY-15,CW*8+20,CH*3+25);let cnt=0,am=0,rd=0;for(let c=0;c<24;c++){const cx=MX+10+CW*(c%8+.5),cy=MY+CH*(Math.floor(c/8)+.5);g.fillStyle='#132a44';RR(g,cx-24,cy-46,48,92,6);g.fill();g.strokeStyle='rgba(60,110,150,.25)';g.lineWidth=1.5;g.strokeRect(cx-43,cy-66,86,132);
for(let k=0;k<10;k++){const id=c*10+k+1,isR=id===RED_ID,isA=!after&&AMBER.includes(id),mv=isR?8.6:t;const[a,b,nx,ny]=loop(cx,cy,k/10+mv*.022*(c%2?1:-1)+c*.013);cnt++;const px=a+(isR||isA?nx*9:0),py=b+(isR||isA?ny*9:0);if(isR){rd++;const p=(t*.9)%1;g.strokeStyle=`rgba(255,70,80,${1-p})`;g.lineWidth=3;g.beginPath();g.arc(px,py,11+p*22,0,7);g.stroke()}if(isA)am++;g.fillStyle=isR?RE:isA?AMB:TE;g.beginPath();g.arc(px,py,isR?11:isA?8.5:5.6,0,7);g.fill();if(isR&&after){cardB(px-58,py-66,116,40,RE,'#2a0d16');tx('R-173',px,py-37,27,800,'#fff','center')}}}
if(cnt!==240||am!==s.agents||rd!==s.human||cnt-am-rd!==s.work)throw Error('map mismatch '+[cnt,am,rd])}
function agents(t){g.fillStyle='rgba(3,9,20,.8)';g.fillRect(0,0,W,H);const k0=ss(7.6,8,t),cx=W/2;g.globalAlpha=k0;
const A=[['Log Agent','Classifies and stores',8.2,TE],['Alarm Agent','Groups related alarms',9.6,TE],['Recovery Agent','Approved retry and replan',10.9,GN],['Escalation Agent','Checks physical faults',13.1,RE]],X=i=>60+i*455+217;
A.forEach(([n,d,a,c],i)=>{const q=ss(a,a+.35,t),x=X(i);g.strokeStyle=q>.5?c:'#25405f';g.lineWidth=4;g.beginPath();g.moveTo(cx,232);g.bezierCurveTo(cx,330,x,290,x,400);g.stroke()});
cardB(cx-345,92,690,140,TE,'#0b2233');mark(g,cx-275,164,34);tx('Sentinel.ai coordinator',cx-215,178,42,800);
A.forEach(([n,d,a,c],i)=>{const q=ss(a,a+.35,t),x=X(i);g.globalAlpha=k0*(.5+.5*q);cardB(x-217,400,435,200,q>.5?c:'#25405f',q>.5?'#0d2338':'#081423');tx(n,x,482,46,800,q>.5?'#fff':'#9db2cc','center');tx(d,x,545,32,500,q>.5?'#d5e6f5':'#8298b3','center');g.globalAlpha=k0});
for(let i=0;i<8;i++){const u=ss(10.95+i*.17,11.75+i*.17,t);const bx=X(2)-154+i*44,by=lerp(600,690,u);if(t>10.9&&u>0){const kk=ss(.6,1,u);g.fillStyle=kk>.5?GN:AMB;g.beginPath();g.arc(bx,by,15,0,7);g.fill();if(kk>.5){tx('✓',bx,by+8,22,800,'#04210f','center')}}}
const n=A&&Array.from({length:8},(_,i)=>t>11.65+i*.17).filter(Boolean).length;if(t>11.5){g.globalAlpha=ss(11.5,11.8,t);tx(String(n),X(2)-80,845,120,800,GN,'center');tx('resolved by',X(2)-30,800,36,600);tx('agents',X(2)-30,844,36,600)}
if(t>13.4){g.globalAlpha=ss(13.4,13.7,t);const p=(t*.9)%1;g.strokeStyle=`rgba(255,70,80,${1-p})`;g.lineWidth=4;g.beginPath();g.arc(X(3),690,17+p*26,0,7);g.stroke();g.fillStyle=RE;g.beginPath();g.arc(X(3),690,17,0,7);g.fill();tx('1',X(3)-95,845,120,800,RE,'center');tx('needs',X(3)-50,800,36,600);tx('a person',X(3)-50,844,36,600)}
if(t>8.4){g.globalAlpha=ss(8.4,8.8,t);tx('Every event',X(0),700,36,700,'#fff','center');tx('recorded and indexed',X(0),748,32,500,'#b9cbe0','center')}if(t>9.8){g.globalAlpha=ss(9.8,10.2,t);tx('Duplicates',X(1),700,36,700,'#fff','center');tx('merged into one case',X(1),748,32,500,'#b9cbe0','center')}g.globalAlpha=1}
const SUB=[[.35,3.1,'240 robots. One operator.'],[3.95,6.9,'Sentinel.ai shows the whole fleet in real time.'],[7.7,13.4,'AI agents classify logs, group alarms, and resolve recoverable errors using approved actions.'],[15.65,20.6,'When a physical fault needs a person, the operator gets one clear, prioritized alert.'],[22,24.4,'By sunrise, a complete handover.'],[24.4,28.35,'Sentinel.ai. Keep the fleet moving. Keep your people focused.']];
function sub(t){for(const[a,b,s]of SUB)if(t>=a&&t<b){F(g,36,600);const ls=[];let l='';for(const w of s.split(' ')){if(g.measureText(l+' '+w).width>1120){ls.push(l);l=w}else l=l?l+' '+w:w}ls.push(l);const w=Math.max(...ls.map(q=>g.measureText(q).width))+52,h=ls.length*46+20,y=H-24-h;g.globalAlpha=Math.min(ss(a,a+.15,t),1-ss(b-.15,b,t));g.fillStyle='rgba(2,7,16,.8)';RR(g,W/2-w/2,y,w,h,14);g.fill();ls.forEach((q,i)=>tx(q,W/2,y+43+i*46,36,600,'#fff','center'));g.globalAlpha=1}}
function render(t){const sun=t>=21.8;day(sun?1:0);docks.visible=false;net.visible=ring.visible=false;booth.visible=!sun;g.globalAlpha=1;g.filter='none';ceil.visible=true;cam.clearViewOffset();
if(t<2.1){setRobots(lanes(t));const k=t/2.1;view([0,.85+.15*k,17.5-1.6*k],[.5,1.25,-6],40);draw();shade(.8);title('240 robots.',t,.35,9,800,120)}
else if(t<3.8){setRobots(lanes(t));const k=(t-2.1)/1.7;view([3-.2*k,5.3,-9-1.5*k],[5.6,4.6,-24],46);draw();shade(.85);title('One operator.',t,2.1,9,850,120)}
else if(t<7.5){dash(t,BEFORE,false);[['LOGS','Recorded and indexed',TE,4.2],['ALARMS','Grouped and deduplicated',AMB,4.6],['ERRORS','Recoverable or physical fault',RE,5]].forEach(([a,b,c,s],i)=>{const q=ss(s,s+.35,t),y=290+i*204;g.globalAlpha=q;cardB(1290,y,570,188,'#1c3350');g.fillStyle=c;RR(g,1290,y,14,188,[20,0,0,20]);g.fill();tx(a,1340,y+84,54,800,c);tx(b,1340,y+138,34,500,'#d5e1f2');g.globalAlpha=1})}
else if(t<15.5){setRobots(lanes(t));ceil.visible=false;view([0,19,16-(t-7.5)*.5],[0,0,-3],42);draw();agents(t)}
else if(t<17.5){const k=(t-15.5)/2;setRobots([{x:2,z:4,h:.5,c:RD,k:.7+.3*Math.cos((t-15.5)*7),gk:1.7},...lanes(t,x=>x<-.5)]);view([5.3-.5*k,1.75,8.6-.6*k],[1.5,.75,2.6],40);draw();shade(.7);const p=new V3(2,.75,4).project(cam),px=(p.x+1)*W/2,py=(1-p.y)*H/2,q=ss(15.75,16.1,t);g.globalAlpha=q;g.strokeStyle=RE;g.lineWidth=4;g.beginPath();g.moveTo(px,py-10);g.lineTo(px+70,py-190);g.stroke();cardB(px+50,py-330,580,145,RE,'rgba(30,9,16,.94)');tx('Robot R-173',px+82,py-268,50,800);tx('Electrical drive fault',px+82,py-214,40,600,'#ffb3b8');g.globalAlpha=1}
else if(t<21.8){dash(t,AFTER,true);const q=ss(17.6,18,t);g.globalAlpha=q;cardB(1290,290,570,600,RE,'#1d0d17');g.fillStyle=RE;RR(g,1290,290,570,74,[20,20,0,0]);g.fill();tx('HUMAN ACTION REQUIRED',1575,340,34,800,'#fff','center');tx('Robot R-173',1328,440,60,800);tx('Electrical drive fault',1328,495,40,700,'#ff9aa1');tx('Persistent physical fault.',1328,570,34,500,'#e2e9f4');tx('Recovery unavailable.',1328,614,34,500,'#e2e9f4');g.globalAlpha=q*ss(18.7,19.1,t);g.fillStyle='#fff';RR(g,1328,670,494,180,18);g.fill();tx('Next',1358,722,30,700,'#b3202a');tx('Arrange technician',1358,774,44,800,'#0b1424');tx('inspection',1358,824,44,800,'#0b1424');g.globalAlpha=1}
else if(t<24.8){const k=(t-21.8)/3;setRobots(lanes(t));view([-3+k*.8,3.2,19],[0,2.6,-10],40);comp.render();g.filter='blur(8px)';g.drawImage(r.domElement,-20,-12,W+40,H+24);g.filter='none';view(mix3([.5,1.75,6],[.15,1.65,5.4],k),[.25,1.0,0],36);r.setRenderTarget(null);r.setClearColor(0,0);r.clear();r.render(tabS,cam);g.drawImage(r.domElement,0,0);shade(.6,850);g.fillStyle=`rgba(255,214,160,${.5*(1-ss(21.8,22.2,t))})`;g.fillRect(0,0,W,H)}
else{const k=(t-24.8)/3.7;setRobots(lanes(t));view([0,3.2+1.4*k,19+2*k],[0,1.4,-8],44);draw();const f=ss(24.9,25.5,t);g.fillStyle=`rgba(4,12,24,${.8*f})`;g.fillRect(0,0,W,H);g.globalAlpha=ss(25,25.4,t);F(g,140,800);const lw=g.measureText('Sentinel.ai').width,lx=W/2-(lw+170)/2;mark(g,lx+62,300,62);tx('Sentinel.ai',lx+170,348,140,800);g.globalAlpha=1;title('Keep the fleet moving.',t,25.6,40,545,86);title('Keep your people focused.',t,26.4,40,655,86);g.globalAlpha=ss(26.9,27.3,t);tx('We will measure: interruptions and urgent-fault recall',W/2,790,38,600,'#bfe9ec','center');g.globalAlpha=1}
sub(t);F(g,25,600);const s='Illustrative concept',w=g.measureText(s).width;g.fillStyle='rgba(3,9,22,.66)';RR(g,W-w-64,H-62,w+36,42,12);g.fill();tx(s,W-w-46,H-33,25,600,'rgba(235,242,255,.95)')}
window.frame=t=>{render(t);return out.toDataURL('image/jpeg',.94)};window.ready=true;
