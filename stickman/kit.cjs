'use strict';
// ชุดเครื่องมือวาดที่ส่งให้โค้ดภาพของ AI ใช้ (สไตล์ B5 Character Explainer ของสกิล stickman-video-director)
// ตัวคนใช้สัดส่วน Mei rig: หัว r60 เส้นหัว 11, ลำตัว 130, แขน 86+84, ขา 80+80, เส้นตัว 18 · ทุกฟังก์ชันคืนสตริง SVG
const INK='#1E1C1A',PAPER='#EBE7E1',WHITE='#FBFAF8',RED='#D7372C',PINK='#F2C6C0',GLASS='#D9E2E5',GRAY='#A39B90',
  YELLOW='#F2C14E',BLUE='#5B8DB8',GREEN='#6BA368',BROWN='#9A6B4F',SKIN='#F4D9C6';
const clamp=(x,a=0,b=1)=>Math.max(a,Math.min(b,x)),n=x=>Math.round(x*100)/100,mix=(a,b,u)=>a+(b-a)*u;
const E={linear:x=>x,in:x=>x*x*x,out:x=>1-(1-x)**3,io:x=>x<.5?4*x*x*x:1-(-2*x+2)**3/2,back:x=>1+2.7*(x-1)**3+1.7*(x-1)**2};
// q = ความคืบหน้า 0..1 ระหว่างเวลา a ถึง b (มีจังหวะ ease) · pulse = เด้งชั่วขณะรอบเวลา c
const q=(t,a,b,e='out')=>(E[e]||E.out)(clamp((t-a)/(b-a)));
const pulse=(t,c,w=.12)=>Math.exp(-(((t-c)/w)**2));
const wave=(t,f=1,a=1)=>a*Math.sin(t*f*Math.PI*2);
const rnd=i=>{let x=Math.sin(i*127.1+311.7)*43758.5453;return x-Math.floor(x);};  // สุ่มแบบคงที่ (เฟรมเดิมได้ค่าเดิม)
const esc=s=>String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
const P=(d,w=8,fill='none',stroke=INK,extra='')=>`<path d="${d}" stroke="${stroke}" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round" fill="${fill}" ${extra}/>`;
const C=(x,y,r,fill=INK,w=0,stroke=INK)=>`<circle cx="${n(x)}" cy="${n(y)}" r="${n(Math.max(0,r))}" fill="${fill}" stroke="${stroke}" stroke-width="${w}"/>`;
const R=(x,y,w,h,fill=WHITE,sw=8,stroke=INK,r=12)=>`<rect x="${n(x)}" y="${n(y)}" width="${n(Math.max(0,w))}" height="${n(Math.max(0,h))}" rx="${r}" fill="${fill}" stroke="${stroke}" stroke-width="${sw}"/>`;
const L=(ps,w=18,color=INK)=>P(ps.map((p,i)=>`${i?'L':'M'}${n(p[0])} ${n(p[1])}`).join(' '),w,'none',color);
const G=(x,y,s,r,body,o=1)=>{if(o<=0||s<=0)return '';body=String(body);
  if(body.includes(BD_MARK))return o<1?`<g opacity="${n(clamp(o))}">${body}</g>`:body;  // มีฉากหลังอยู่ข้างใน = ห้ามซูม/เลื่อนทั้งเวที (ภาพวาบกะพริบทุกครั้งที่เปลี่ยนจังหวะ)
  let extra='';const X=v=>n(x+v*s),Y=v=>n(y+v*s);  // ป้ายคน/ของที่ต้องจัดทีหลัง: แปลงเป็นพิกัดจอแล้วย้ายออกนอกกลุ่ม (ไม่สนการหมุน)
  body=body.replace(PM,(m,nm,px,py,ps,oj)=>{const q=JSON.parse(oj);if(!q.local)return m;extra+=propMark(nm,+X(px),+Y(py),ps*s,{...q,local:false,g:1});return '';})
    .replace(AM,(m,nm,ax,ay,as,ag,nx,ny,hx,hy)=>{extra+=`<!--A:${nm},${X(ax)},${Y(ay)},${n(as*s)},${ag},${X(nx)},${Y(ny)},${hx==='n'?'n':X(hx)},${hy==='n'?'n':Y(hy)}-->`;return '';});
  return `<g opacity="${n(clamp(o))}" transform="translate(${n(x)} ${n(y)}) rotate(${n(r)}) scale(${n(s)})">${body}</g>`+extra;};
const BD_MARK='data-bd="1"';let GROUND=null;
const PM=/<!--prop:(\w+),([-\d.]+),([-\d.]+),([-\d.]+),(\{[^>]*?\})-->/g,AM=/<!--A:(\w+),([-\d.]+),([-\d.]+),([-\d.]+),([-\d.]+),([-\d.]+),([-\d.]+),([-\d.]+|n),([-\d.]+|n)-->/g;
const propMark=(name,x,y,s,o)=>`<!--prop:${name},${n(x)},${n(y)},${n(s)},${JSON.stringify(o)}-->`;const SYMBOL=new Set(['heart','coin']),FLOOR=new Set(['stool','chair','table','bed','sofa','door','lamp','plant','cat']);
const FLIP=(body)=>`<g transform="scale(-1 1)">${body}</g>`;
const T=(text,x,y,size=44,color=INK,anchor='middle')=>`<text x="${n(x)}" y="${n(y)}" text-anchor="${anchor}" fill="${color}" font-size="${size}" font-family="Leelawadee UI" font-weight="bold">${esc(text)}</text>`;
const rad=a=>a*Math.PI/180;
function limb(p,a1,a2,l1,l2){const m=[p[0]+Math.cos(rad(a1))*l1,p[1]+Math.sin(rad(a1))*l1];return[p,m,[m[0]+Math.cos(rad(a2))*l2,m[1]+Math.sin(rad(a2))*l2]];}

// หน้า (วงกลม r60 ที่ 0,0): yawn 0..1 อ้าปากกว้าง · look -1..1 เหลือบตา · mood ดูรายการ MOODS
const MOODS=['smile','happy','flat','o','sad','cry','worried','laugh','shock','angry','strain','sleep','talk'];
function face(yawn=0,look=0,mood='smile',talk=0){
  let s=C(0,0,60,WHITE,11);
  const lx=12*look,eyes=(r=7)=>C(-22+lx,-8,r)+C(22+lx,-8,r);
  if(yawn>.45||mood==='laugh'||mood==='sleep')s+=P('M-34-8Q-22-16-10-8M10-8Q22-16 34-8',7);
  else if(mood==='shock')s+=C(-22+lx,-10,13,WHITE,6)+C(22+lx,-10,13,WHITE,6)+C(-22+lx,-10,4)+C(22+lx,-10,4);
  else s+=eyes();
  if(mood==='sad'||mood==='cry')s+=P('M-36-30L-12-24M36-30L12-24',6);
  if(mood==='angry')s+=P('M-36-32L-10-20M36-32L10-20',7);
  if(mood==='cry')s+=P('M-24 4Q-30 22-24 30Q-18 22-24 4Z',3,BLUE,BLUE)+P('M24 4Q18 22 24 30Q30 22 24 4Z',3,BLUE,BLUE);
  if(yawn>.05)s+=`<ellipse cx="0" cy="${n(24+6*yawn)}" rx="${n(12+10*yawn)}" ry="${n(5+24*yawn)}" fill="#3A1F22" stroke="${INK}" stroke-width="6"/>`;
  else if(talk>.05)s+=`<ellipse cx="0" cy="26" rx="${n(10+6*talk)}" ry="${n(3+12*talk)}" fill="#3A1F22" stroke="${INK}" stroke-width="5"/>`;
  else if(mood==='flat'||mood==='angry')s+=P('M-18 26H18',7);
  else if(mood==='o'||mood==='shock')s+=C(0,28,mood==='shock'?13:9,'#3A1F22',6);
  else if(mood==='sad'||mood==='cry')s+=P('M-20 32Q0 14 20 32',7);
  else if(mood==='laugh')s+=P('M-26 16Q0 52 26 16Z',6,'#3A1F22');
  else if(mood==='sleep')s+=P('M-12 28H12',6);
  else s+=P('M-22 20Q0 44 22 20',7);
  return s;
}
function hairOn(hair,color=INK){  // ผมวาดบนหัว r60 (ก่อนหน้า)
  if(hair==='long')return P('M-62 0Q-70-70 0-72Q70-70 62 0L66 80Q40 70 40 30Q40-30 0-36Q-40-30-40 30Q-40 70-66 80Z',6,color,INK);
  if(hair==='bun')return C(0,-74,22,color,6)+P('M-58-10Q-56-66 0-66Q56-66 58-10Q30-40 0-40Q-30-40-58-10Z',6,color,INK);
  if(hair==='short')return P('M-60-6Q-62-70 0-70Q62-70 60-6Q44-34 0-38Q-44-34-60-6Z',6,color,INK);
  if(hair==='spiky')return P('M-58-14L-62-50L-36-46L-30-76L-6-58L8-82L22-56L44-74L44-44L64-44L58-14Q30-36 0-38Q-30-36-58-14Z',6,color,INK);
  if(hair==='bald')return P('M-30-50Q0-62 30-50',5,'none',GRAY);
  return '';
}
// คนทั้งตัว: x,y = สะโพก · arms = [บนซ้าย, ล่างซ้าย, บนขวา, ล่างขวา] องศา (0 = ชี้ขวา, 90 = ชี้ลง, -90 = ชี้ขึ้น) · legs แบบเดียวกัน
// hair: none|short|long|bun|spiky|bald (none = short) · shirt: สีเสื้อ · pants: สีกางเกง · skin: สีผิว · age: kid|adult|old (old หลังค่อมถือไม้เท้า) · flip: หันซ้าย
// talk 0..1 = ปากขยับ · hairColor ใส่สีผมได้ (ผมหงอก = GRAY หรือ WHITE) · gloves = สีมือ (ค่าเริ่ม = สีผิว) · shoes = สีรองเท้า
// ลาย A8 ของสกิล stickman-video-director (ผู้ใช้ 2026-12-05 หลังว่าคนแบนสี "แปลกมาก"): สติ๊กแมนเส้นหมึกบาง หัวกลมสีงาช้าง ตาจุด ปากขีดเดียว
// ลำตัวเส้นเดียว แขนแตกจากจุดไหล่ ขาแตกจากสะโพกเป็นตัว Y มือเล็ก รองเท้าแคบ ชุดตามบทบาท (เสื้อกั๊ก ผ้าพันคอ หมวก) วาดทับฉากสีฝุ่นที่ Codex วาด
const HAIR='#2A2320',PANTS='#3D4A66',FLESH='#F3D5C0',IVORY='#F6EEDC';
function bend(p,m,e,w,color=INK){const c=[2*m[0]-(p[0]+e[0])/2,2*m[1]-(p[1]+e[1])/2];return P(`M${n(p[0])} ${n(p[1])}Q${n(c[0])} ${n(c[1])} ${n(e[0])} ${n(e[1])}`,w,'none',color);}
// เส้นเรียว: จุดตามเส้น -> รูปปิดที่หนา w0 ค่อยๆ เรียวเป็น w1 ปลายมน (มี stroke = วาดรูปเดียวกันที่ใหญ่กว่าซ้อนหลังเป็นขอบ)
function taper(pts,w0,w1,fill=INK,stroke='none',sw=0){
  if(stroke!=='none'&&sw>0)return taper(pts,w0+2*sw,w1+2*sw,stroke)+taper(pts,w0,w1,fill);
  const A=[],B=[],m=pts.length-1;
  for(let i=0;i<=m;i++){
    const a=pts[Math.max(0,i-1)],b=pts[Math.min(m,i+1)],dx=b[0]-a[0],dy=b[1]-a[1],d=Math.hypot(dx,dy)||1,w=mix(w0,w1,i/m)/2;
    A.push([pts[i][0]-dy/d*w,pts[i][1]+dx/d*w]);B.push([pts[i][0]+dy/d*w,pts[i][1]-dx/d*w]);
  }
  const f=p=>`${n(p[0])} ${n(p[1])}`;
  return `<path d="M${A.map(f).join('L')}L${B.reverse().map(f).join('L')}Z" fill="${fill}"/>`+C(pts[0][0],pts[0][1],w0/2,fill)+C(pts[m][0],pts[m][1],w1/2,fill);
}
// สองท่อนเอื้อมไปหาจุด t (ไกลเกินก็เหยียดสุดไปทางนั้น) · ข้อศอกเลือกฝั่งที่ออกด้านนอก (side -1 ซ้าย / 1 ขวา) และลงล่าง ไม่หักเข้าตัว
function ik(p,t,l1,l2,side){
  const dx=t[0]-p[0],dy=t[1]-p[1],d=clamp(Math.hypot(dx,dy),Math.abs(l1-l2)+1,l1+l2-1),a=Math.atan2(dy,dx),b=Math.acos(clamp((l1*l1+d*d-l2*l2)/(2*l1*d),-1,1));
  const e1=[p[0]+Math.cos(a-b)*l1,p[1]+Math.sin(a-b)*l1],e2=[p[0]+Math.cos(a+b)*l1,p[1]+Math.sin(a+b)*l1],sc=e=>side*(e[0]-p[0])+.6*(e[1]-p[1]);
  return [p,sc(e1)>=sc(e2)?e1:e2,[p[0]+Math.cos(a)*d,p[1]+Math.sin(a)*d]];
}
function curvePts(p,m,e,k=14){const c=[2*m[0]-(p[0]+e[0])/2,2*m[1]-(p[1]+e[1])/2],o=[];
  for(let i=0;i<=k;i++){const u=i/k;o.push([(1-u)*(1-u)*p[0]+2*(1-u)*u*c[0]+u*u*e[0],(1-u)*(1-u)*p[1]+2*(1-u)*u*c[1]+u*u*e[1]]);}return o;}
// หน้าแบบ A8: หัวกลมสีงาช้าง ตาจุดดำเล็ก 2 จุด ปากขีดเดียว ไม่มีแก้ม/จมูก (คิ้วขีดสั้นเฉพาะอารมณ์แรง) · blink 0..1 · lookY -1..1
function softFace(yawn=0,look=0,mood='smile',talk=0,blink=0,lookY=0){
  const lx=6*look,ly=4*lookY,ex=13,ey=-6+ly;let s='';
  if(mood==='strain')s+=P(`M${-ex-6+lx} ${ey-5}L${-ex+3+lx} ${ey}L${-ex-6+lx} ${ey+5}M${ex+6+lx} ${ey-5}L${ex-3+lx} ${ey}L${ex+6+lx} ${ey+5}`,3.2);
  else if(mood==='sleep'||blink>.6)s+=P(`M${-ex-4+lx} ${ey}H${-ex+4+lx}M${ex-4+lx} ${ey}H${ex+4+lx}`,3.2);
  else if(yawn>.45||mood==='laugh'||mood==='happy')s+=P(`M${-ex-5+lx} ${ey+2}Q${-ex+lx} ${ey-5} ${-ex+5+lx} ${ey+2}M${ex-5+lx} ${ey+2}Q${ex+lx} ${ey-5} ${ex+5+lx} ${ey+2}`,3.2);
  else{const r=mood==='shock'?5:3.8;s+=C(-ex+lx,ey,r)+C(ex+lx,ey,r);}
  if(mood==='sad'||mood==='cry'||mood==='worried')s+=P(`M${-ex-6} ${ey-9}L${-ex+5} ${ey-13}M${ex+6} ${ey-9}L${ex-5} ${ey-13}`,2.6);
  if(mood==='angry'||mood==='strain')s+=P(`M${-ex-6} ${ey-14}L${-ex+6} ${ey-9}M${ex+6} ${ey-14}L${ex-6} ${ey-9}`,2.6);
  if(mood==='shock')s+=P(`M${-ex-5} ${ey-12}Q${-ex} ${ey-16} ${-ex+5} ${ey-12}M${ex-5} ${ey-12}Q${ex} ${ey-16} ${ex+5} ${ey-12}`,2.6);
  if(mood==='cry')s+=P('M-12 2Q-15 11-12 15Q-9 11-12 2Z',1.5,'#7DB0D8','#7DB0D8')+P('M12 2Q9 11 12 15Q15 11 12 2Z',1.5,'#7DB0D8','#7DB0D8');
  const my=14;
  if(yawn>.05)s+=`<ellipse cx="0" cy="${n(my+3*yawn)}" rx="${n(5+5*yawn)}" ry="${n(2+11*yawn)}" fill="#4A2A26"/>`;
  else if(talk>.05)s+=`<ellipse cx="0" cy="${my}" rx="${n(4+2*talk)}" ry="${n(1.5+4.5*talk)}" fill="#4A2A26"/>`;
  else if(mood==='strain')s+=P(`M-8 ${my}H8`,3.4)+P(`M-8 ${my}Q0 ${my+4} 8 ${my}`,2);
  else if(mood==='laugh')s+=P(`M-9 ${my-2}Q0 ${my+12} 9 ${my-2}Z`,2.6,'#4A2A26');
  else if(mood==='sad'||mood==='cry')s+=P(`M-7 ${my+3}Q0 ${my-3} 7 ${my+3}`,3.2);
  else if(mood==='worried')s+=P(`M-8 ${my+1}Q-4 ${my-2} 0 ${my+1}Q4 ${my+4} 8 ${my+1}`,3);
  else if(mood==='o'||mood==='shock')s+=`<ellipse cx="0" cy="${my+1}" rx="${mood==='shock'?5:3.5}" ry="${mood==='shock'?6:4}" fill="none" stroke="${INK}" stroke-width="2.8"/>`;
  else if(mood==='flat'||mood==='angry'||mood==='sleep')s+=P(`M-6 ${my}H6`,3.2);
  else s+=P(`M-8 ${my-1}Q0 ${my+6} 8 ${my-1}`,3.2);
  return s;
}
// โครงตัว (พิกัดของตัวเอง: สะโพก = 0,0 ขนาด s=1 ก่อนกลับด้าน) · handL/handR = จุดที่มือต้องไปถึง (ข้อศอกงอออกด้านนอก/ลงล่างเอง)
// ---- แรงเหวี่ยงแบบสปริง (แนวคิดจาก Lemo-Opuscar stick-explainer: ทุกข้อต่อไล่ตามท่าเป้าหมายด้วยสปริงหน่วง แขนท่อนล่าง/หัวช้ากว่า = มาทีหลังแล้วเลยนิดหนึ่ง
// โค้ดต้นฉบับ MIT (c) 2026 SecondFirst Pty Ltd t/a LemoLab) · ของเราเฟรมวาดไม่เรียงลำดับ (แบ่งหลายส่วนพร้อมกัน) จึงคิดแบบไม่มีสถานะ: ผลรวมของการตอบสนองต่อขั้นบันได
const popS=(tau,w=17,z=.45)=>{if(tau<=0)return 0;const wd=w*Math.sqrt(1-z*z);return 1-Math.exp(-z*w*tau)*(Math.cos(wd*tau)+z*w/wd*Math.sin(wd*tau));};
const pop=(t,t0,w=17,z=.45)=>popS(t-t0,w,z);  // 0 -> 1 เด้งเลยหนึ่งทีแล้วนิ่ง (ของโผล่ ยกมือ)
function follow(t,rows,w=13,z=.58){
  if(!rows||!rows.length)return 0;
  const last=rows[rows.length-1];if(t-last[0]>7/(z*w))return last[1];  // นิ่งแล้ว = ค่าสุดท้ายเป๊ะ
  let v=rows[0][1];
  for(let i=1;i<rows.length;i++){const u=popS(t-rows[i][0],w,z);if(!u)break;const a=rows[i-1][1],b=rows[i][1];
    v=Array.isArray(v)?v.map((x,j)=>x+(b[j]-a[j])*u):v+(b-a)*u;}
  return v;
}
const SPR={x:[20,.8],y:[20,.8],s:[20,.8],lean:[13,.6],rot:[13,.6],headRot:[9,.42],look:[9,.42],lookY:[9,.42],sx:[24,.45],sy:[24,.45],
  yawn:[16,.7],talk:[16,.7],legs:[20,.8],handL:[11,.5],handR:[11,.5]};
const isKeys=v=>Array.isArray(v)&&Array.isArray(v[0]);
const seedOf=o=>rnd([...(String(o.who)+String(o.shirt)+o.hair+o.hairColor+o.age+(o.hat||'')+(o.scarf||''))].reduce((a,c)=>a+c.charCodeAt(0),0));
// ค่าใดของ man() เป็นคีย์เฟรม [[เวลา,ค่า],...] ได้: ตัวคนตามด้วยสปริงของส่วนนั้น (แขนบนเร็ว แขนล่าง/หัวช้า) + โยกตัวเบาๆ คนละจังหวะ
const whoOf=o=>CAST[o.who]?o.who:(/long|bun/.test(o.hair||'')||CAST.woman&&!CAST.man?'woman':'man');
function plain(o){
  const t=o.t??0,q={...o};q.who=whoOf(o);
  const unwrap=rows=>{let prev=null;return rows.map(([tt,v])=>{prev=prev?v.map((x,j)=>near(prev[j],x)):v;return [tt,prev];});};
  if(isKeys(q.legs))q.legs=unwrap(q.legs);
  for(const k in SPR)if(isKeys(q[k]))q[k]=follow(t,q[k],...SPR[k]);
  if(isKeys(q.arms)){const rows=unwrap(q.arms),cur=rows.filter(r=>r[0]<=t).pop()||rows[0];
    if(String(cur[1])===String(ARMS.pray))q.arms=ARMS.pray;
    else{const up=follow(t,rows,13,.58),lo=follow(t,rows,9.5,.46);q.arms=[up[0],lo[1],up[2],lo[3]];}}
  if(o.t!==undefined){const ph=seedOf(o)*6.3;q.lean=(q.lean||0)+.8*Math.sin(t*1.05+ph);
    if(!q.handL&&!q.handR&&Array.isArray(q.arms)&&String(q.arms)!==String(ARMS.pray)){const a=2*Math.sin(t*1.5+ph);q.arms=[q.arms[0]-a,q.arms[1],q.arms[2]+a,q.arms[3]];}}
  return q;
}
// สัดส่วนหุ่นจิบิสีน้ำ (ชิ้นส่วนที่ Codex วาดไว้ใน stickman/cast/) หน่วย = px ที่ s=1 สูงรวมราว 365
const PUP={trunk:90,ua:50,fa:45,th:55,sh:65,head:162,shX:26,hipX:13};
// ไหล่/โคนขา/ขนาดกางเกง อ่านจากภาพของตัวนั้น (ภาพลำตัวย่อให้คอถึงสะโพก = trunk)
function geom(who){const c=CAST[who]||{},T=c.torso,Hp=c.hips;if(!T||!Hp)return {shX:PUP.shX,shY:14,hipX:PUP.hipX,hipY:4,hsc:0};
  const st=PUP.trunk/(T.b[1]-T.a[1]),hsc=T.bw*st*.98/Hp.w;
  return {shX:(T.a[0]-T.sh[0])*st,shY:(T.sh[1]-T.a[1])*st,hipX:(Hp.a[0]-Hp.leg[0])*hsc,hipY:(Hp.leg[1]-Hp.a[1])*hsc,hsc};}
function rig(o){
  const kid=o.age==='kid',old=o.age==='old',k=kid?.72:1,lean=o.lean||0,trunk=PUP.trunk*(kid?.78:1),hs=kid?1.15:1;
  const g=geom(o.who),tk=trunk/PUP.trunk,neck=[Math.sin(rad(lean))*trunk,-Math.cos(rad(lean))*trunk],sh=[neck[0]*(1-g.shY*tk/trunk),neck[1]+g.shY*tk],head=[neck[0]*1.05,neck[1]-75*hs*k];
  const ls=[sh[0]-g.shX*tk,sh[1]],rs=[sh[0]+g.shX*tk,sh[1]],arms=o.arms||ARMS.rest,pray=String(arms)===String(ARMS.pray),sit=String(o.legs)===String(LEGS.sit),legs=sit?[100,90,80,90]:o.legs||LEGS.stand;
  const tgt=h=>h&&[h[0]*k,h[1]*k],A1=PUP.ua*k,A2=PUP.fa*k;
  const hl=tgt(o.handL)||(pray?[sh[0]-4,sh[1]+40*k]:null),hr=tgt(o.handR)||(pray?[sh[0]+4,sh[1]+40*k]:null);
  const la=hl?ik(ls,hl,A1,A2,-1):limb(ls,arms[0],arms[1],A1,A2),ra=hr?ik(rs,hr,A1,A2,1):limb(rs,arms[2],arms[3],A1,A2);
  const ll=limb([-g.hipX*tk,g.hipY*tk],legs[0],legs[1],PUP.th*k*(sit?.25:1),PUP.sh*k),rl=limb([g.hipX*tk,g.hipY*tk],legs[2],legs[3],PUP.th*k*(sit?.25:1),PUP.sh*k);  // นั่งหันหน้า = ต้นขาพุ่งเข้ากล้อง (สั้นลง)
  const drop=162-Math.max(ll[1][1]+14*k,ll[2][1],rl[1][1]+14*k,rl[2][1]);  // พื้นรองเท้า/เข่าแตะพื้นเสมอ ย่อ นั่ง คุกเข่า เด็ก ก็ไม่ลอย
  return {sit,g,tk,kid,old,k,lean,neck,sh,head,hs,la,ra,ll,rl,drop,pray:pray&&!o.handL&&!o.handR};
}
// หายใจ + กะพริบตาเอง เมื่อส่งเวลา t มา (แต่ละคนจังหวะไม่ตรงกัน)
function life(o){
  let sx=o.sx??1,sy=o.sy??1,blink=o.blink??0;
  if(o.t!==undefined){const seed=seedOf(o),b=Math.sin(o.t*Math.PI*2/3.4+seed*6);
    sy*=1+.012*b;sx*=1-.006*b;
    if(o.blink===undefined){const p=(o.t+seed*3.9)%3.9;blink=p<.16?Math.sin(Math.PI*p/.16):0;}}
  return {sx,sy,blink};
}
// เท้าเป็นจุดหมุน/ยืดหด: sx,sy = ยืด-หดทั้งตัว (หด sy .7 ตอนกระแทกพื้น ยืด sy 1.2 ตอนลอย) · rot = เอียงทั้งตัวรอบเท้า
function toWorld(o,p,L,drop){const s=o.s??1,rot=rad(o.rot||0);let x=p[0]*(o.flip?-1:1),y=p[1]+drop-162;
  x*=s*L.sx;y*=s*L.sy;return [(o.x||0)+x*Math.cos(rot)-y*Math.sin(rot),(o.y||0)+162*s+x*Math.sin(rot)+y*Math.cos(rot)];}
// handAt(opts,'R'|'L') = ตำแหน่งมือบนจอของคนที่วาดด้วย opts เดียวกัน (ใช้ผูกของให้อยู่ในมือ)
function handAt(o,side='R'){o=plain(o);const r=rig(o);return toWorld(o,(side==='L'?r.la:r.ra)[2],life(o),r.drop);}
// เส้นโค้งหนาเท่ากัน (ใช้วาดของ/เส้นทั่วไป)
const hose=(p,m,e,w,col=INK,k=.8)=>{const md=[(p[0]+e[0])/2,(p[1]+e[1])/2],c=[m[0]+(m[0]-md[0])*k,m[1]+(m[1]-md[1])*k];return P(`M${n(p[0])} ${n(p[1])}Q${n(c[0])} ${n(c[1])} ${n(e[0])} ${n(e[1])}`,w,'none',col);};
// ---- หุ่นเชิดตัวการ์ตูนจิบิสีน้ำ: ชิ้นส่วนภาพที่ Codex วาดครั้งเดียว (stickman/cast/<ตัว>/) render.cjs โหลดใส่ CAST ก่อนวาด ----
// แต่ละชิ้นวางด้วยจุดต่อข้อ a->b ของภาพให้ตรงกับข้อต่อของโครง (หมุน+ย่อขยายเท่ากันทุกทิศ) ภาพเดียวกันใช้ซ้ำผ่าน <use> ไม่ฝังซ้ำ
const CAST={},USED=new Set();
function setCast(c){for(const k in CAST)delete CAST[k];Object.assign(CAST,c);}
function castDefs(){let d='';for(const id of USED){const [w,p]=id.split('/'),pt=CAST[w]&&CAST[w][p];if(pt)d+=`<image id="c-${w}-${p}" width="${pt.w}" height="${pt.h}" href="${pt.href}"/>`;}USED.clear();return d?`<defs>${d}</defs>`:'';}
const deg=r=>r*180/Math.PI;
// wf = คูณความหนา · ws = มาตราส่วนแนวกว้างตรงๆ (ให้ท่อนต่อกันกว้างเท่ากันพอดี ไม่เป็นขั้น)
function piece(who,name,P0,E,mirror=false,wf=1,ws=0){
  const pt=CAST[who]&&CAST[who][name];if(!pt)return '';USED.add(who+'/'+name);
  const vx=(pt.b[0]-pt.a[0])*(mirror?-1:1),vy=pt.b[1]-pt.a[1],sc=Math.hypot(E[0]-P0[0],E[1]-P0[1])/Math.hypot(vx,vy);
  const r=deg(Math.atan2(E[1]-P0[1],E[0]-P0[0])-Math.atan2(vy,vx));
  return `<use href="#c-${who}-${name}" transform="translate(${n(P0[0])} ${n(P0[1])}) rotate(${n(r)}) scale(${n((mirror?-1:1)*(ws||sc*wf))} ${n(sc)}) translate(${n(-pt.a[0])} ${n(-pt.a[1])})"/>`;
}
const HEADS={smile:'smile',flat:'smile',talk:'talk',o:'shock',happy:'laugh',laugh:'laugh',sad:'sad',worried:'sad',cry:'cry',shock:'shock',angry:'angry',strain:'angry',sleep:'sleep'};
function man(o={}){
  o=plain(o);
  let {x=0,y=0,s=1,yawn=0,look=0,mood='smile',flip=false,talk=0,rot=0,headRot=0,sweat=false,who}=o;
  const r=rig(o),{k,neck,hs,la,ra,ll,rl,pray}=r,Lf=life(o),c=CAST[who]||{};
  let b='';
  if(r.old&&ra[2][1]>neck[1]+20&&ra[2][0]>0)b+=L([ra[2],[ra[2][0]+10,166-r.drop]],6,BROWN);  // ไม้เท้าจากมือขวาถึงพื้น
  // ต่อท่อนให้กว้างเท่ากันที่รอยต่อ: ต้นขา = ปากขากางเกง, หัวหน้าแข้ง = ปลายต้นขา, หัวแขนล่าง = ปลายแขนบน
  const chain=(up,lo,upW)=>{const U=c[up],D=c[lo];if(!U||!D)return [0,0];const su=upW/U.tw;return [su,(U.botw||U.tw)*su*.98/(D.topw||D.tw)];};
  const [st,ss]=chain('thigh','shin',c.hips?(c.hips.legw||c.hips.w*.36)*r.g.hsc*r.tk*.98:0);
  const leg=(l,m)=>piece(who,'shin',l[1],l[2],m,1,ss)+piece(who,'thigh',l[0],l[1],m,1,st);
  b+=leg(ll,true)+leg(rl,false);
  const T=c.torso,Hp=c.hips;
  if(Hp&&T){const sc=r.g.hsc*r.tk;USED.add(who+'/hips');  // กางเกงกว้างเท่าชายเสื้อ
    b+=`<use href="#c-${who}-hips" transform="rotate(${n(r.lean*.3)}) scale(${n(sc)}) translate(${n(-Hp.a[0])} ${n(-Hp.a[1])})"/>`;}
  const [su,sf]=chain('uarm','farm',T?T.w*PUP.trunk/(T.b[1]-T.a[1])*.17*r.tk:0);  // แขนกว้างราว 1/6 ของเสื้อ
  const arm=(a,m)=>piece(who,'farm',a[1],a[2],m,1,sf)+piece(who,'uarm',a[0],a[1],m,1,su);  // แขนบน(ตัดตรง)ทับหัวมนของแขนล่าง = ศอกเนียน
  const front=a=>a[2][1]<neck[1]-30||pray;                    // มือที่ยกสูงกว่าคอ (ปิดหน้า ตบหน้าผาก) วาดทับหัว
  const cross=a=>!front(a)&&(Math.abs(a[2][0]-neck[0]*.5)<r.g.shX*r.tk*.9||Math.abs(a[1][0]-neck[0]*.5)<r.g.shX*r.tk*.6);  // มือ/ศอกเข้ามาหน้าตัว
  const back=a=>!front(a)&&!cross(a);
  b+=(back(la)?arm(la,true):'')+(back(ra)?arm(ra,false):'');  // แขนข้างตัวอยู่หลังเสื้อ: แขนเสื้อของตัวเสื้อคลุมโคนแขน
  b+=piece(who,'torso',neck,[0,0]);  // ลำตัววางจากคอลงสะโพก
  b+=(cross(la)?arm(la,true):'')+(cross(ra)?arm(ra,false):'');
  // หัว: หันข้าง (look) / พูด (talk) / กะพริบ / อารมณ์ (mood)
  let hn=HEADS[mood]||'smile';
  if(yawn>.45)hn='laugh';
  else if(Lf.blink>.6&&hn!=='laugh'&&hn!=='cry')hn='sleep';
  else if(talk>.25&&(hn==='smile'||hn==='laugh'))hn='talk';
  const side=Math.abs(look)>.35&&(hn==='smile'||hn==='talk'),hm=side&&look<0;
  if(side)hn=hn==='talk'?'sideTalk':'side';
  const Hd=c[hn];
  if(Hd){const sc=PUP.head*k*hs/Hd.h;USED.add(who+'/'+hn);
    let h=`<use href="#c-${who}-${hn}" transform="scale(${n(hm?-sc:sc)} ${n(sc)}) translate(${n(-Hd.chin[0])} ${n(-Hd.chin[1])})"/>`;
    const R0=Hd.w*sc/2;
    if(sweat)h+=P(`M${R0*.8}-${PUP.head*.7}Q${R0*.8-5}-${PUP.head*.7-12} ${R0*.8} ${-PUP.head*.7+17}Q${R0*.8+5}-${PUP.head*.7-12} ${R0*.8}-${PUP.head*.7}Z`,2,'#9CC8E8',INK);
    b+=G(neck[0],neck[1]+8*k,1,r.lean*.5+headRot,h);}
  b+=(front(la)?arm(la,true):'')+(front(ra)?arm(ra,false):'');
  if(flip)b=FLIP(b);
  return `<g transform="translate(${n(x)} ${n(y+162*s)}) rotate(${n(rot)}) scale(${n(s*Lf.sx)} ${n(s*Lf.sy)}) translate(0 ${n(r.drop-162)})">${b}</g>`;
}

// ท่าแขน/ขาสำเร็จรูป (ใช้กับ man({arms: ARMS.up}) หรือค่อยๆ เปลี่ยนด้วย pose(ARMS.rest, ARMS.up, u))
const ARMS={rest:[115,100,65,80],up:[-150,-122,-30,-58],wave:[115,100,-25,-75],point:[115,100,-5,-5],hips:[150,60,30,120],
  hug:[30,-10,150,190],cry:[-160,-52,-20,-128],shrug:[170,-120,10,-60],think:[115,100,-20,-150],reach:[-160,-170,-20,-10],
  carry:[60,-30,120,210],pray:[122,-46,58,-134],droop:[100,95,80,85],cheer:[-130,-100,-50,-80]};
// มือไปวางที่จุด (ใส่ด้วย man({...HANDS.cover})) พิกัดของตัวเอง: สะโพก = 0,0, หัวอยู่ราว y -165 (คาง -84 หัวบนสุด -246), x บวก = ขวาจอ
const HANDS={cover:{handL:[-26,-140],handR:[26,-140]},facepalm:{handR:[16,-168]},chin:{handR:[10,-92]},shh:{handR:[4,-112]},
  ears:{handL:[-80,-150],handR:[80,-150]},chest:{handL:[-10,-52],handR:[10,-52]},heart:{handR:[-14,-58]},
  hold:{handL:[-34,-26],handR:[34,-26]},overhead:{handL:[-62,-160],handR:[62,-160]},push:{handL:[104,-66],handR:[114,-56]},
  pull:{handL:[48,-36],handR:[78,-40]},grab:{handR:[96,-16]}};
const LEGS={stand:[98,90,82,90],wide:[125,105,55,75],sit:[180,90,0,90],kneel:[90,180,60,90],jump:[150,60,30,120],
  lunge:[130,122,52,100],crouch:[155,72,25,108],step:[100,92,72,88]};
const near=(v,b)=>v+((((b-v)%360)+540)%360-180);  // มุมเป้าหมายที่ใกล้ที่สุด (หมุนทางสั้น ไม่เหวี่ยงแขนอ้อมตัว)
const pose=(a,b,u)=>a.map((v,i)=>mix(v,near(v,b[i]),clamp(u)));
const STRETCH=ARMS.up;
const armsAt=(u,rest=ARMS.rest)=>pose(rest,STRETCH,u);
// เดิน/วิ่ง: เวลา t → มุมขา (ใส่ใน man({legs: walk(t)}))
const walk=(t,speed=1)=>{const a=Math.sin(t*speed*9)*22;return[90+a,92+a*.6,90-a,92-a*.6];};
const run=(t)=>{const a=Math.sin(t*14)*38;return[90+a,110+a,90-a,110-a];};
// คีย์เฟรม: track(t, [[เวลา, ค่า, ease], ...]) ค่าเป็นตัวเลขหรืออาร์เรย์ (ท่า/จุดมือ) · ease ของแถวคือช่วงที่วิ่งเข้าแถวนั้น
function track(t,rows){
  if(!rows||!rows.length)return 0;
  const val=(a,b,u)=>Array.isArray(a)?a.map((v,i)=>mix(v,b[i],u)):mix(a,b,u);
  if(t<=rows[0][0])return rows[0][1];
  for(let i=1;i<rows.length;i++){const [t1,v1,e='io']=rows[i];if(t<=t1){const [t0,v0]=rows[i-1];return val(v0,v1,(E[e]||E.io)(clamp((t-t0)/((t1-t0)||1e-6))));}}
  return rows[rows.length-1][1];
}
// spring = สั่นแล้วค่อยๆ หยุดหลังกระแทกที่ t0 (1 -> 0) ใช้กับยืดหด/ของที่ยังไหวตาม · hop = ลอยขึ้นเป็นโค้ง 0..1..0 ในช่วง t0..t0+dur
const spring=(t,t0,f=2.2,d=6)=>t<t0?0:Math.exp(-d*(t-t0))*Math.cos(2*Math.PI*f*(t-t0));
const hop=(t,t0,dur=.4)=>t<t0||t>t0+dur?0:Math.sin(Math.PI*(t-t0)/dur);

// ---- ของประกอบ (วาดรอบจุด 0,0 แล้ววางด้วย G(x,y,scale,rotate, ...)) ----
function burst(r,color=RED,k=10,w=7){let s='';for(let i=0;i<k;i++){const a=rad(i*360/k+8);s+=P(`M${n(Math.cos(a)*r*.7)} ${n(Math.sin(a)*r*.7)}L${n(Math.cos(a)*r)} ${n(Math.sin(a)*r)}`,w,'none',color);}return s;}
function sparkle(r=40,color=YELLOW){return P(`M0 ${-r}Q${r*.12} ${-r*.12} ${r} 0Q${r*.12} ${r*.12} 0 ${r}Q${-r*.12} ${r*.12} ${-r} 0Q${-r*.12} ${-r*.12} 0 ${-r}Z`,5,color);}
function eyePair(look=0){return P('M-165 0Q-86-100-12 0Q-84 89-165 0Z',9,WHITE)+P('M10 0Q88-100 167 0Q88 89 10 0Z',9,WHITE)+C(-86+look*30,-3,26)+C(88+look*30,-3,26)+C(-95+look*30,-12,7,WHITE)+C(79+look*30,-12,7,WHITE);}
function bigMouth(u){return P(`M-230 0Q0 ${n(-60-120*u)} 230 0Q0 ${n(60+150*u)} -230 0Z`,12,'#3A1F22')+`<ellipse cx="0" cy="${n(30+55*u)}" rx="${n(70+30*u)}" ry="${n(18+20*u)}" fill="#D9776E"/>`;}
function brain(glow=0){
  let s=P('M-150 40Q-190-10-150-70Q-140-130-70-135Q-30-175 30-150Q100-170 140-110Q195-80 170-10Q190 60 120 85Q80 120 20 100Q-40 125-90 95Q-150 95-150 40Z',10,glow>0?`rgb(${n(mix(242,228,clamp(glow)))},${n(mix(198,90,clamp(glow)))},${n(mix(192,80,clamp(glow)))})`:PINK);
  return s+P('M-95-90Q-60-60-90-25Q-120 10-80 40M-10-130Q-30-80 5-55Q40-30 5 5Q-25 40 10 80M75-110Q55-70 90-45Q125-15 95 30',7,'none',INK);
}
function heart(fill=RED){return P('M0 60Q-90 0-90-45Q-90-95-45-95Q-12-95 0-60Q12-95 45-95Q90-95 90-45Q90 0 0 60Z',8,fill);}
function brokenHeart(u=1,fill=RED){const d=26*clamp(u);return G(-d,0,1,-8*u,`<path d="M0 60Q-90 0-90-45Q-90-95-45-95Q-12-95 0-60L-12-30L8-5L-6 25Z" fill="${fill}" stroke="${INK}" stroke-width="8" stroke-linejoin="round"/>`)+G(d,0,1,8*u,`<path d="M0 60Q90 0 90-45Q90-95 45-95Q12-95 0-60L-12-30L8-5L-6 25Z" fill="${fill}" stroke="${INK}" stroke-width="8" stroke-linejoin="round"/>`);}
function mirror(){return P('M-170-260H170V260H-170Z',14,GLASS)+P('M-110-200L-40-270M-120-120L40-280M90 200L150 140',6,'none',WHITE)+P('M-190 270H190',14);}
function hand(){return P('M-360 41L-104 41Q-82 45-51 66L-16 82Q12 95 23 78Q30 66 7 51L-13 39L105 39Q128 40 131 24Q132 8 111 7L16 7L139 0Q160-1 159-17Q157-32 136-29L13-21L124-43Q144-47 139-62Q133-76 111-69L-5-47L78-78Q98-85 91-101Q83-114 61-103L-53-56Q-95-39-115-37L-360-42Z',8,WHITE);}
function bowl(fish=1){return G(0,-70,fish,0,P('M-70 0Q-20-40 40-10L70-35L65 20L40 0Q-20 40-70 0Z',8,'#F0A23B')+C(-38,-6,6))+P('M-150-20H150Q140 90 0 95Q-140 90-150-20Z',10,RED)+P('M-120 25H120',6,'none',WHITE)+C(-50,55,9,WHITE)+C(0,62,9,WHITE)+C(50,55,9,WHITE);}
function qmark(color=RED){return T('?',0,40,150,color);}
function exclaim(color=RED){return T('!',0,40,150,color);}
const ground=(x1,x2,y)=>P(`M${x1} ${y}Q${(x1+x2)/2} ${y+10} ${x2} ${y}`,5,'none','#B4ACA1');
// ลูกศรจาก (x1,y1) ไป (x2,y2) วาดออกมา u = 0..1 · bend = ความโค้ง
function arrow(x1,y1,x2,y2,u=1,color=RED,w=9,bend=0){
  u=clamp(u);if(u<=0)return '';const len=Math.hypot(x2-x1,y2-y1)||1;if(Math.abs(bend)>1)bend/=len;  // AI ชอบใส่ความโค้งเป็นพิกเซล
  const mx=(x1+x2)/2-(y2-y1)*bend,my=(y1+y2)/2+(x2-x1)*bend;
  const bx=(k)=>[(1-k)*(1-k)*x1+2*(1-k)*k*mx+k*k*x2,(1-k)*(1-k)*y1+2*(1-k)*k*my+k*k*y2];
  const pts=[];for(let i=0;i<=16;i++)pts.push(bx(u*i/16));
  const [ex,ey]=pts[16],[px,py]=pts[14],a=Math.atan2(ey-py,ex-px);
  return L(pts,w,color)+P(`M${n(ex-Math.cos(a-.5)*30)} ${n(ey-Math.sin(a-.5)*30)}L${n(ex)} ${n(ey)}L${n(ex-Math.cos(a+.5)*30)} ${n(ey-Math.sin(a+.5)*30)}`,w,'none',color);
}
// กล่องคำพูด (ข้อความไทยสั้นๆ) หางชี้ไปทาง tail = 'left'|'right'|'down'
function bubble(text,w=260,h=110,tail='down',fill=WHITE,size=48){
  const t=tail==='left'?`M${-w/2+30} ${h/2-10}L${-w/2-30} ${h/2+40}L${-w/2+70} ${h/2}`:tail==='right'?`M${w/2-30} ${h/2-10}L${w/2+30} ${h/2+40}L${w/2-70} ${h/2}`:`M-30 ${h/2-4}L-10 ${h/2+50}L30 ${h/2-4}`;
  return P(t,8,fill)+R(-w/2,-h/2,w,h,fill,8,INK,h/2)+P(t,0,fill,'none')+T(text,0,size*.36,size);  // ทับรอยต่อหางกับกรอบ
}
function sign(text,w=320,h=120,fill=YELLOW,size=56){return R(-w/2,-h/2,w,h,fill,9,INK,14)+T(text,0,size*.36,size);}
function house(w=260,fill=WHITE){return P(`M${-w/2} 0V${-w*.6}L0 ${-w*1.05}L${w/2} ${-w*.6}V0Z`,10,fill)+R(-w*.13,-w*.36,w*.26,w*.36,BROWN,8,INK,4)+R(-w*.38,-w*.52,w*.18,w*.16,GLASS,7,INK,3)+R(w*.2,-w*.52,w*.18,w*.16,GLASS,7,INK,3);}
function tree(h=300){return L([[0,0],[0,-h*.55]],22,BROWN)+C(0,-h*.7,h*.3,GREEN,9)+C(-h*.18,-h*.55,h*.2,GREEN,9)+C(h*.2,-h*.58,h*.2,GREEN,9);}
function sun(r=70,t=0){let s='';for(let i=0;i<12;i++){const a=rad(i*30+t*20);s+=P(`M${n(Math.cos(a)*r*1.25)} ${n(Math.sin(a)*r*1.25)}L${n(Math.cos(a)*r*1.6)} ${n(Math.sin(a)*r*1.6)}`,8,'none',YELLOW);}return s+C(0,0,r,YELLOW,9);}
function moon(r=70){return P(`M${r*.3} ${-r}A${r} ${r} 0 1 0 ${r*.3} ${r}A${r*.8} ${r*.8} 0 1 1 ${r*.3} ${-r}Z`,9,YELLOW);}
function cloud(w=240,fill=WHITE){return P(`M${-w/2} 30Q${-w/2-10} -20 ${-w/4} -25Q${-w/5} -75 ${w/10} -60Q${w/3} -85 ${w/2-20} -30Q${w/2+20} 0 ${w/2-10} 30Z`,8,fill);}
function phone(glow=0){return R(-60,-110,120,220,INK,0,INK,22)+R(-48,-92,96,170,glow>0?`rgb(${n(mix(217,250,glow))},${n(mix(226,240,glow))},${n(mix(229,200,glow))})`:GLASS,0,INK,8)+C(0,95,7,GRAY);}
function clock(hour=3,minute=0){const ha=rad(hour*30+minute/2-90),ma=rad(minute*6-90);return C(0,0,100,WHITE,10)+L([[0,0],[Math.cos(ha)*55,Math.sin(ha)*55]],11)+L([[0,0],[Math.cos(ma)*80,Math.sin(ma)*80]],7)+C(0,0,9);}
function coin(){return C(0,0,55,YELLOW,8)+T('฿',0,22,64,INK);}
function box(w=220,h=160,fill='#D9B48F'){return R(-w/2,-h,w,h,fill,9,INK,6)+P(`M${-w/2} ${-h*.72}H${w/2}`,6);}
function door(open=0){return R(-80,-260,160,260,WHITE,9,INK,6)+P(`M-80-260L${n(-80+160*(1-open))} ${n(-260+20*open)}V${n(-20*open)}L-80 0Z`,9,BROWN)+C(n(-80+130*(1-open)),-130,7);}
function bed(){return R(-200,-70,400,70,WHITE,9)+R(-210,-150,40,150,BROWN,9,INK,6)+R(-160,-110,110,45,GLASS,7,INK,20);}
function table(w=300){return L([[-w/2,-120],[w/2,-120]],16,BROWN)+L([[-w/2+30,-120],[-w/2+30,0]],12,BROWN)+L([[w/2-30,-120],[w/2-30,0]],12,BROWN);}
function chair(){return L([[-50,-200],[-50,0]],12,BROWN)+L([[-50,-90],[50,-90],[50,0]],12,BROWN);}
function car(fill=BLUE){return P('M-200 0V-60Q-190-80-150-85L-100-140H80L140-85Q190-80 200-55V0Z',9,fill)+R(-85,-128,75,40,GLASS,6,INK,6)+R(5,-128,70,40,GLASS,6,INK,6)+C(-110,0,36,INK)+C(110,0,36,INK)+C(-110,0,14,GRAY)+C(110,0,14,GRAY);}
function star(r=50,fill=YELLOW){let d='';for(let i=0;i<10;i++){const a=rad(i*36-90),k=i%2?r*.45:r;d+=`${i?'L':'M'}${n(Math.cos(a)*k)} ${n(Math.sin(a)*k)}`;}return P(d+'Z',7,fill);}
function tear(fill=BLUE){return P('M0-30Q22 4 0 14Q-22 4 0-30Z',4,fill,fill);}
function sweat(){return P('M0-26Q18 4 0 14Q-18 4 0-26Z',4,GLASS,INK);}
function flower(fill=PINK){let s='';for(let i=0;i<5;i++){const a=rad(i*72);s+=C(Math.cos(a)*28,Math.sin(a)*28,22,fill,6);}return L([[0,30],[0,150]],9,GREEN)+s+C(0,0,18,YELLOW,6);}
function gift(fill=RED){return R(-90,-150,180,150,fill,9,INK,6)+L([[0,-150],[0,0]],16,YELLOW)+P('M0-150Q-50-210-60-160Q-50-140 0-150Q50-210 60-160Q50-140 0-150Z',7,YELLOW);}
function letter(){return R(-120,-80,240,160,WHITE,9,INK,6)+P('M-120-80L0 10L120-80',8);}
function pill(fill=RED){return `<g transform="rotate(-30)">${R(-70,-28,140,56,WHITE,8,INK,28)}${P('M0-28V28',0)}<path d="M-70 0A28 28 0 0 1-42-28H0V28H-42A28 28 0 0 1-70 0Z" fill="${fill}" stroke="${INK}" stroke-width="8"/></g>`;}
function cat(mood='smile',fill=YELLOW){return P('M-70 0Q-80-70-40-90L-55-140L-15-105Q0-110 15-105L55-140L40-90Q80-70 70 0Z',9,fill)+G(0,-42,.62,0,face(0,0,mood).replace(/^<circle[^>]*>/,''))+P('M70-10Q130-30 120-90',10,'none',INK);}
function zz(t=0){return G(0,-20*((t*1.5)%1),1,0,T('...',0,0,60,GRAY),1-((t*1.5)%1));}
// เส้นความเร็ว/สั่น · กรอบ
function speed(len=160,k=4,color=GRAY){let s='';for(let i=0;i<k;i++)s+=P(`M0 ${i*30-k*15}H${-len+i*20}`,6,'none',color);return s;}
function shake(t,at,amp=8,dur=.2){const d=t-at;return d>=0&&d<dur?Math.sin(d*90)*amp*(1-d/dur):0;}
function ring(r,u,color=RED,w=8){return C(0,0,r*clamp(u),'none',w*(1-clamp(u))+1,color);}

// ---- ฉากหลังวาดจากโค้ด (ไม่เสียโควตาวาดรูป) แบบสเก็ตช์ปากกา+สีน้ำ: เส้นสั่นๆ เลยมุม บางเส้นขาดช่วง สีน้ำ 2 ชั้นขอบขรุขระเหลื่อมเส้น ขอบสีแห้งเข้มกว่า
// เงาผสมม่วงเทาเย็น ของไกลผสมหมอก เมฆ = กระดาษที่เว้นไว้มีท้องเมฆสีจาง (แนวคิดจาก Lemo-Opuscar urban-sketch, MIT (c) 2026 SecondFirst Pty Ltd t/a LemoLab) · ไม่แย่งความเด่นของตัวคน ----
// kind: town | park | room | night | sea | class · เต็มกรอบ x,y,w,h พื้นอยู่ที่ gy · seed เปลี่ยนการจัดวาง · วาดก่อนตัวละครเสมอ
const SK='#9C8E80';
const hash=(i,s=0)=>{const v=Math.sin(i*127.1+s*311.7+.5)*43758.5453;return v-Math.floor(v);};
const jit=(i,a)=>(hash(i,7)-.5)*2*a;
// เส้นดินสอผ่านจุด (ไม่ปิด) · เลยปลายเส้นเล็กน้อยแบบสเก็ตช์
function pencil(pts,sd=0,w=2.2,col=SK){
  if(pts.length<2)return '';
  if(pts.length===2){const [a,b]=pts,L=Math.hypot(b[0]-a[0],b[1]-a[1]);
    if(L>140&&hash(sd,3)<.45){const u=.3+.4*hash(sd,5),g=7/L,m=(k)=>[a[0]+(b[0]-a[0])*k,a[1]+(b[1]-a[1])*k];return pencil([a,m(u-g)],sd+1,w,col)+pencil([m(u+g),b],sd+2,w,col);}}
  const [a,b]=pts,[y_,z]=pts.slice(-2),ov=(p,q,k)=>{const d=Math.hypot(q[0]-p[0],q[1]-p[1])||1;return [p[0]+(p[0]-q[0])/d*k,p[1]+(p[1]-q[1])/d*k];};
  const ps=[ov(a,b,5),...pts.slice(1,-1),ov(z,y_,5)];if(pts.length===2)ps.splice(1,0);
  const all=pts.length===2?[ov(a,b,5),ov(b,a,5)]:[ov(a,b,5),...pts.slice(1,-1),ov(z,y_,5)];
  let d=`M${n(all[0][0]+jit(sd,1.2))} ${n(all[0][1]+jit(sd+1,1.2))}`;
  for(let i=1;i<all.length;i++){const [x0,y0]=all[i-1],[x1,y1]=all[i];
    d+=`Q${n((x0+x1)/2+jit(sd+i*3,2.4))} ${n((y0+y1)/2+jit(sd+i*5,2.4))} ${n(x1+jit(sd+i*7,1.2))} ${n(y1+jit(sd+i*9,1.2))}`;}
  return P(d,w,'none',col,'stroke-opacity=".85"');
}
// สีน้ำในรูปทรงปิด: 2 ชั้นขอบขรุขระ เหลื่อมจากเส้นนิดหน่อย + ขอบสีแห้งเข้มกว่า (ใช้ fill-opacity ไม่ใช้ opacity: librsvg เร็วกว่ามาก)
function roughD(pts,sd,dx,dy,amp=3.2,step=46){
  let d='';const k=pts.length;
  for(let i=0;i<k;i++){const a=pts[i],b=pts[(i+1)%k],L=Math.hypot(b[0]-a[0],b[1]-a[1]),m=Math.max(1,Math.round(L/step));
    for(let j=0;j<m;j++){const u=j/m,x=a[0]+(b[0]-a[0])*u+dx+jit(sd+i*17+j,amp),y=a[1]+(b[1]-a[1])*u+dy+jit(sd+i*17+j+90,amp);d+=`${d?'L':'M'}${n(x)} ${n(y)}`;}}
  return d+'Z';
}
function wash(pts,fill,sd=0,o=.8,dx=5,dy=4){
  return `<path d="${roughD(pts,sd,dx,dy)}" fill="${fill}" fill-opacity="${n(o*.62)}" stroke="${fill}" stroke-width="2.2" stroke-opacity="${n(o*.55)}"/>`+
    `<path d="${roughD(pts,sd+333,dx*.4,dy*1.3,4.5)}" fill="${fill}" fill-opacity="${n(o*.42)}"/>`;
}
const box4=(x,y,w,h)=>[[x,y],[x+w,y],[x+w,y+h],[x,y+h]];
const skBox=(x,y,w,h,fill,sd,o)=>(fill?wash(box4(x,y,w,h),fill,sd,o):'')+[0,1,2,3].map(i=>{const q=box4(x,y,w,h);return pencil([q[i],q[(i+1)%4]],sd+i*13);}).join('');
function blobD(cx,cy,r,sd,k=11,rough=.14){
  const pts=[];for(let i=0;i<k;i++){const a=i/k*Math.PI*2,rr=r*(1+jit(sd+i,rough));pts.push([cx+Math.cos(a)*rr,cy+Math.sin(a)*rr*.9]);}
  const m=(p,q)=>[(p[0]+q[0])/2,(p[1]+q[1])/2];let s=m(pts[k-1],pts[0]),d=`M${n(s[0])} ${n(s[1])}`;
  for(let i=0;i<k;i++){const p=pts[i],e=m(p,pts[(i+1)%k]);d+=`Q${n(p[0])} ${n(p[1])} ${n(e[0])} ${n(e[1])}`;}
  return d+'Z';
}
const blob=(cx,cy,r,fill,sd,o=.75)=>`<path d="${blobD(cx+5,cy+4,r,sd)}" fill="${fill}" fill-opacity="${o}"/>`+P(blobD(cx,cy,r*.98,sd+3),2.2,'none',SK,'stroke-opacity=".85"');
const hatch=(x,y,w,h,sd,gap=14)=>{let s='';for(let k=-h;k<w;k+=gap)s+=pencil([[x+Math.max(0,k),y+Math.max(0,-k)],[x+Math.min(w,k+h),y+Math.min(h,h-(k+h-w>0?k+h-w:0))]],sd+k,1.4);return s;};
const brush=(x1,x2,yy,col,sd,w=24)=>P(`M${n(x1)} ${n(yy)}Q${n((x1+x2)/2)} ${n(yy+jit(sd,8))} ${n(x2)} ${n(yy+jit(sd+1,6))}`,w,'none',col,'stroke-opacity=".55"');
function sketchTree(cx,gy,h,sd,fill='#B7CC93'){
  const r=h*.3,cy=gy-h*.68;let s=pencil([[cx-6,gy],[cx-4,gy-h*.5]],sd)+pencil([[cx+6,gy],[cx+4,gy-h*.5]],sd+2)+
    wash([[cx-6,gy],[cx-4,gy-h*.5],[cx+4,gy-h*.5],[cx+6,gy]],'#B49A80',sd+4,.8,2,0);
  const masses=[[0,0,1],[-.75,.35,.68],[.75,.3,.72],[-.35,-.45,.6],[.4,-.4,.62]];
  for(const [mx,my,mr] of masses)s+=`<path d="${blobD(cx+mx*r,cy+my*r,r*mr,sd+mx*9+my*7,10,.1)}" fill="${fill}" fill-opacity=".55"/>`;
  s+=`<path d="${blobD(cx+r*.35,cy+r*.35,r*.75,sd+21,9,.12)}" fill="${mixHex(fill,SHADE,.45)}" fill-opacity=".45"/>`;  // ก้อนเงาด้านขวาล่าง
  for(let i=0;i<14;i++){const a=hash(i,sd)*6.28,d=r*(.3+.85*hash(i+30,sd)),lx=cx+Math.cos(a)*d*1.2,ly=cy+Math.sin(a)*d*.8;
    s+=`<ellipse cx="${n(lx)}" cy="${n(ly)}" rx="${n(r*.09)}" ry="${n(r*.06)}" fill="${hash(i+60,sd)<.55?mixHex(fill,'#FFFBEA',.35):mixHex(fill,SHADE,.35)}" fill-opacity=".7"/>`;}
  s+=P(blobD(cx,cy-r*.05,r*1.42,sd+3,18,.07),2.2,'none',SK,'stroke-opacity=".8"');  // ขอบหยักหมึกเฉพาะขอบนอก
  return s;
}
const skCloud=(cx,cy,s,sd)=>{const d=`M${n(cx-80*s)} ${n(cy)}Q${n(cx-90*s)} ${n(cy-34*s)} ${n(cx-46*s)} ${n(cy-32*s)}Q${n(cx-26*s)} ${n(cy-70*s)} ${n(cx+16*s)} ${n(cy-52*s)}Q${n(cx+56*s)} ${n(cy-72*s)} ${n(cx+70*s)} ${n(cy-30*s)}Q${n(cx+98*s)} ${n(cy-18*s)} ${n(cx+84*s)} ${n(cy)}Z`;
  return `<path d="${d}" fill="${PAPER}" fill-opacity=".85"/>`+P(`M${n(cx-74*s)} ${n(cy+2)}Q${n(cx)} ${n(cy+10*s)} ${n(cx+80*s)} ${n(cy+2)}`,7*s,'none','#AFC1CF','stroke-opacity=".45"')+P(d.slice(0,-1),1.6,'none','#A9BCC8','stroke-opacity=".7"');};
const SHADE='#8E86A8',HAZE='#DCE3E8';
function mixHex(a,b,u){const h=x=>[1,3,5].map(i=>parseInt(x.slice(i,i+2),16)),A=h(a),B=h(b);return '#'+A.map((v,i)=>Math.round(v+(B[i]-v)*u).toString(16).padStart(2,'0')).join('');}
// แถวตึกไกลๆ สีผสมหมอก ไม่มีรายละเอียด
function farRow(x,X2,base,h,sd,col){let s='',xx=x-20;for(let i=0;xx<X2;i++){const w=60+70*hash(i,sd),hh=h*(.4+.6*hash(i+9,sd));s+=wash(box4(xx,base-hh,w,hh),col,sd+i*7,.55,0,0);xx+=w-6;}return s;}
function skHouse(x0,gy,w,hh,wall,roof,i,sd,lit){
  let s=skBox(x0,gy-hh,w,hh,wall,sd,.7);
  const top=[[x0-12,gy-hh],[x0+w/2,gy-hh-w*.3],[x0+w+12,gy-hh]];
  s+=wash(box4(x0+w*.72,gy-hh,w*.28,hh),mixHex(wall,SHADE,.45),sd+29,.75,0,0);  // ด้านเงาผสมม่วงเทาเย็น
  s+=wash(top,roof,sd+7,.7)+pencil([top[0],top[1]],sd+17)+pencil([top[1],top[2]],sd+19)+hatch(x0+w*.72,gy-hh+4,w*.28-4,hh-8,sd+23,22);
  const cols=Math.max(1,Math.floor(w/95));
  for(let c=0;c<cols;c++)for(let r=0;r<Math.floor(hh/125);r++){const wx=x0+(c+.5)*w/cols-16,wy=gy-hh+32+r*112;if(wy+46>gy-75)continue;
    s+=skBox(wx,wy,32,44,lit?(hash(i*7+c+r,sd)>.35?'#F2DC9A':'#7D86A0'):'#C7D5DC',sd+c*31+r*7,.8)+pencil([[wx+16,wy],[wx+16,wy+44]],sd+c+r,1.6);}
  const dx=x0+w/2-20;s+=skBox(dx,gy-66,40,66,lit?'#7D86A0':'#C9A98C',sd+51,.7);
  return s;
}
function backdrop(kind='town',x=0,y=0,w=1000,h=940,gy=y+h*.85,t=0,seed=1){
  GROUND=gy;const X2=x+w,Y2=y+h,sd=seed*100;let s=`<rect x="${n(x)}" y="${n(y)}" width="${n(w)}" height="${n(h)}" fill="${PAPER}"/>`;  // ฐานทึบสีกระดาษ: ฉากใหม่ปิดฉากเก่า ไม่เห็นสองฉากซ้อนกันตอนเปลี่ยน
  const drift=(i)=>x+((t*10+i*410)%(w+240))-120;
  if(kind==='room'||kind==='class'){
    const fl=gy-h*.16;
    s+=wash(box4(x-10,y-10,w+20,fl-y+10),kind==='room'?'#F1E6D4':'#E4EBDF',sd,.6,0,0);
    s+=wash(box4(x-10,fl,w+20,Y2-fl+10),kind==='room'?'#E2C7A6':'#E0CFB3',sd+3,.7,0,0)+pencil([[x,fl],[X2,fl]],sd+5,2.4);
    for(let i=1;i<5;i++)s+=pencil([[x+w*.05*i,fl+(Y2-fl)*i/5],[X2-w*.03*i,fl+(Y2-fl)*i/5]],sd+i*11,1.5);
    if(kind==='room'){const wx=x+w*.12,wy=y+h*.14,ww=w*.3,wh=h*.32;
      s+=skBox(wx,wy,ww,wh,'#D6E5EC',sd+20,.6)+pencil([[wx+ww/2,wy],[wx+ww/2,wy+wh]],sd+21)+pencil([[wx,wy+wh/2],[wx+ww,wy+wh/2]],sd+22)+skCloud(wx+ww*.45+((t*6)%30),wy+wh*.42,.4,sd);
      s+=wash([[wx-34,wy-12],[wx+18,wy-12],[wx+4,wy+wh*.5],[wx+22,wy+wh+26],[wx-40,wy+wh+26],[wx-22,wy+wh*.5]],'#E8B8A8',sd+23,.6)+pencil([[wx-30,wy-12],[wx-22,wy+wh*.5],[wx-38,wy+wh+26]],sd+24)+
        wash([[wx+ww+34,wy-12],[wx+ww-18,wy-12],[wx+ww-4,wy+wh*.5],[wx+ww-22,wy+wh+26],[wx+ww+40,wy+wh+26],[wx+ww+22,wy+wh*.5]],'#E8B8A8',sd+25,.6)+pencil([[wx+ww+30,wy-12],[wx+ww+22,wy+wh*.5],[wx+ww+38,wy+wh+26]],sd+26);
      s+=skBox(x+w*.68,y+h*.2,w*.16,h*.12,'#F5EEDF',sd+30,.6)+pencil([[x+w*.69,y+h*.3],[x+w*.74,y+h*.24],[x+w*.78,y+h*.28],[x+w*.81,y+h*.25],[x+w*.83,y+h*.3]],sd+31,1.8);
      s+=wash([[X2-w*.15,fl-70],[X2-w*.05,fl-70],[X2-w*.07,fl],[X2-w*.13,fl]],'#DDA28C',sd+33,.7)+pencil([[X2-w*.15,fl-70],[X2-w*.05,fl-70]],sd+34)+pencil([[X2-w*.15,fl-70],[X2-w*.13,fl],[X2-w*.07,fl],[X2-w*.05,fl-70]],sd+35)+
        blob(X2-w*.1,fl-112,44,'#C3D3AE',sd+36)+blob(X2-w*.135,fl-88,28,'#B5C9A0',sd+37);
    }else{const bx=x+w*.16,by=y+h*.12,bw=w*.68,bh=h*.3;
      s+=skBox(bx-12,by-12,bw+24,bh+24,'#D2B596',sd+40,.6)+skBox(bx,by,bw,bh,'#8FA898',sd+41,.75)+
        pencil([[bx+40,by+60],[bx+120,by+48],[bx+200,by+62]],sd+42,3,'#EEF3EE')+pencil([[bx+40,by+108],[bx+150,by+108]],sd+43,3,'#EEF3EE')+
        blob(x+w*.9,y+h*.1,36,'#F7F1E5',sd+44,.9)+pencil([[x+w*.9,y+h*.1],[x+w*.9,y+h*.1-22]],sd+45,2.4)+pencil([[x+w*.9,y+h*.1],[x+w*.9+15,y+h*.1+6]],sd+46,2.4);
    }
    return `<g ${BD_MARK}>${s}</g>`;
  }
  const hz=gy-h*.24,night=kind==='night';
  if(night){s+=wash(box4(x-10,y-10,w+20,hz-y+10),'#6E7C9C',sd,.55,0,0);
    for(let i=0;i<22;i++){const tw=.4+.5*(.5+.5*Math.sin(t*2.5+i*1.7));s+=C(x+hash(i,seed)*w,y+hash(i+50,seed)*(hz-y)*.6,1.6+1.6*hash(i+9),'#FFF4D0',0,'none').replace('/>',` fill-opacity="${n(tw)}"/>`);}
    s+=blob(X2-w*.17,y+h*.12,42,'#F4E6B4',sd+60,.85);}
  else{for(let i=0;i<3;i++){const ex=x+w*(.15+.35*i+.08*hash(i,seed)),ey=y+h*(.06+.05*hash(i+3,seed)),rx=w*(.22+.08*hash(i+5,seed)),ry=h*.05,pts=[];
    for(let j=0;j<16;j++){const a=j/16*6.283;pts.push([ex+Math.cos(a)*rx,ey+Math.sin(a)*ry*(Math.sin(a)>0?1.4:1)]);}s+=wash(pts,'#9FBCD6',sd+i*11,.32,0,0);}  // ก้อนสีน้ำฟ้าใหญ่ๆ จางๆ
    for(let i=0;i<2;i++)s+=skCloud(drift(i),y+h*(.12+.09*i),.7+.2*hash(i,seed),sd+i);}
  if(kind==='sea'){
    s+=pencil([[x+w*.55,hz-h*.12],[x+w*.64,hz-h*.165],[x+w*.74,hz-h*.15],[x+w*.82,hz-h*.12]],sd+70,2)+wash([[x+w*.55,hz-h*.12],[x+w*.64,hz-h*.165],[x+w*.74,hz-h*.15],[x+w*.82,hz-h*.12]],'#C4D3B6',sd+71,.7,2,2);
    s+=wash(box4(x-10,hz-h*.12,w+20,h*.12),'#B9D7DF',sd+72,.7,0,0)+pencil([[x,hz-h*.12],[X2,hz-h*.12]],sd+73);
    for(let i=0;i<3;i++){const wy=hz-h*.09+i*h*.028,o=(t*24+i*35)%70;let d=`M${n(x-o)} ${n(wy)}`;for(let k=0;k<w/70+2;k++)d+='q17 -6 35 0t35 0';s+=P(d,1.8,'none','#8FB3C0','stroke-opacity=".7"');}
    s+=wash(box4(x-10,hz,w+20,Y2-hz+10),'#EEE0C2',sd+74,.75,0,0)+pencil([[x,hz],[x+w*.3,hz+6+4*Math.sin(t*1.4)],[x+w*.7,hz+3],[X2,hz+5]],sd+75,2.2,'#A8C4CE');
    for(let i=0;i<16;i++){const px=x+hash(i,seed+3)*w,py=hz+30+hash(i+7,seed)*(Y2-hz-40);s+=pencil([[px,py],[px+8,py]],sd+80+i,1.4);}
    return `<g ${BD_MARK}>${s}</g>`;
  }
  if(kind==='park'){
    const hill=[[x-10,hz+4],[x,hz],[x+w*.25,hz-h*.12],[x+w*.55,hz-h*.04],[x+w*.8,hz-h*.14],[X2,hz-h*.05],[X2+10,hz+4]];
    for(let i=0;i<9;i++)s+=`<path d="${blobD(x+w*i/8,hz-h*.13,w*.08,sd+500+i,9,.1)}" fill="${mixHex('#7FA04A',HAZE,.6)}" fill-opacity=".5"/>`;  // แนวต้นไม้ไกลผสมหมอก
    s+=wash(hill,'#C3C96F',sd+90,.6,3,3)+pencil(hill.slice(1,-1),sd+91);
    s+=wash(box4(x-10,hz,w+20,Y2-hz+10),'#C3C96F',sd+92,.5,0,0);
    const path=[[x+w*.36,Y2],[x+w*.6,hz+2],[x+w*.68,hz+2],[x+w*.74,Y2]];s+=wash(path,'#F1E6CC',sd+93,.9,0,0)+pencil([path[0],path[1]],sd+94)+pencil([path[2],path[3]],sd+95);
    for(let i=0;i<20;i++){const gx=x+hash(i,seed)*w,g2=hz+24+hash(i+30,seed)*(Y2-hz-30);s+=pencil([[gx-5,g2-11],[gx,g2],[gx+5,g2-12]],sd+100+i,1.5,'#8FAA7C');}
    s+=sketchTree(x+w*.1,hz+10,h*.42,sd+120)+sketchTree(X2-w*.12,hz+20,h*.5,sd+130)+sketchTree(x+w*.5,hz-h*.03,h*.2,sd+140,'#D0DDBC');
    return `<g ${BD_MARK}>${s}</g>`;
  }
  // town (ค่าเริ่ม) และ night = แถวบ้าน
  const walls=night?['#7C86A3','#8790AA','#737D9A']:['#F2E7D3','#ECD9C5','#E2E8DB','#F2DED3'],roof=night?'#5E6784':'#E2AE98';
  s+=farRow(x,X2,hz-h*.12,h*.2,sd+400,night?mixHex('#5E6784',HAZE,.25):mixHex('#C9B9A0',HAZE,.55));
  let hx=x-30;for(let i=0;hx<X2;i++){const hw=170+90*hash(i,seed),hh=h*(.3+.14*hash(i+20,seed));s+=skHouse(hx,hz,hw,hh,walls[i%walls.length],roof,i,sd+200+i*50,night);hx+=hw+28;}
  s+=wash(box4(x-10,hz,w+20,Y2-hz+10),night?'#8A8FA3':'#EEE4D2',sd+300,.75,0,0)+pencil([[x,hz],[X2,hz]],sd+301,2.4);
  for(let r=0;r<3;r++){const yy=hz+(Y2-hz)*(r+1)/4;s+=pencil([[x+20*r,yy],[X2-30*r,yy+3]],sd+310+r,1.5);
    for(let c=0;c<5;c++){const xx=x+((c+(r%2)*.5+hash(c+r*9,seed)*.3)/5)*w;s+=pencil([[xx,yy],[xx-6,yy-(Y2-hz)/4+8]],sd+330+c+r*7,1.3);}}
  if(!night)s+=sketchTree(X2-w*.08,hz+6,h*.5,sd+350);
  return `<g ${BD_MARK}>${s}</g>`;
}

// ---- ตัวละครท่าทั้งตัว (Codex วาดครั้งเดียว cast/poses/<ตัว>/) + ของประกอบสีน้ำ (cast/props/) — 2026-12-06 ----
// แทน man() ที่ต่อชิ้นแขนขาแล้วยืดภาพเอง (ทุกท่าที่ไม่ใช่ยืนตรงบิดเบี้ยว) ท่าทั้งตัวไม่ยืดอะไร แค่สลับท่า เด้ง หายใจ เดิน กระโดด
const ACTOR_H=400,AGE_H={girl:.7,boy:.7,grandma:.93,grandpa:.95},WALK_STEP=.24;
const POSE_LIST=['stand','talk','point','hips','cross','wave','heart','cover','sit','walk','hold','crouch','hug','sad','jump'];
const actorWho=w=>CAST['P_'+w]?w:CAST.P_man?'man':Object.keys(CAST).filter(k=>k.startsWith('P_')).map(k=>k.slice(2))[0];
const keyAt=(t,v)=>{if(!isKeys(v))return [v,-1e9];let cur=v[0];for(const r of v)if(r[0]<=t)cur=r;return [cur[1],cur[0]];};
const numAt=(t,v)=>isKeys(v)?track(t,v):v;
// ท่า+ขนาดของตัวนี้ตอนเวลา t (ใช้ทั้ง actor และ actorPoint ให้ตรงกันเสมอ)
function actorState(o){
  const t=o.t??0,who=actorWho(o.who),lib=CAST['P_'+who];if(!lib)return null;
  let [name,t0]=keyAt(t,o.pose||'stand');if(!lib[name==='walk'?'walk1':name])name='stand';  // ท่าพื้นฐาน + ท่าเพิ่มที่วาดตามบท (poses.json)
  const x=numAt(t,o.x??0),y=numAt(t,o.y??0),s=numAt(t,o.s??1);let img=name,lift=numAt(t,o.lift??0),flip=!!o.flip;
  const vx=isKeys(o.x)?(numAt(t+.05,o.x)-numAt(t-.05,o.x))/.1:0,moving=Math.abs(vx)>ACTOR_H*s*.15;  // px/วินาที
  const own=!POSE_LIST.includes(name)&&!/^walk/.test(name);  // ท่าเพิ่ม (ถือหม้อ ฯลฯ) เดินไปด้วยท่าเดิม แค่ตัวกระเด้งตามก้าว ไม่เปลี่ยนเป็นท่าเดิน (ของในมือจะหาย)
  if(own&&moving){lift+=ACTOR_H*s*.012*Math.abs(Math.sin(Math.PI*Math.abs(x)/(ACTOR_H*s*.13)));if(o.flip===undefined)flip=vx<0;}
  else if(moving&&name!=='jump')name='walk';else if(name==='walk'&&!moving)name='stand';img=name;  // ตัวเลื่อนทั้งที่ยืน = ลาก, ท่าเดินแต่ไม่ขยับ = ย่ำอยู่กับที่
  if(name==='walk'){  // ก้าวตามระยะทางจริง (เท้าไม่ไถลพื้น) สลับ walk1/walk2 ทุกก้าว + ตัวลอยขึ้นกลางก้าว
    const step=ACTOR_H*s*(AGE_H[who]||1)*.13,ph=Math.abs(x)/step,k=Math.floor(ph);
    img=k%2?'walk2':'walk1';lift+=ACTOR_H*s*.012*Math.sin(Math.PI*(ph%1));// ท่ายืนหันหน้าตรง สลับกับท่าเดินด้านข้างแล้วตัวหมุนไปมา จึงใช้แค่ 2 ท่าเดิน
    if(o.flip===undefined&&vx)flip=vx<0;}  // เดินไปทางซ้าย = หันซ้ายเอง
  if(name==='jump')lift+=ACTOR_H*s*.45*Math.sin(Math.PI*clamp((t-t0-.08)/.75));
  const m=lib[img],st=lib.stand,sc=s*ACTOR_H*(AGE_H[who]||1)/(st.h*st.scale)*m.scale;
  return {t,t0,who,name,img,m,x,y,s,sc,lift,flip};
}
// actor({who,pose,x,y,s,t,flip,lift,rot,opacity}) x,y = จุดเท้าบนพื้น · pose หรือ x/y/s เป็นคีย์เฟรม [[เวลา,ค่า],...] ได้
function actor(o={}){
  const a=actorState(o);if(!a)return '';USED.add('P_'+a.who+'/'+a.img);
  const k=a.t-a.t0,pop=a.name==='walk'||a.t0<-1e8||k<0?0:Math.exp(-k*9)*Math.sin(k*26);  // เด้งยืด-หดตอนเปลี่ยนท่า แล้วนิ่ง
  const breath=.012*Math.sin(a.t*2.42+seedOf(o)*6.3),sy=1+breath+.07*pop,sx=1-.045*pop;
  const sh=`<ellipse cx="${n(a.x)}" cy="${n(a.y+3)}" rx="${n(ACTOR_H*a.s*(AGE_H[a.who]||1)*.2*(1-clamp(a.lift/(ACTOR_H*a.s))*.4))}" ry="${n(10*a.s)}" fill="#6d5a6e" fill-opacity=".16"/>`;
  const body=`<use href="#c-P_${a.who}-${a.img}" transform="translate(${n(a.x)} ${n(a.y-a.lift)}) rotate(${n(o.rot||0)}) scale(${n((a.flip?-1:1)*a.sc*sx)} ${n(a.sc*sy)}) translate(${n(-a.m.foot[0])} ${n(-a.m.foot[1])})"/>`;
  const [nx,ny]=actorPoint(o,'neck');const hp=a.m.hand?actorPoint(o,'hand').map(n):['n','n'];let g=`<!--A:${a.name},${n(a.x)},${n(a.y)},${n(a.s)},${n(AGE_H[a.who]||1)},${n(nx)},${n(ny)},${hp[0]},${hp[1]}-->`+sh+body;  // ป้ายให้ finish() รู้ว่าคนนี้อยู่บนจอจริง
  if(o.wear==='cape'){g+=prop('cape',nx,ny,a.s*(AGE_H[a.who]||1),{top:true,free:true});}  // ใส่ผ้าคลุมตัดผม
  return o.opacity!==undefined&&o.opacity<1?(o.opacity<=0?'':`<g opacity="${n(o.opacity)}">${g}</g>`):g;
}
// actorPoint(sameOpts, 'hand'|'head'|'neck'|'top'|'seat') -> [x,y] บนจอ: วางของในมือ ป้าย/ฟองคำพูดเหนือหัว เก้าอี้ใต้ก้น
function actorPoint(o,part='hand'){
  const a=actorState(o);if(!a)return [o.x||0,o.y||0];
  const f=(px,py)=>[a.x+(a.flip?-1:1)*(px-a.m.foot[0])*a.sc,a.y-a.lift+(py-a.m.foot[1])*a.sc];
  if(part==='top')return f(a.m.foot[0],0);
  if(part==='head')return f(a.m.foot[0],a.m.h*.2);
  if(part==='neck')return f(a.m.foot[0],a.m.h*.41);  // ใต้คาง: แขวนผ้าคลุม/ผ้าพันคอ (prop {top:true})
  if(part==='seat')return f(a.m.foot[0],a.m.h*.78);
  return a.m.hand?f(a.m.hand[0],a.m.hand[1]):f(a.m.foot[0],a.m.h*.55);
}
// prop(name,x,y,s=1,{rot,flip,opacity,center,top}) ของสีน้ำจากคลัง ขนาดจริงเทียบคน (s เดียวกับคนในฉาก) x,y = กลางฐานของ (center:true = กลางชิ้น, top:true = กลางขอบบน)
function prop(name,x,y,s=1,o={}){
  const p=CAST.props&&CAST.props[name];if(!p)return '';USED.add('props/'+name);
  const local=Math.abs(x)<60&&Math.abs(y)<60;  // เวทีเริ่มที่ x>=40,y>=150: ใกล้ 0,0 = อยู่ใน G() พิกัดท้องถิ่น
  return propMark(name,x,y,s,{...o,local});  // ทุกชิ้นรอ finish() จัดที่ เทียบกับคนที่อยู่บนจอจริง (ใน G() จะถูกแปลงเป็นพิกัดจอก่อน)
}
function drawProp(name,x,y,s,o){
  const p=CAST.props[name],sc=clamp(s,.2,2.5)*ACTOR_H*p.size/p.h,dy=o.top?0:o.center?-p.h/2:-p.h;  // จำกัดขนาด: ของล้นจอ/หัวใจยักษ์ไม่ได้
  const g=`<use href="#c-props-${name}" transform="translate(${n(x)} ${n(y)}) rotate(${n(o.rot||0)}) scale(${n((o.flip?-1:1)*sc)} ${n(sc)}) translate(${n(-p.w/2)} ${n(dy)})"/>`;
  return o.opacity!==undefined&&o.opacity<1?(o.opacity<=0?'':`<g opacity="${n(o.opacity)}">${g}</g>`):g;
}
// เรียกกับ SVG ทั้งเฟรม (render.cjs ทำให้เอง): วางของตามคนที่อยู่บนจอจริง — AI สร้างทุกฉากล่วงหน้าทุกเฟรม คนในฉากที่ไม่โชว์จึงห้ามนับ
function finish(svg){
  const people=[];svg=String(svg).replace(AM,(m,nm,ax,ay,as,ag,nx,ny,hx,hy)=>{people.push({name:nm,x:+ax,y:+ay,s:+as,age:+ag,nx:+nx,ny:+ny,hx:hx==='n'?null:+hx,hy:hy==='n'?null:+hy});return '';});
  return svg.replace(PM,(m,name,px,py,ps,oj)=>{let x=+px,y=+py,s=+ps,o=JSON.parse(oj);
    if(!CAST.props||!CAST.props[name])return '';
    if(o.local)return drawProp(name,x,y,s,o);  // ไม่ได้อยู่บนเวที (ไม่มี G ห่อ): วาดตามที่สั่ง
    const near=k=>people.filter(a=>Math.abs(a.x-x)<ACTOR_H*a.s*k);
    if(people.length&&!o.free){const ss=people.map(a=>a.s);s=clamp(s,Math.min(...ss)*.8,Math.max(...ss)*1.25);}  // ของใหญ่/เล็กผิดส่วนกับคนในฉาก
    if(FLOOR.has(name)&&GROUND!==null){y=GROUND;o={...o,center:false,top:false,rot:0};  // เฟอร์นิเจอร์ลอยฟ้า/ลอยกลางตัวคน -> ตั้งบนพื้น
      const sit=near(.35).find(a=>a.name==='sit');if(sit&&['stool','chair','sofa'].includes(name))x=sit.x;}
    if(name==='cape'&&!o.free){  // AI ชอบวางผ้าคลุมทับหัว/ถือบังหน้า: คล้องคอคนข้างๆ (คนนั่งก่อน) ถือข้างคนยืน = ห้อยลงจากมือ
      const w=people.filter(a=>Math.abs(a.x-x)<ACTOR_H*a.s*(o.g?.6:a.name==='sit'?.3:.15)&&(o.g||a.name!=='hold'))
        .sort((a,b)=>(b.name==='sit')-(a.name==='sit')||Math.abs(a.x-x)-Math.abs(b.x-x))[0];
      if(w){x=w.nx;y=w.ny;s=w.s*w.age;o={...o,top:true,center:false,rot:0};}else if(near(.6).length)o={...o,top:true,center:false};}
    if(SYMBOL.has(name)&&!o.free){const [w,h]=propSize(name,s),cy=o.top?y+h/2:o.center?y:y-h/2;  // ของสัญลักษณ์ลอยได้ แต่ห้ามแปะทับตัวคน: ดันออกไปข้างตัว
      for(const a of people){const half=ACTOR_H*a.s*.17+w/2,top=a.y-ACTOR_H*a.s*a.age;if(Math.abs(a.x-x)<half&&cy>top&&cy<a.y)x=a.x+(x<a.x?-half:half);}}
    else if(!FLOOR.has(name)&&name!=='cape'&&!o.free&&GROUND!==null){  // ของชิ้นเล็กลอยกลางอากาศ/แปะทับคน: อยู่ในมือ หรือวางบนพื้น
      const [w,h]=propSize(name,s),cy=o.top?y+h/2:o.center?y:y-h/2;
      const hand=people.filter(a=>a.hx!==null).map(a=>[a,Math.hypot(a.hx-x,a.hy-cy)]).filter(([a,d])=>d<ACTOR_H*a.s*.3).sort((p,q)=>p[1]-q[1])[0];
      if(hand){x=hand[0].hx;y=hand[0].hy;o={...o,center:true,top:false};}
      else if(cy+h/2<GROUND-8){y=GROUND;o={...o,center:false,top:false,rot:0};
        for(const a of people){const gap=ACTOR_H*a.s*.16+w/2;if(Math.abs(a.x-x)<gap)x=a.x+(x<a.x?-gap:gap);}}}  // วางพื้นแล้วไม่ทับเท้าคน
    return drawProp(name,x,y,s,o);});
}
const propSize=(name,s=1)=>{const p=CAST.props&&CAST.props[name];if(!p)return [0,0];const sc=clamp(s,.2,2.5)*ACTOR_H*p.size/p.h;return [p.w*sc,p.h*sc];};

const api={INK,PAPER,WHITE,RED,PINK,GLASS,GRAY,YELLOW,BLUE,GREEN,BROWN,SKIN,clamp,n,mix,E,q,pulse,wave,rnd,esc,P,C,R,L,G,FLIP,T,rad,limb,
  MOODS,face,hairOn,man,setCast,castDefs,CAST,PUP,bend,hose,IVORY,rig,handAt,HANDS,track,spring,hop,pop,follow,taper,ik,curvePts,softFace,HAIR,PANTS,FLESH,ARMS,LEGS,pose,STRETCH,armsAt,walk,run,burst,sparkle,eyePair,bigMouth,brain,heart,brokenHeart,mirror,hand,bowl,qmark,
  exclaim,ground,arrow,bubble,sign,house,tree,sun,moon,cloud,phone,clock,coin,box,door,bed,table,chair,car,star,tear,sweat,flower,gift,letter,
  pill,cat,zz,speed,shake,ring,backdrop,actor,actorPoint,actorState,prop,propSize,finish,POSE_LIST,ACTOR_H};
module.exports=api;
