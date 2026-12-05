// node stickman/cast/posesheet.cjs out.png [ตัว,ตัว] : แถวละตัว ทุกท่าผ่าน kit.actor() (โค้ดเดียวกับคลิปจริง) + แถวล่างสุด = ของประกอบทุกชิ้นข้างคนขนาดจริง
const path = require('path'), fs = require('fs');
const ROOT = path.resolve(__dirname, '..');
const sharp = require(path.join(ROOT, 'node_modules', 'sharp')), kit = require(path.join(ROOT, 'kit.cjs'));
const b64 = f => 'data:image/png;base64,' + fs.readFileSync(f).toString('base64'), out = {};
const lib = (folder, key, json) => { const f = path.join(folder, json); if (!fs.existsSync(f)) return;
  out[key] = {}; for (const [k, m] of Object.entries(JSON.parse(fs.readFileSync(f, 'utf8')))) out[key][k] = {...m, href: b64(path.join(folder, k + '.png'))}; };
const pd = path.join(__dirname, 'poses');
for (const w of fs.readdirSync(pd)) lib(path.join(pd, w), 'P_' + w, 'poses.json');
lib(path.join(__dirname, 'props'), 'props', 'props.json');
kit.setCast(out);
const who = (process.argv[3] || Object.keys(out).filter(k => k.startsWith('P_')).map(k => k.slice(2)).join(',')).split(',');
const S = .55, CW = 250 * S * 1.9, RH = 470 * S, W = Math.round(kit.POSE_LIST.length * CW + 100), H = Math.round((who.length + 1) * RH + 80);
let g = '';
who.forEach((w, r) => kit.POSE_LIST.forEach((p, c) => {
  const o = {who: w, pose: p, x: 80 + c * CW + CW / 2, y: 40 + (r + 1) * RH, s: S, t: p === 'jump' ? .45 : 0};
  g += `<line x1="${o.x - CW / 2 + 8}" y1="${o.y}" x2="${o.x + CW / 2 - 8}" y2="${o.y}" stroke="#c9bfb3" stroke-width="2"/>` + kit.actor(o);
  if (['hold', 'point', 'talk', 'hug', 'crouch', 'heart'].includes(p)) { const [hx, hy] = kit.actorPoint(o, 'hand'); g += `<circle cx="${hx}" cy="${hy}" r="5" fill="red"/>`; }
}));
const y = 40 + (who.length + 1) * RH; let x = 80;
g += kit.actor({who: who[0], pose: 'stand', x: x + 40, y, s: S}); x += 130;
for (const k of Object.keys(out.props || {})) { const [pw] = kit.propSize(k, S); g += kit.prop(k, x + pw / 2, y, S); x += pw + 24; }
const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${Math.max(W, x + 40)}" height="${H}">${kit.castDefs()}<rect width="100%" height="100%" fill="#EBE7E1"/>${kit.finish(g)}</svg>`;
sharp(Buffer.from(svg)).png().toFile(process.argv[2] || 'posesheet.png').then(() => console.log('ok'));
