// node castsheet.cjs <stickman dir> out.png : ทุกตัวในคลัง แถวบนท่ายืน แถวล่างท่าแสดงอารมณ์
const path=require('path'),fs=require('fs');const dir=path.resolve(process.argv[2]),out=process.argv[3];
const sharp=require(path.join(dir,'node_modules','sharp'));const kit=require(path.join(dir,'kit.cjs'));
const cd=path.join(dir,'cast'),all=JSON.parse(fs.readFileSync(path.join(cd,'parts.json'),'utf8')),c={};
for(const [w,ps] of Object.entries(all)){c[w]={};for(const [n,p] of Object.entries(ps))c[w][n]={...p,href:'data:image/png;base64,'+fs.readFileSync(path.join(cd,w,n+'.png')).toString('base64')};}
kit.setCast(c);const {ARMS,HANDS,LEGS}=kit;
const ZS=+(process.argv[4]||1),ONLY=process.argv[5];const who=Object.keys(all).filter(w=>!ONLY||ONLY.split(",").includes(w)),age={grandma:'old',grandpa:'old',girl:'kid',boy:'kid'};
const acts=[{arms:ARMS.wave,talk:1},{...HANDS.heart,mood:'sad'},{arms:ARMS.cheer,mood:'laugh'},{...HANDS.cover,mood:'cry'},{arms:ARMS.hips,mood:'angry'},{arms:ARMS.shrug,mood:'shock'},{arms:ARMS.think,look:1},{legs:LEGS.kneel,arms:ARMS.pray}];
let g='';const W=Math.round(2400*(ONLY?ONLY.split(",").length/8:1)*ZS+200),H=Math.round(1200*ZS);
who.forEach((w,i)=>{g+=kit.man({who:w,age:age[w],x:200+i*300*ZS,y:330*ZS,s:ZS});g+=kit.man({...acts[i%acts.length],who:w,age:age[w],x:200+i*300*ZS,y:850*ZS,s:ZS});});
const svg=`<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}">${kit.castDefs()}<rect width="${W}" height="${H}" fill="#EBE7E1"/>${g}</svg>`;
sharp(Buffer.from(svg)).png().toFile(out).then(()=>console.log('ok'));
