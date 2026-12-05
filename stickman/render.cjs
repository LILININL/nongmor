'use strict';
/* วาดเฟรมสติ๊กแมนวาดสดจาก job.json
   node render.cjs check  <job.json>            -> ตรวจโค้ดภาพของ AI ทุกช่วง พิมพ์ JSON ผลตรวจ
   node render.cjs frames <job.json> <from> <to> -> ส่งเฟรม RGB ดิบ (W*H*3 ไบต์ต่อเฟรม) ออก stdout ให้ ffmpeg
   โค้ดภาพของ AI รันใน vm แยกต่อช่วง เห็นแค่ชุดเครื่องมือใน kit.cjs (ไม่มี require/process/fs) และจำกัดเวลาต่อเฟรม
   stickman.py รันไฟล์นี้ด้วย --permission (อ่านได้แค่โฟลเดอร์ตัววาดกับงาน ห้ามเขียนไฟล์/เปิดโปรแกรม) และ --disallow-code-generation-from-strings */
const fs=require('fs'),path=require('path'),vm=require('vm');
const sharp=require('sharp');
const kit=require('./kit.cjs');
const {INK,RED,PAPER,clamp,mix,n,q,pulse,G,P,T,esc}=kit;
const [mode,jobPath,fromArg,toArg]=process.argv.slice(2);
const job=JSON.parse(fs.readFileSync(jobPath,'utf8'));
const DIR=path.dirname(path.resolve(jobPath));
const W=job.width,H=job.height,FPS=job.fps,N=Math.round(FPS*job.duration);
const words=job.words,groups=job.groups,sentences=job.sentences,levels=job.levels||[];
const ST=job.stage;

// ---- โค้ดภาพของ AI: แต่ละช่วงมี context ของตัวเอง ----
const FRAME_MS=400;
function load(scene,i){
  if(!scene.file)return null;
  const code=fs.readFileSync(path.join(DIR,scene.file),'utf8');
  const ctx=vm.createContext(Object.assign(Object.create(null),kit),{codeGeneration:{strings:false,wasm:false}});
  new vm.Script(code+'\n;globalThis.__draw=(typeof draw==="function")?draw:null;',{filename:`scene-${i}.js`}).runInContext(ctx,{timeout:3000});
  if(!ctx.__draw)throw new Error('code must define function draw(t)');
  const call=new vm.Script('__out=String(__draw(__t)??"")',{filename:`scene-${i}.js`});
  return t=>{ctx.__t=t;call.runInContext(ctx,{timeout:FRAME_MS});return kit.finish(ctx.__out);};
}

// ---- ภาพสำรองเมื่อโค้ดภาพของช่วงนั้นพัง: คนพูด + คำเด่นของประโยค ----
function sentenceAt(t){let k=0;for(let i=0;i<sentences.length;i++)if(t>=sentences[i].start-.05)k=i;return k;}
function amp(t){return levels[Math.min(levels.length-1,Math.max(0,Math.floor(t*FPS)))]||0;}
function fallback(t){
  const si=sentenceAt(t),s=sentences[si]||{},u=q(t,s.start||0,(s.start||0)+.3,'back');
  const cx=ST.x+ST.w/2,gy=ST.y+ST.h-40,sc=Math.min(ST.h/520,1.6);
  const tl=amp(t)>.2&&Math.floor(t*FPS/2)%3!==2?amp(t):0;
  let out=kit.ground(ST.x+40,ST.x+ST.w-40,gy)+(kit.CAST.P_man?kit.actor({who:'man',x:cx-ST.w*.22,y:gy,s:sc*.95,t,pose:tl?'talk':si%2?'point':'stand'}):kit.man({x:cx-ST.w*.22,y:gy-160*sc,s:sc,arms:si%2?kit.ARMS.point:kit.ARMS.rest,talk:tl,look:1}));
  if(s.key)out+=G(cx+ST.w*.12,ST.y+ST.h*.38,u,0,kit.sign(s.key,Math.min(ST.w*.5,80+s.key.length*52),150,kit.YELLOW,72));
  return out;
}

// ---- หัวข้อใหญ่ขีดเส้นแดง ----
function title(t){
  const it=(job.titles||[]).find(([a,b])=>t>=a&&t<b);if(!it)return '';
  const [a,,text]=it,u=q(t,a,a+.25,'back'),len=q(t,a+.15,a+.5),tt=job.title;
  const wl=Math.min(tt.maxw||900,String(text).length*tt.size*.55);
  const x=tt.align==='center'?W/2:tt.x,anchor=tt.align==='center'?'middle':'start',lx=tt.align==='center'?W/2-wl/2:tt.x;
  return G(0,0,1,0,`<g opacity="${n(clamp(u))}">${T(text,x,tt.y,tt.size,INK,anchor)}</g>`)+
    P(`M${n(lx)} ${tt.y+40}Q${n(lx+wl/2)} ${tt.y+55} ${n(lx+wl)} ${tt.y+36}`,9,'none',RED,`stroke-dasharray="${n(wl+60)}" stroke-dashoffset="${n((wl+60)*(1-len))}"`);
}

// ---- น้องหมอมุมจอ: ท่าตามประโยค ปากเปิด/ปิดตามเสียงจริง ----
const pr=job.presenter;const pose={};
async function loadPoses(){
  if(!pr)return;
  for(const [name,file] of Object.entries(pr.files)){
    const buf=await sharp(path.resolve(DIR,file)).resize(Math.round(pr.width*pr.scale)).png().toBuffer();
    pose[name]='data:image/png;base64,'+buf.toString('base64');
  }
}
// ตัวละคร: ท่าทั้งตัว cast/poses/ + ของ cast/props/ (kit.actor/prop) และชิ้นหุ่นเชิดเดิม cast/<ตัว>/ (kit.man) ฝังเป็น data URI
function loadCast(){
  const dir=path.join(__dirname,'cast'),meta=path.join(dir,'parts.json');
  if(!fs.existsSync(meta))return;
  const all=JSON.parse(fs.readFileSync(meta,'utf8')),out={};
  for(const [who,parts] of Object.entries(all)){out[who]={};
    for(const [name,pt] of Object.entries(parts))out[who][name]={...pt,href:'data:image/png;base64,'+fs.readFileSync(path.join(dir,who,name+'.png')).toString('base64')};}
  // ท่าทั้งตัว (cast/poses/<ตัว>/poses.json) -> CAST.P_<ตัว> และของประกอบ (cast/props/props.json) -> CAST.props ให้ kit.actor()/prop() ใช้
  const lib=(folder,key)=>{const f=path.join(folder,key==='props'?'props.json':'poses.json');if(!fs.existsSync(f))return;
    const m=JSON.parse(fs.readFileSync(f,'utf8'));out[key]={};
    for(const [name,pt] of Object.entries(m))out[key][name]={...pt,href:'data:image/png;base64,'+fs.readFileSync(path.join(folder,name+'.png')).toString('base64')};};
  const pd=path.join(dir,'poses');if(fs.existsSync(pd))for(const w of fs.readdirSync(pd))lib(path.join(pd,w),'P_'+w);
  lib(path.join(dir,'props'),'props');
  kit.setCast(out);
}
function presenter(t){
  if(!pr)return '';
  const si=sentenceAt(t),name=pr.bySentence[si]||'base';
  const w=words.find(w=>t>=w.start&&t<w.end),a=amp(t);
  const open=w&&a>.22&&Math.floor(t*FPS/2)%3!==2;
  const key=open||!pose[name+'-closed']?name:name+'-closed';
  const emph=Math.max(0,...words.filter(w=>w.key).map(w=>pulse(t,w.start+.08,.16)));
  const swap=Math.max(0,...sentences.map(s=>pulse(t,s.start,.09)));
  const pw=pr.width*pr.scale,ph=pr.height*pr.scale,bob=4*Math.sin(t*2.2)+14*emph+10*swap;
  return pose[key]?`<image x="${n(pr.x)}" y="${n(pr.y-bob)}" width="${n(pw)}" height="${n(ph)}" href="${pose[key]}"/>`:'';
}

// ---- ซับไทยทีละคำตามเสียงจริง คำเด่นกล่องแดงเด้ง ----
function captions(t){
  const cp=job.caption,start=g=>words[g.lines[0][0]].start;
  const gi=groups.findIndex((g,i)=>t>=start(g)-.05&&(i===groups.length-1||t<start(groups[i+1])-.05));
  if(gi<0)return '';
  const g=groups[gi];let out='';
  for(let li=0;li<g.lines.length;li++){
    const line=g.lines[li],lw=line.reduce((s,i)=>s+words[i].width+10,-10);
    let x=cp.align==='center'?cp.cx-lw/2:cp.x;const base=cp.y+li*cp.lineh;
    for(const i of line){
      const w=words[i],dt=t-w.start,ww=w.width;
      if(dt>=-.03){
        const u=clamp(dt/.18),dy=w.key?0:6*(1-q(dt,0,.2));
        const b=clamp(dt/.23)-1,s=w.key?.9+.1*(1+2.8*b*b*b+1.8*b*b):1;
        const col=w.key?'#FBFAF8':(u<1?`rgb(${n(mix(181,30,u))},${n(mix(175,28,u))},${n(mix(167,26,u))})`:INK);
        const el=(w.key?`<rect x="${n(x)}" y="${n(base-cp.size)}" width="${n(ww)}" height="${n(cp.size*1.32)}" rx="4" fill="${RED}"/>`:'')+
          `<text x="${n(x+(w.key?12:0))}" y="${n(base+dy)}" fill="${col}" font-size="${cp.size}" font-family="Leelawadee UI" font-weight="bold">${esc(w.text)}</text>`;
        out+=`<g transform="translate(${n(x+ww/2)} ${n(base-20)}) scale(${n(s)}) translate(${n(-x-ww/2)} ${n(-base+20)})">${el}</g>`;
      }
      x+=ww+10;
    }
  }
  return out;
}

// ---- ประกอบเฟรม ----
const draws=[],broken=[],good=[];
function stage(t){
  let k=-1;for(let i=0;i<job.scenes.length;i++)if(t>=job.scenes[i].start)k=i;
  let body='';
  if(k>=0&&draws[k]){
    try{body=draws[k](t);good[k]=[t,body];}catch(e){
      let ok=false;if(/timed out/.test(String(e.message)))try{body=draws[k](t);good[k]=[t,body];ok=true;}catch{}  // เกินเวลาเพราะเครื่องยุ่งชั่วคราว: ลองอีกครั้ง
      if(!ok){if(!broken[k]){broken[k]=1;process.stderr.write(`scene ${k} t=${t.toFixed(2)}: ${String(e.message||e).slice(0,200)}\n`);}
        body=good[k]&&Math.abs(good[k][0]-t)<.5?good[k][1]:fallback(t);}}  // ภาพสำรองเฟรมเดียวคือภาพวาบ: ใช้เฟรมดีล่าสุดแทน
  }else body=fallback(t);
  const hit=Math.max(0,...(job.shakes||[]).map(a=>a<=t&&t<a+.2?Math.sin((t-a)*90)*8*(1-(t-a)/.2):0));
  return `<defs><clipPath id="stage"><rect x="${ST.x}" y="${ST.y}" width="${ST.w}" height="${ST.h}"/></clipPath></defs><g clip-path="url(#stage)"><g transform="translate(${n(hit)} 0)">${body}</g></g>`;
}
function svg(t,stageBody){
  const body=stageBody??stage(t);
  return Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">${kit.castDefs()}${title(t)}${body}${presenter(t)}${captions(t)}</svg>`);
}
let paperRaw=null;
async function paper(){
  if(!paperRaw)paperRaw=await sharp({create:{width:W,height:H,channels:3,background:PAPER}})
    .composite([{input:await sharp(path.join(__dirname,'paper.png')).resize(W,H,{fit:'cover'}).ensureAlpha(.48).png().toBuffer()}]).raw().toBuffer();
  return paperRaw;
}
async function raster(buf){
  return sharp(await paper(),{raw:{width:W,height:H,channels:3}}).composite([{input:buf}]).removeAlpha().raw().toBuffer();
}

async function check(){
  const report=[];
  for(let i=0;i<job.scenes.length;i++){
    const sc=job.scenes[i],end=i+1<job.scenes.length?job.scenes[i+1].start:job.duration;
    const r={scene:i,ok:true,error:'',empty:0,slow_ms:0};
    try{
      const f=load(sc,i);if(!f)throw new Error('no code');
      let empty=0,total=0;
      for(let t=sc.start;t<end;t+=.1){
        const t0=Date.now(),out=f(t);r.slow_ms=Math.max(r.slow_ms,Date.now()-t0);total++;
        if(!out||out.length<40)empty++;
      }
      r.empty=total?Math.round(100*empty/total):0;
      if(r.empty>35)throw new Error(`draw(t) returns nothing for ${r.empty}% of this part's time (${sc.start.toFixed(1)}-${end.toFixed(1)}s): every moment must show a lead visual`);
      for(const t of [sc.start+.4,(sc.start+end)/2,end-.3]){  // ภาพต้องเป็น SVG ที่ถูกต้อง
        await raster(svg(t,`<g>${f(t)}</g>`));
      }
    }catch(e){
      const at=(String(e&&e.stack||'').match(/scene-\d+\.js:\d+(:\d+)?/)||[''])[0];
      r.ok=false;r.error=`${e&&e.name||'Error'}: ${String(e&&e.message||e).slice(0,400)}${at?' (at '+at+')':''}`;
    }
    report.push(r);
  }
  process.stdout.write(JSON.stringify(report));
}

function loadAll(){for(let i=0;i<job.scenes.length;i++){try{draws[i]=load(job.scenes[i],i);}catch(e){draws[i]=null;process.stderr.write(`scene ${i} load: ${e.message}\n`);}}}
async function frames(from,to){
  loadAll();
  for(let f=from;f<to;f++){
    const buf=await raster(svg(f/FPS));
    if(!process.stdout.write(buf))await new Promise(r=>process.stdout.once('drain',r));
  }
}

(async()=>{
  await loadPoses();loadCast();
  if(mode==='check')await check();
  else if(mode==='frames')await frames(Math.max(0,+fromArg||0),Math.min(N,+toArg||N));
  else if(mode==='png'){loadAll();fs.writeSync(1,await sharp(await raster(svg(+fromArg)),{raw:{width:W,height:H,channels:3}}).png().toBuffer());}
  else throw new Error('mode: check | frames | png');
})().catch(e=>{process.stderr.write(String(e&&e.stack||e)+'\n');process.exit(1);});
