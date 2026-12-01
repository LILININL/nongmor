// โมจิ (Mochi): แมวก้อนนุ่มสีเทาลาเวนเดอร์ ตาง่วง ผ้าพันคอมิ้นต์ จุดขาวรูปเมฆที่พุง ปลายหางขาว
// ตัวละครของช่องเอง (ผู้ใช้เลือก 2026-12-01 จาก previews/cute-anime-chars-20261201/mochi-v2.png)
// ผู้ใช้ว่าแบบวาดด้วยโค้ด "ไม่เหมือนเรฟเลย" -> ใช้ภาพที่ Codex วาดตามแบบ (sprites/ ตัดพื้นด้วย make_sprites.py) แล้วให้โค้ดขยับ
// ใช้: await Ch.mochi.load() ใน init แล้ว Ch.mochi(ctx, { x, y, s, sx, sy, rot, eyes, mouth, tears, scarf, facing })
//   eyes: sleepy | open | wide | happy | closed | sad   (mouth 'o' ตอนตาง่วง = ร้องเหมียว ใช้หน้าตาเปิด)
(function () {
  const Ch = globalThis.Ch, Studio = globalThis.Studio;
  const INK = '#6B4636';
  const TARGET = 300; // ความสูงตัวละครในหน่วยท้องถิ่น (คูณ s)
  let META = null;
  const IMG = {};

  Ch.mochi = (ctx, o) => {
    const { x, y, s = 1, sx = 1, sy = 1, rot = 0, eyes = 'sleepy', mouth = 'w', tears = 0, scarf = true, facing = 1, shadow = true, pose = null, alpha = 1 } = o;
    let name = { sleepy: 'sleepy', open: 'open', wide: 'surprised', happy: 'happy', closed: 'asleep', sad: 'cry' }[eyes] || 'sleepy';
    if (tears > 0) name = 'cry';
    if (eyes === 'sleepy' && mouth === 'o') name = 'open';
    if (!scarf && (name === 'asleep' || name === 'happy')) name = 'asleep-noscarf';
    if (pose && IMG[pose]) name = pose; // ท่าเฉพาะ: side | side-walk | back | yawn | delight | pout ...
    const im = IMG[name] || IMG.sleepy, m = META && (META[name] || META.sleepy);
    if (!im || !m) return;
    const k = TARGET / m.h;
    ctx.save();
    ctx.translate(x, y);
    if (alpha !== 1) ctx.globalAlpha *= alpha;
    if (shadow) { ctx.fillStyle = 'rgba(60,40,80,0.16)'; ctx.beginPath(); ctx.ellipse(0, 4, m.bw * k * 0.55 * s * sx, 16 * s, 0, 0, Math.PI * 2); ctx.fill(); }
    ctx.scale(s * sx * facing, s * sy);
    ctx.rotate(rot * facing);
    ctx.drawImage(im, -m.ax * k, -m.ay * k, m.w * k, m.h * k);
    ctx.restore();
  };
  // ความกว้างลำตัว (ไม่รวมหาง) ในหน่วยท้องถิ่น ไว้วางผ้าห่ม
  Ch.mochi.bodyW = () => (META ? (META.sleepy.bw * TARGET) / META.sleepy.h : 300);
  Ch.mochi.height = TARGET;
  Ch.mochi.load = async () => {
    META = await Studio.loadJSON('sprites/sprites.json');
    if (!META) throw new Error('ไม่มี sprites/sprites.json (รัน make_sprites.py ก่อน)');
    await Promise.all(Object.keys(META).map(async (n) => { IMG[n] = await Studio.loadImage(`sprites/${n}.png`); }));
  };
  Ch.mochi.colors = { INK, FUR: '#AFAAD9', MINT: '#A9D6A5' };
})();
