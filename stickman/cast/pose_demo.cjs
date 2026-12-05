// ทดลอง: สลับ "ท่าทั้งตัว" ที่ Codex วาด บนฉากหลังสีน้ำ (หายใจ เด้งตอนเปลี่ยนท่า เดิน กระโดด) ไม่มีการยืดแขนขาเป็นท่อน
// node stickman/cast/pose_demo.cjs father out.mp4
const path = require('path'), fs = require('fs'), {spawn} = require('child_process');
const ROOT = path.resolve(__dirname, '..');
const sharp = require(path.join(ROOT, 'node_modules', 'sharp'));
const kit = require(path.join(ROOT, 'kit.cjs'));
const who = process.argv[2] || 'father', out = process.argv[3] || 'pose-demo.mp4';
const dir = path.join(__dirname, 'poses', who), meta = JSON.parse(fs.readFileSync(path.join(dir, 'poses.json'), 'utf8'));
const defs = Object.entries(meta).map(([k, m]) =>
  `<image id="p-${k}" width="${m.w}" height="${m.h}" href="data:image/png;base64,${fs.readFileSync(path.join(dir, k + '.png')).toString('base64')}"/>`).join('');
const W = 1920, H = 1080, FPS = 30, GY = 960, S = 600 / (meta.stand.h * meta.stand.scale);  // ตัวสูง ~600 px
// [เวลาเริ่ม, ท่า, x เริ่ม, x จบ]
const PLAN = [[0, 'stand', 760], [1.6, 'talk', 760], [3.2, 'point', 760], [4.6, 'walk', 760, 1260], [7, 'wave', 1260], [8.4, 'heart', 1260],
  [9.8, 'cover', 1260], [11.4, 'sad', 1260], [12.8, 'sit', 1260], [14.2, 'hug', 1260], [15.6, 'jump', 1260], [17.2, 'stand', 1260]];
const END = 18.5;
function frame(t) {
  let i = PLAN.length - 1;
  while (PLAN[i][0] > t) i--;
  const [t0, name, x0, x1 = x0] = PLAN[i], t1 = (PLAN[i + 1] || [END])[0], u = kit.clamp((t - t0) / (t1 - t0));
  let pose = name, x = kit.mix(x0, x1, u), lift = 0;
  if (name === 'walk') { pose = Math.floor((t - t0) / .24) % 2 ? 'walk2' : 'walk1'; lift = 10 * Math.abs(Math.sin((t - t0) / .24 * Math.PI)); }
  if (name === 'jump') lift = 260 * Math.sin(Math.PI * kit.clamp((t - t0 - .15) / .8));
  const k = t - t0, pop = name === 'walk' ? 0 : Math.exp(-k * 9) * Math.sin(k * 26);  // เด้งยืด-หดตอนเปลี่ยนท่า แล้วนิ่ง
  const breath = .012 * Math.sin(t * Math.PI * 2 / 2.6);
  const m = meta[pose], s = S * m.scale, sy = 1 + breath + .08 * pop, sx = 1 - .05 * pop;
  const shadow = `<ellipse cx="${x}" cy="${GY + 4}" rx="${110 - lift * .15}" ry="16" fill="#6d5a6e" fill-opacity=".18"/>`;
  const body = `<use href="#p-${pose}" transform="translate(${x} ${GY - lift}) scale(${s * sx} ${s * sy}) translate(${-m.foot[0]} ${-m.foot[1]})"/>`;
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}"><defs>${defs}</defs>` +
    `<rect width="${W}" height="${H}" fill="${kit.PAPER}"/>${kit.backdrop('room', 0, 0, W, H, GY, t)}${shadow}${body}</svg>`;
}
(async () => {
  const ff = spawn('ffmpeg', ['-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgba', '-s', `${W}x${H}`, '-r', String(FPS), '-i', '-',
    '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '20', out], {stdio: ['pipe', 'inherit', 'inherit']});
  for (let f = 0; f < END * FPS; f++) {
    const buf = await sharp(Buffer.from(frame(f / FPS))).ensureAlpha().raw().toBuffer();
    if (!ff.stdin.write(buf)) await new Promise(r => ff.stdin.once('drain', r));
  }
  ff.stdin.end();
  ff.on('close', c => console.log(c ? 'ffmpeg พัง ' + c : 'ok ' + out));
})();
