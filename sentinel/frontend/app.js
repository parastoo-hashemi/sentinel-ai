'use strict';
const $=id=>document.getElementById(id),esc=s=>String(s??'').replace(/[&<>"']/g,c=>'&#'+c.charCodeAt(0)+';');
let S=null,got=0,page='panorama',filter=null,job=null;
const cache={};function put(id,h){if(cache[id]!==h){cache[id]=h;$(id).innerHTML=h}}
const api=(path,b)=>fetch(path,{method:'POST',headers:{'Content-Type':'application/json','X-Sentinel':'1'},body:JSON.stringify(b)});
const post=async b=>{const r=await api('/control',b);if(!r.ok)alert('That did not work: '+await r.text())};
const clock=t=>{t=Math.floor(t+S.offset)%86400;return[t/3600,t%3600/60].map(x=>String(Math.floor(x)).padStart(2,'0')).join(':')};
const who=i=>i.robots.length===1?i.robots[0]:i.robots.length+' robots',pct=x=>Math.round(x*100)+'%';
const STATUS={grouping:'Grouping alerts',thinking:'Diagnosing',acting:'Agents fixing',approval:'Needs approval',person:'Operator called',technician:'Technician on the way',verifying:'Checking recovery',handover:'Moving its work',deferred:'In morning report',proposed:'Fix proposed, not sent',closed:'Closed'};
const dot=i=>['person','approval','technician','proposed'].includes(i.status)?'person':['acting','thinking','verifying','handover'].includes(i.status)?'agents':i.status==='grouping'?'wait':'';
const COLOR=['#2bb3b8','#f0a32b','#f0525f','#8793b0'],NAME=['Working','Handled by agents','Waiting for a person','Stopped, work moved'];
const need=()=>S.incidents.filter(i=>i.status==='person'||i.status==='approval').sort((a,b)=>b.safety-a.safety||(a.act_by??1e12)-(b.act_by??1e12));
const proposals=()=>S.incidents.filter(i=>i.status==='proposed');
const stats=()=>S.stats;
const title=i=>i.safety&&i.reason?i.reason:i.cause||i.codes.join(', ');
const left=i=>{if(i.act_by==null)return'No estimate';const m=Math.floor((i.act_by-S.now)/60);return i.safety||m<1?'Now':m<60?m+' min':Math.floor(m/60)+' h '+m%60+' min'};

/* ---- panorama: each part of the supervisor, with what it has done ---- */
const PARTS=[ // key, name, what it is, AI or fixed code, count, which jobs
 ['group','Correlation','By time, place, fault','fixed',()=>stats().incidents,()=>true],
 ['safety','Safety rules','Call at once, no AI','fixed',()=>S.reached.safety,i=>i.safety],
 ...[['navigation','Navigation agent','Paths and position'],['hardware','Hardware agent','Sensors, wheels, tank'],['power','Power agent','Battery and charging'],['network','Network agent','Lost connections']].map(([k,n,d])=>[k,n,d,'ai',()=>S.reached.agents[k]||0,i=>i.agent_keys.includes(k)]),
 ['planner','Mission planner','Can the work move?','fixed',()=>S.reached.planned,i=>i.plan],
 ['gate','Action gate','Allowed commands only','fixed',()=>stats().commands,i=>i.attempts||i.status==='approval'],
 ['escalate','Escalation','Calls the operator','fixed',()=>stats().calls,i=>i.called!=null],
 ['handover','Morning report','What can wait','fixed',()=>S.reached.deferred,i=>i.status==='deferred']];
const seen={};
function buildGraph(){
  const cx=450,cy=320;
  const pos=PARTS.map((p,k)=>{const a=-Math.PI/2+k*2*Math.PI/PARTS.length;return[cx+345*Math.cos(a),cy+245*Math.sin(a)-16]});
  $('graph').innerHTML=PARTS.map((p,k)=>`<path class="link" id="l-${p[0]}" d="M${cx} ${cy}Q${(cx+pos[k][0])/2+(pos[k][1]-cy)*.12} ${(cy+pos[k][1])/2-(pos[k][0]-cx)*.12} ${pos[k]}"/>`).join('')+
   `<g class="core"><circle cx="${cx}" cy="${cy}" r="72"/><text x="${cx}" y="${cy-4}" font-size="18" font-weight="700">Sentinel</text><text x="${cx}" y="${cy+18}" class="sub">Supervisor</text></g>`+
   PARTS.map(([k,n,d,t],j)=>{const[x,y]=pos[j];return`<g class="node ${t==='ai'?'':'fixed'}" id="n-${k}" data-k="${k}" tabindex="0" role="button" aria-label="${n}"><circle cx="${x}" cy="${y}" r="42"/><text x="${x}" y="${y+4}" class="num" id="c-${k}">0</text><text x="${x}" y="${y+22}" class="sub">${t==='ai'?'AI':'code'}</text><text x="${x}" y="${y+60}" font-size="14" font-weight="600">${n}</text><text x="${x}" y="${y+76}" class="sub">${d}</text></g>`}).join('');
  const pick=e=>{const g=e.target.closest('.node');if(g){filter=filter===g.dataset.k?null:g.dataset.k;draw()}};
  $('graph').onclick=pick;$('graph').onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();pick(e)}};
}
function panorama(){
  const now=performance.now();
  for(const[k,,,,count]of PARTS){const c=count();if(!seen[k]||seen[k].c!==c)seen[k]={c,at:seen[k]?now:0};const hot=now-seen[k].at<900,busy=S.thinking!=null&&!!S.incidents.find(i=>i.id===S.thinking)?.agent_keys.includes(k);
    $('c-'+k).textContent=c.toLocaleString('en');$('n-'+k).classList.toggle('hot',hot);$('n-'+k).classList.toggle('busy',busy);$('n-'+k).classList.toggle('sel',filter===k);$('l-'+k).classList.toggle('hot',hot||busy)}
  const p=PARTS.find(p=>p[0]===filter);$('jobsT').textContent=p?p[1]+' jobs':'Recent jobs';$('all').hidden=!p;
  put('jobs',S.incidents.filter(p?p[5]:()=>true).sort((a,b)=>b.t-a.t).map(i=>`<button class="job" data-j="${i.id}"><b>${esc(who(i))}: ${esc(title(i))}</b><small><span><span class="dot ${dot(i)}"></span>${esc(i.outcome||STATUS[i.status])}</span><span>${clock(i.t)}</span></small></button>`).join('')||'<div class="empty">No jobs yet. Press Start, or cause a problem on the Fleet page.</div>');
}

/* ---- one job, step by step ---- */
const SIGNAL={speed_mps:'Speed, m/s',battery_temp_c:'Battery, °C',battery_pct:'Battery, %',wheel_current_a:'Wheel current, A',camera_fps:'Camera pictures per second',camera_usb_present:'Camera connected',map_match_pct:'Map match, %',signal_dbm:'Radio signal, dBm',obstacle_m:'Nearest obstacle, m',waste_tank_pct:'Waste tank, %'};
const show1=v=>v==null?'-':v===true?'yes':v===false?'no':v;
const teleTable=i=>{const k=Object.keys(i.telemetry).sort();return k.length?`<h3>Telemetry before and after the fault</h3><table><tr><th>Signal</th><th>Before</th><th>After</th></tr>${k.map(n=>`<tr><td>${esc(SIGNAL[n]||n)}</td><td>${esc(show1(i.telemetry[n].before))}</td><td>${esc(show1(i.telemetry[n].now))}</td></tr>`).join('')}</table>`:''};
function drawJob(){
  const i=S.incidents.find(i=>i.id===job);if(!i)return;
  const step=(name,state,label,text)=>`<div class="step ${state}"><b>${name}</b><span class="tag">${label}</span><div class="dim">${esc(text)}</div></div>`;
  const s=i.status,called=i.called!=null;
  $('jt').textContent=`Job ${i.id}: ${who(i)}`;
  put('job',`<p class="dim">${clock(i.t)}${i.closed!=null?' to '+clock(i.closed):''} · ${esc(STATUS[s])}</p><div class="pipe">`+
   step('1. Alerts','done','done',`${i.alerts} alerts: ${i.codes.join(', ')}`)+
   step('2. Correlation',s==='grouping'?'run':'done',s==='grouping'?'running':'done',`${i.robots.length} robot${i.robots.length>1?'s':''}`)+
   step('3. Safety rules',i.safety?'stop':'done',i.safety?'matched':'passed',i.safety?'AI not asked':'No safety code')+
   step('4. Agents',i.cause?'done':s==='thinking'?'run':'skip',i.cause?pct(i.sure)+' sure':s==='thinking'?'running':'not run',i.cause?`${i.cause}. ${i.agents.join(', ')} (${i.engine})`:i.agents.join(', '))+
   step('5. Action',i.attempts?(s==='acting'?'run':'done'):s==='approval'?'run':s==='proposed'?'done':'skip',i.attempts?`${i.attempts} sent`:s==='approval'?'asking':s==='proposed'?'proposed, not sent':'none',i.proposed||'')+
   step('6. Mission plan',s==='handover'?'run':i.plan?'done':'skip',i.plan?'checked':'not needed',i.plan?`${i.moved.length} of ${i.plan.missions} missions moved`:'')+
   step('7. Operator',s==='person'?'stop':called?'done':'skip',called?'called':'not needed',i.reason||'')+
   step('8. Result',s==='closed'||s==='deferred'?'done':'run',s==='closed'?'closed':'open',(i.outcome||STATUS[s])+(i.verified?'. Confirmed by telemetry':''))+'</div>'+
   (i.evidence?`<h3>Diagnosis</h3><p><b>${esc(i.cause)}</b>. ${esc(i.evidence)}</p><p>Next step on site: ${esc(i.advice||i.next)}</p>`:'')+teleTable(i)+
   `<h3>Audit trail</h3><ul class="log">${i.trace.map(([t,a,b])=>`<li><time>${clock(t)}</time><b>${esc(a)}</b><span>${esc(b)}</span></li>`).join('')}</ul>`+
   (i.facts?`<h3>What the diagnosis was given</h3><pre>${esc(JSON.stringify(i.facts,null,1))}</pre>`:''));
}
const openJob=id=>{job=id;delete cache.job;drawJob();$('dlg').showModal()};

/* ---- fleet page ---- */
function fleet(){
  const n=[0,0,0,0];S.robots.forEach(r=>n[r[1]]++);put('legend',NAME.map((x,k)=>`<i style="background:${COLOR[k]}"></i>${x}: <b>${n[k]}</b>`).join(''));
  const sim=S.mode==='sim';$('causes').hidden=$('simopts').hidden=$('view').hidden=!sim;
  $('auto').checked=S.auto;$('background').checked=S.background;if(document.activeElement!==$('ask'))$('ask').value=S.ask*100;$('askv').textContent=pct(S.ask);
  put('calls',[...need(),...proposals()].map(i=>`<div class="call ${i.status==='approval'||i.status==='proposed'?'ok':''}"><b>${esc(who(i))}</b><p>${esc(title(i))}</p><dl><dt>Time to act</dt><dd><b>${left(i)}</b></dd><dt>Why you</dt><dd>${esc(i.reason)}</dd>${i.evidence?`<dt>Evidence</dt><dd>${esc(i.evidence)} (${pct(i.sure)} sure)</dd>`:''}${i.status==='approval'||i.status==='proposed'?`<dt>Proposed</dt><dd>${esc(i.proposed)}</dd>`:i.advice||i.next?`<dt>Do this</dt><dd>${esc(i.advice||i.next)}</dd>`:''}${i.moved.length?`<dt>Missions</dt><dd>${i.moved.length} of ${i.plan.missions} moved to other robots</dd>`:''}${i.called!=null?`<dt>Called</dt><dd>${clock(i.called)}</dd>`:''}</dl><div class="chips">${(i.status==='approval'?[['approve','Approve'],['reject','Reject']]:[['technician','Send technician'],...(i.safety||i.status==='proposed'?[]:[['restart','Restart remotely']]),['dismiss','Dismiss']]).map(([c,t],k)=>`<button data-i="${i.id}" data-c="${c}" class="${k?'':'primary'}">${t}</button>`).join('')}<button data-j="${i.id}">Details</button></div></div>`).join('')||'<div class="empty">No calls waiting.</div>');
}
const cv=$('map'),g=cv.getContext('2d'),AISLES=13,aisle=i=>.05+i*.075,LOOP=[];for(let i=0;i<AISLES;i++){const y=aisle(i);LOOP.push([i%2?.95:.06,y],[i%2?.06:.95,y])}LOOP.push([.025,aisle(AISLES-1)],[.025,aisle(0)]);
const LEG=LOOP.map((a,i)=>{const b=LOOP[(i+1)%LOOP.length];return[a,b,Math.hypot(b[0]-a[0],b[1]-a[1])]}),LEN=LEG.reduce((n,l)=>n+l[2],0);
function at(u){u%=LEN;for(const[a,b,l]of LEG){if(u<=l)return[a[0]+(b[0]-a[0])*u/l,a[1]+(b[1]-a[1])*u/l,Math.atan2(b[1]-a[1],b[0]-a[0])];u-=l}return[.06,.05,0]}
let hits=[];
function body(x,y,a,st,k){if(st){g.strokeStyle=COLOR[st];g.globalAlpha=.55;g.lineWidth=2.5*k;g.beginPath();g.arc(x,y,13*k,0,7);g.stroke();g.globalAlpha=1}g.save();g.translate(x,y);g.rotate(a);g.scale(k,k);g.fillStyle='#8ea3c8';g.fillRect(-5,-7.2,6,14.4);g.fillStyle=COLOR[st];g.beginPath();g.roundRect(-7,-6,14,12,[3,5,5,3]);g.fill();g.fillStyle='#fff';g.fillRect(4,-4,2,8);g.restore()}
function paint(){
  requestAnimationFrame(paint);if(!S||page!=='fleet')return;g.setTransform(1.5,0,0,1.5,0,0);g.fillStyle='#0e1a30';g.fillRect(0,0,1200,720);hits=[];
  if(S.mode!=='sim'){
    g.textAlign='center';if(!S.robots.length){g.fillStyle='#93a5c6';g.font='18px Helvetica,Arial';g.fillText('No robot has sent an event yet.',600,360);return}
    const k=Math.ceil(Math.sqrt(S.robots.length*1.6)),w=1160/k,h=Math.min(150,680/Math.ceil(S.robots.length/k));
    S.robots.forEach((r,i)=>{const x=20+i%k*w,y=20+(i/k|0)*h;g.fillStyle='#17264a';g.beginPath();g.roundRect(x+5,y+5,w-10,h-10,8);g.fill();body(x+w/2,y+h*.4,0,r[1],2);g.fillStyle='#e8eefc';g.font='600 14px Helvetica,Arial';g.fillText(r[0],x+w/2,y+h-20,w-20);hits.push([x+w/2,y+h/2,w/2,r[0]])});return}
  floor3d();
}

/* ---- the floor in 3D: a small perspective camera on the plain canvas ---- */
const SIZE=1.12,HOME={yaw:-.2,pitch:.8,zoom:.79,tx:0,tz:0,follow:null},cam={...HOME},CALM=matchMedia('(prefers-reduced-motion:reduce)').matches;
const SIDE=['#1f8f95','#c47f14','#c93642','#5d6885'],TOP=['#46d3d8','#ffc15a','#ff7480','#a9b4cf'];
function proj(x,y,z){x-=cam.tx;z-=cam.tz;const c=Math.cos(cam.yaw),s=Math.sin(cam.yaw),X=x*c-z*s,Z=x*s+z*c,sp=Math.sin(cam.pitch),cp=Math.cos(cam.pitch),depth=Z*cp+y*sp,k=1700/(1700-depth)*cam.zoom;return[604+X*k,352+(Z*sp-y*cp)*k,k,depth]}
const world=(px,py)=>[(px-.5)*1200,(py-.5)*900];
function quad(pts,fill,stroke){g.beginPath();pts.forEach((p,i)=>{const[x,y]=proj(...p);i?g.lineTo(x,y):g.moveTo(x,y)});g.closePath();if(fill){g.fillStyle=fill;g.fill()}if(stroke){g.strokeStyle=stroke;g.lineWidth=1.5;g.stroke()}}
function room(){
  const W=600,H=450;quad([[-W,-14,H],[W,-14,H],[W,0,H],[-W,0,H]],'#0b1529');quad([[W,-14,-H],[W,-14,H],[W,0,H],[W,0,-H]],'#0a1326');
  quad([[-W,0,-H],[W,0,-H],[W,0,H],[-W,0,H]],'#14244400','#3b568a');quad([[-W,0,-H],[W,0,-H],[W,0,H],[-W,0,H]],'#132340');
  for(let i=0;i<AISLES;i++){const z=(aisle(i)-.5)*900;quad([[-528,0,z-20],[540,0,z-20],[540,0,z+20],[-528,0,z+20]],'#1d3157');g.setLineDash([6,10]);g.strokeStyle='#35528a';g.lineWidth=1;g.beginPath();g.moveTo(...proj(-528,0,z).slice(0,2));g.lineTo(...proj(540,0,z).slice(0,2));g.stroke();g.setLineDash([])}
  for(let i=0;i<9;i++){const z=-380+i*95;quad([[-600,0,z-20],[-590,0,z-20],[-590,0,z+20],[-600,0,z+20]],'#3ecf8e');quad([[-598,0,z-20],[-598,34,z-20],[-598,34,z+20],[-598,0,z+20]],'#24406e','#4d8df6')}
  quad([[-W,0,-H],[W,0,-H],[W,60,-H],[-W,60,-H]],'#4d8df61c','#4d8df655')
}
function oval(x,y,rx,fill){g.fillStyle=fill;g.beginPath();g.ellipse(x,y,rx,rx*Math.sin(cam.pitch),0,0,7);g.fill()}

/* A cleaning robot built from solid parts. Each pose is drawn once into a sprite and then reused,
   so 240 detailed robots still move smoothly. Local axes: f = forward, s = sideways, y = up. */
const SPRITES=new Map(),BOX=96;
const round=(f,s,L,W,sq=.55)=>Array.from({length:20},(_,i)=>{const a=i*Math.PI/10,c=Math.cos(a),n=Math.sin(a);return[f+Math.sign(c)*Math.abs(c)**sq*L/2,s+Math.sign(n)*Math.abs(n)**sq*W/2]});
const shade=(hex,k)=>'#'+[1,3,5].map(i=>Math.max(0,Math.min(255,Math.round(parseInt(hex.slice(i,i+2),16)*k))).toString(16).padStart(2,'0')).join('');
function sprite(st,head,pitch,res){
  const key=st+'/'+head+'/'+pitch+'/'+res;let c=SPRITES.get(key);if(c)return c;
  if(SPRITES.size>900)SPRITES.clear();
  c=document.createElement('canvas');c.width=c.height=Math.ceil(BOX*res);const q=c.getContext('2d');q.scale(res,res);q.translate(BOX/2,BOX*.66);q.lineJoin='round';
  const h=head*Math.PI/16,ch=Math.cos(h),sh=Math.sin(h),sp=Math.sin(pitch*.1),cp=Math.cos(pitch*.1);
  const P=(f,y,s)=>{const X=f*ch-s*sh,Z=f*sh+s*ch;return[X,Z*sp-y*cp]},Z=(f,s)=>f*sh+s*ch;
  const poly=(pts,fill,line)=>{q.beginPath();pts.forEach((p,i)=>i?q.lineTo(...P(...p)):q.moveTo(...P(...p)));q.closePath();q.fillStyle=fill;q.fill();q.strokeStyle=line||fill;q.lineWidth=line?.6:.4;q.stroke()};
  const solid=(foot,y0,y1,col,top=1.12)=>{
    foot.forEach((a,i)=>{const b=foot[(i+1)%foot.length],nf=b[1]-a[1],ns=a[0]-b[0],l=Math.hypot(nf,ns)||1,nx=(nf*ch-ns*sh)/l,nz=(nf*sh+ns*ch)/l;
      if(nz>-.02)poly([[a[0],y0,a[1]],[b[0],y0,b[1]],[b[0],y1,b[1]],[a[0],y1,a[1]]],shade(col,Math.min(1.15,.62+.28*nz-.26*nx)))});
    poly(foot.map(([f,s])=>[f,y1,s]),shade(col,top),shade(col,.75))};
  const byDepth=list=>list.sort((a,b)=>Z(a[0],a[1])-Z(b[0],b[1])).forEach(x=>x[2]());
  const eye=st?TOP[st]:'#7ff3ff';
  // side brushes on the floor, then wheels
  byDepth([14,-14].map(s=>[17,s,()=>{poly(round(17,s,17,17,1).map(([f,s])=>[f,1.5,s]),'#10182c','#4a5a80');q.strokeStyle='#8fa4cf';q.lineWidth=.7;for(let i=0;i<10;i++){const a=i*.628+.3;q.beginPath();q.moveTo(...P(17+Math.cos(a)*3,2,s+Math.sin(a)*3));q.lineTo(...P(17+Math.cos(a)*10,.5,s+Math.sin(a)*10));q.stroke()}}]));
  byDepth([17,-17].map(s=>[-7,s,()=>{solid(round(-7,s,17,6),0,11,'#222b42');solid(round(-7,s*1.19,6,1.4),3,8,'#8c9bbd')}]));
  solid(round(0,0,44,34),4,13,'#3a4668');                              // chassis
  solid(round(0,0,45,35),13,16.5,SIDE[st],1.3);                        // light strip in the state colour
  solid(round(0,0,43,33),16.5,29,['#dfe6f5','#ffbe45','#ff5563','#8793b0'][st]);       // shell, painted when something is wrong
  byDepth([
    [-9,0,()=>{solid(round(-9,0,22,27),29,42,'#3f8fd8',1.25);solid(round(-9,0,23,28),42,45,'#e8eefc');solid(round(-11,0,8,8,1),45,47,'#56648a')}],   // water tank and cap
    [13,0,()=>{solid(round(12,0,13,22),29,47,['#eef2fc','#ffd27a','#ff8a94','#a9b4cf'][st]);
      if(ch*0+sh>-.15){poly([[18.6,32,-8.5],[18.6,32,8.5],[18.6,45,8.5],[18.6,45,-8.5]],'#0b1426','#2c3a5e');       // screen face
        for(const s of[-3.6,3.6]){const[x,y]=P(19,39.5,s);q.fillStyle=eye;q.beginPath();q.ellipse(x,y,1.9,2.4,0,0,7);q.fill()}
        q.strokeStyle=eye;q.lineWidth=1;q.beginPath();q.moveTo(...P(19,35,-3));q.quadraticCurveTo(...P(19,st===2?36.6:33.6,0),...P(19,35,3));q.stroke()}
      solid(round(12,0,11,11,1),47,51,'#2b3550');                       // lidar
      const[x,y]=P(12,54,0);q.fillStyle=TOP[st];q.beginPath();q.arc(x,y,3.2,0,7);q.fill();q.fillStyle='#ffffffaa';q.beginPath();q.arc(x-1,y-1,1,0,7);q.fill()}]]);
  if(sh>.1){poly([[22,19,-9],[22,19,9],[22,25,9],[22,25,-9]],'#141d33');for(const s of[-5,5]){const[x,y]=P(22.3,22,s);q.fillStyle='#4d8df6';q.beginPath();q.arc(x,y,1.6,0,7);q.fill()}}   // front camera
  SPRITES.set(key,c);return c
}
function robot(x,z,a,st,t){
  const[fx,fy,k]=proj(x,0,z),s=k*SIZE;
  if(st&&st<3){const beat=CALM?.5:(t/700)%1;g.strokeStyle=COLOR[st];g.lineWidth=3;const was=g.globalAlpha;g.globalAlpha=1-beat*.8;g.beginPath();g.ellipse(fx,fy,(30+28*beat)*s,(30+28*beat)*s*Math.sin(cam.pitch),0,0,7);g.stroke();g.globalAlpha=was}
  oval(fx+4*s,fy+2*s,27*s,'#00000055');
  if(fx<-60||fx>1260||fy<-60||fy>800)return[fx,fy,s];                  // off screen
  const head=((Math.round((a+cam.yaw)/(Math.PI/16))%32)+32)%32,res=Math.min(9,Math.max(1,Math.ceil(s*1.5*2)/2));
  g.drawImage(sprite(st,head,Math.round(cam.pitch*10),res),fx-BOX/2*s,fy-BOX*.66*s,BOX*s,BOX*s);
  return[fx,fy-24*s*Math.cos(cam.pitch),s]
}
function focus(){
  const red=S.robots.filter(r=>r[1]===1||r[1]===2).sort((a,b)=>b[1]-a[1]);if(!red.length){turn('reset');return}
  const want=red.filter(r=>r[1]===2),list=want.length?want:red;cam.n=((cam.n??-1)+1)%list.length;cam.follow=list[cam.n][0];cam.zoom=2.3;cam.pitch=.62
}
function floor3d(){
  const t=performance.now(),ahead=S.playing&&S.thinking==null?Math.min(.5,(t-got)/1000)*S.speed:0;
  const list=S.robots.map(([n,st,zone,o,dist,mv])=>{const[px,py,a]=at((zone+o)/6*LEN+(dist+(mv?ahead:0))*.0013),[x,z]=world(px,py);return[n,st,x,z,a,proj(x,0,z)[3]]}).sort((a,b)=>a[5]-b[5]);
  const seen=list.find(r=>r[0]===cam.follow);if(seen){cam.tx+=(seen[2]-cam.tx)*.12;cam.tz+=(seen[3]-cam.tz)*.12;for(const r of list)r[5]=proj(r[2],0,r[3])[3];list.sort((a,b)=>a[5]-b[5])}
  room();
  const red=[];
  for(const[n,st,x,z,a,d]of list){g.globalAlpha=seen&&n!==seen[0]&&!st&&d>seen[5]&&Math.abs(x-seen[2])<90&&Math.abs(z-seen[3])<170?.18:1;const[sx,sy,k]=robot(x,z,a,st,t);g.globalAlpha=1;hits.push([sx,sy,24*k+6,n]);if(st===2)red.push([n,x,z])}
  g.textAlign='center';g.font='700 14px Helvetica,Arial';
  const placed=[];
  for(const[n,x,z]of red){const[ax,ay]=proj(x,62,z);let[lx,ly]=proj(x,128,z);const w=g.measureText(n).width+12;
    while(placed.some(([px,py,pw])=>Math.abs(px-lx)<(pw+w)/2+2&&Math.abs(py-ly)<20))ly-=21;
    lx=Math.min(1198-w/2,Math.max(2+w/2,lx));ly=Math.max(14,ly);placed.push([lx,ly,w]);
    g.strokeStyle=COLOR[2];g.lineWidth=1.5;g.beginPath();g.moveTo(ax,ay);g.lineTo(lx,ly);g.stroke();
    g.fillStyle=COLOR[2];g.beginPath();g.roundRect(lx-w/2,ly-11,w,20,5);g.fill();g.fillStyle='#fff';g.fillText(n,lx,ly+4)}
}
function turn(v){
  if(v==='focus'){focus();return}
  if(v==='in')cam.zoom*=1.25;else if(v==='out')cam.zoom/=1.25;else if(v==='left')cam.yaw-=.3;else if(v==='right')cam.yaw+=.3;else if(v==='top')Object.assign(cam,{yaw:0,pitch:1.5,zoom:.77,tx:0,tz:0,follow:null});else Object.assign(cam,HOME,{n:-1});
  cam.zoom=Math.min(4,Math.max(.5,cam.zoom))
}
let drag=null,dragged=false;
cv.onpointerdown=e=>{drag=[e.clientX,e.clientY];dragged=false;cv.setPointerCapture(e.pointerId)};
cv.onpointermove=e=>{if(!drag)return;const dx=e.clientX-drag[0],dy=e.clientY-drag[1];if(!dragged&&Math.hypot(dx,dy)<5)return;dragged=true;cam.yaw+=dx*.006;cam.pitch=Math.min(1.5,Math.max(.35,cam.pitch+dy*.004));drag=[e.clientX,e.clientY]};
cv.onpointerup=cv.onpointercancel=()=>drag=null;
$('view').onclick=e=>{const b=e.target.closest('button');if(b)turn(b.dataset.v)};

/* ---- statistics, report ---- */
function bars(title,note,rows){const max=Math.max(1,...rows.map(r=>r[1]));return`<section class="panel"><div class="head"><h2>${title}</h2><span>${note}</span></div>${rows.map(([n,v])=>`<div class="hbar" title="${esc(n)}: ${v}"><span>${esc(n)}</span><div><i style="width:${v/max*100}%"></i></div><b>${v.toLocaleString('en')}</b></div>`).join('')||'<p class="dim">Nothing yet.</p>'}</section>`}
function statsPage(){
  const s=S.stats,sim=S.mode==='sim',k=S.score;
  put('tiles',[['Log lines read',s.events],['Alerts',s.alerts],['Incidents',s.incidents],['Operator calls and approvals',s.calls+s.signoffs],S.shadow?['Fixes proposed, not sent',s.proposals]:[S.mode==='replay'?'Fix proposed, alerts stopped':'Fixed by agents',s.resolved],['AI diagnoses',S.ai.calls]].map(([n,v])=>`<div class="tile"><b>${v.toLocaleString('en')}</b><span>${n}</span></div>`).join(''));
  const order=h=>(h-Math.floor(S.offset/3600)+24)%24,hours=[...S.hours].sort((a,b)=>order(a[0])-order(b[0])),hh=h=>String(h).padStart(2,'0')+':00';
  put('charts',bars('From log lines to calls','How much reaches a person',[['Log lines',s.events],['Alerts',s.alerts],['Incidents',s.incidents],['Calls and approvals',s.calls+s.signoffs]])+
   bars('How incidents ended','Count',Object.entries(S.outcomes).sort((a,b)=>b[1]-a[1]))+
   bars('Incidents by hour','All',hours.map(h=>[hh(h[0]),h[1]]))+bars('Operator calls by hour','Called',hours.filter(h=>h[2]).map(h=>[hh(h[0]),h[2]]))+
   (k?`<section class="panel"><div class="head"><h2>Checked against the true causes</h2><span>Simulation only</span></div><table><tr><td>False alarms per robot</td><td>${(k.false_alarms/240).toFixed(3)} (${k.false_alarms} in total)</td></tr><tr><td>Needed a person, called late or never</td><td>${k.missed_or_late} of ${k.needed_person}</td></tr><tr><td>Critical faults, called late or never</td><td>${k.critical_missed} of ${k.critical}</td></tr></table><p class="dim">The supervisor never sees the true causes.</p></section>`:'<section class="panel"><h2>No score for this source</h2><p class="dim">The logs do not record true causes, so right and wrong calls cannot be measured.</p></section>')+
   `<section class="panel"><div class="head"><h2>AI</h2></div><table><tr><td>Engine</td><td>${esc(S.engine_name)}</td></tr><tr><td>Diagnoses</td><td>${S.ai.calls}</td></tr><tr><td>Average time</td><td>${S.ai.calls?(S.ai.seconds/S.ai.calls).toFixed(1)+' s':'no AI call yet'}</td></tr><tr><td>Failed, rules used instead</td><td>${S.ai.failures}</td></tr></table></section>`);
}
function report(){
  const s=S.stats,k=S.score,R=S.report,m=R.missions,FIX={retry:'tried again',restart_sensor:'sensor restarted',relocalise:'found its position',reroute:'took another route',send_to_dock:'sent to the dock',clean_spill:'cleaned the spill'};
  const li=(a,f,e)=>a.length?`<ul>${a.map(i=>`<li>${f(i)}</li>`).join('')}</ul>`:`<p class="dim">${e}</p>`;
  const todo=i=>`<b>${esc(who(i))}</b>${i.zone?', '+esc(i.zone):''}: ${esc(i.cause)}. ${esc(i.todo||'Check the robot')}${i.moved?`. <span class="dim">${i.moved} mission${i.moved>1?'s':''} taken over by other robots</span>`:''}`;
  const now=R.todo.filter(i=>i.status!=='deferred'),later=R.todo.filter(i=>i.status==='deferred');
  put('rep',`<div class="head"><h2>${S.done?'Morning report':'Report so far, '+clock(S.now)}</h2><button onclick="print()">Print</button></div>
<h3>Missions</h3>${!m?'<p class="dim">This source sends no missions.</p>':`<p>${m.total?`<b>${m.done} of ${m.total} missions completed</b>, ${m.on_time} on time. `:''}${m.open} open, ${m.at_risk.length} at risk of being late. ${m.moved} moved to another robot.</p>${m.at_risk.length?`<p class="dim">At risk: ${m.at_risk.map(esc).join(', ')}</p>`:''}`}
<h3>Outstanding: needs a decision or is in progress</h3>${li(now,i=>todo(i)+` <span class="dim">(${esc(STATUS[i.status])})</span>`,'Nothing open.')}
<h3>Outstanding: repair this morning</h3>${li(later,todo,'Nothing waiting.')}
<h3>Verified recoveries</h3><p>${R.verified.length} faults fixed without a person and confirmed by telemetry.${R.unverified?` ${R.unverified} more ${S.mode==='replay'?'stopped alerting, but no command was sent':'reported fixed, but not confirmed'}.`:''}</p>${li(R.verified.slice(-10).reverse(),i=>`${clock(i.t)} <b>${esc(who(i))}</b>: ${esc(i.cause)}, ${FIX[i.fix]||esc(i.fix)}, working again after ${i.minutes} min`,'None yet.')}
<h3>Interruptions</h3><p>${s.alerts.toLocaleString('en')} alerts became ${s.incidents} incidents, ${s.calls} operator calls and ${s.signoffs} approvals.${S.shadow?` ${s.proposals} fixes were proposed and not sent.`:''}${R.notes?` ${R.notes} minor warnings need no action.`:''}</p>`+
   (k?`<h3>How well it worked (simulation)</h3><p>Without Sentinel: ${k.robot_alarms} robot alarms. False alarms: ${k.false_alarms}. Critical faults missed: ${k.critical_missed} of ${k.critical}.</p>`:''));
}

/* ---- chat ---- */
function say(text,me,source){const d=document.createElement('div');d.className='msg'+(me?' me':'');d.textContent=text;if(source){const s=document.createElement('small');s.textContent=source;d.append(s)}$('msgs').append(d);$('msgs').scrollTop=1e9;return d}
async function ask(q){say(q,true);const wait=say('Looking…');try{const r=await(await api('/chat',{q})).json();wait.remove();say(r.answer,false,r.source)}catch(e){wait.textContent='No answer. Is the server running?'}}
$('ask-form').onsubmit=e=>{e.preventDefault();const q=$('q').value.trim();if(q){$('q').value='';ask(q)}};
$('asks').onclick=e=>{const b=e.target.closest('button');if(b)ask(b.textContent)};

/* ---- shell ---- */
function draw(){
  if(!S)return;
  $('clock').textContent=clock(S.now);$('play').textContent=S.done?'Finished':S.playing?'Pause':S.now?'Continue':'Start';$('play').disabled=S.done||S.mode==='live';
  $('sub').textContent=S.mode==='sim'?'240 simulated robots, fault rates from real logs':S.mode==='replay'?`${S.robots.length} real robots, recorded ${S.day}. Commands are not sent`:S.shadow?'Live robots, shadow mode. Commands are shown, not sent':'Live robots. Commands go to the fleet manager';
  for(const[k,v]of[['speed',S.speed],['engine',S.engine],['mode',S.mode==='replay'?'replay:'+S.day:S.mode]])if(document.activeElement!==$(k))$(k).value=v;
  const th=S.incidents.find(i=>i.id===S.thinking);$('ai').className=th?'busy':S.ai.error?'bad':'';
  $('ai').textContent=th?`AI is diagnosing ${who(th)}. The clock waits.`:S.ai.error?'AI problem, rules used: '+S.ai.error.slice(0,60):S.engine_name;
  const n=need().length;$('badge').hidden=!n;$('badge').textContent=n;
  ({panorama,fleet,stats:statsPage,report,chat:()=>{}})[page]();
  if($('dlg').open)drawJob();
}
function show(p){page=p;for(const e of document.querySelectorAll('.page'))e.classList.toggle('on',e.id===p);for(const b of $('nav').children)b.toggleAttribute('aria-current',false),b.dataset.p===p&&b.setAttribute('aria-current','page');history.replaceState(null,'','#'+p);draw()}
function warn(){const c=S.connection,t=[S.health,c&&c.state!=='ok'&&c.text].filter(Boolean).join(' · ');$('link').hidden=!t;if($('link').textContent!==t)$('link').textContent=t}
async function poll(){try{S=await(await fetch('/state')).json();got=performance.now();warn();if(S.stats)draw()}catch(e){$('ai').textContent='Server connection lost';$('ai').className='bad'}setTimeout(poll,300)}
$('nav').onclick=e=>{const b=e.target.closest('button');if(b)show(b.dataset.p)};
$('play').onclick=()=>post({do:S.playing?'pause':'play'});
const load=()=>{const[m,d]=$('mode').value.split(':');filter=null;post({do:'load',mode:m,...(d?{day:d}:{})})};
$('again').onclick=load;$('mode').onchange=()=>{load();$('mode').blur()};
$('speed').onchange=e=>{post({do:'speed',value:+e.target.value});e.target.blur()};$('engine').onchange=e=>{post({do:'engine',engine:e.target.value});e.target.blur()};
$('auto').onchange=e=>post({do:'auto',value:+e.target.checked});$('background').onchange=e=>post({do:'background',value:+e.target.checked});
$('ask').oninput=e=>$('askv').textContent=e.target.value+'%';$('ask').onchange=e=>{post({do:'ask',value:e.target.value/100});e.target.blur()};
$('faults').innerHTML=Object.entries({path_blocked:'Blocked path',spill:'Spill',lost:'Lost position',camera_hung:'Camera frozen',camera_dead:'Camera broken',wheel_jam:'Wheel jam',wheel_dead:'Wheel motor dead',tank_full:'Waste tank full',battery_low:'Battery low',brush:'Brush fault',contact:'Contact with a person',estop:'Emergency stop pressed',overheat:'Battery overheating'}).map(([k,v])=>`<button data-k="${k}">${v}</button>`).join('');
$('faults').onclick=e=>{const k=e.target.dataset.k;if(k)post({do:'fault',cause:k})};
$('calls').onclick=e=>{const b=e.target.closest('button');if(!b)return;if(b.dataset.j)openJob(+b.dataset.j);else post({do:'answer',id:+b.dataset.i,choice:b.dataset.c})};
$('jobs').onclick=e=>{const b=e.target.closest('[data-j]');if(b)openJob(+b.dataset.j)};
$('all').onclick=()=>{filter=null;draw()};$('close').onclick=()=>$('dlg').close();
cv.onclick=e=>{if(dragged){dragged=false;return}const q=cv.getBoundingClientRect(),x=(e.clientX-q.left)*1200/q.width,y=(e.clientY-q.top)*720/q.height,h=hits.map(h=>[Math.hypot(h[0]-x,h[1]-y),h]).sort((a,b)=>a[0]-b[0])[0];if(h&&h[0]<h[1][2]){const i=S.incidents.filter(i=>i.robots.includes(h[1][3])).at(-1);if(i)openJob(i.id)}};
buildGraph();show(['panorama','fleet','chat','stats','report'].includes(location.hash.slice(1))?location.hash.slice(1):'panorama');poll();paint();
say('Ask me about the fleet. Short questions such as "status", "calls" or a robot name are answered straight from the records.',false);
