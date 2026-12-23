import {chromium} from 'playwright-core';import http from 'http';import fs from 'fs';import path from 'path';
const [,,dir,mode,...ts]=process.argv;fs.mkdirSync(dir,{recursive:true});
const s=http.createServer((q,a)=>{const f=path.join(import.meta.dirname,decodeURIComponent(q.url.split('?')[0]));fs.readFile(f,(e,d)=>{if(e){a.writeHead(404);a.end();return}a.writeHead(200,{'content-type':f.endsWith('.js')?'text/javascript':'text/html'});a.end(d)})}).listen(0,'127.0.0.1');await new Promise(r=>s.once('listening',r));
const b=await chromium.launch({executablePath:process.env.CHROME,args:['--use-angle=metal','--enable-gpu','--ignore-gpu-blocklist']});const p=await b.newPage({viewport:{width:960,height:540}});p.on('console',m=>['error','warning'].includes(m.type())&&console.log(m.text().slice(0,400)));p.on('pageerror',e=>console.log('ERR',e.stack));
await p.goto(`http://127.0.0.1:${s.address().port}/${process.env.PAGE||"index.html"}`);await p.waitForFunction('window.ready',null,{timeout:30000});
const sv=async(t,n)=>fs.writeFileSync(path.join(dir,n),Buffer.from((await p.evaluate(t=>frame(t),t)).split(',')[1],'base64'));
const t0=Date.now();if(mode==='stills')for(const t of ts)await sv(+t,`s${(+t).toFixed(2).padStart(5,'0')}.jpg`);else for(let i=+(ts[0]||0);i<+(process.env.FRAMES||720);i++)await sv(i/+(process.env.FPS||24),`f${String(i).padStart(4,'0')}.jpg`);
console.log('ms',Date.now()-t0);await b.close();s.close();
