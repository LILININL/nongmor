// โมจิ ตอน "แดดอุ่นๆ" — วาดเฟรม t (ฟังก์ชันของ t ล้วน ไม่มีสถานะ ทุก worker วาดเฟรมเดียวกันได้ตรงกัน)
(function () {
  const U = globalThis.U, G = globalThis.G, Ch = globalThis.Ch, S = globalThis.SCORE, Studio = globalThis.Studio;
  const { ev, clock, BEAT, SPOT } = S;
  const { clamp, lerp, ease } = U;
  const W = G.W, H = G.H;
  const X = (x) => (x * W) / 1920, Y = (y) => (y * H) / 1080, K = Math.min(W, H) / 1080;
  const FLOOR = Y(720), GROUND = Y(905), LEDGE = Y(380), WIN = { x: X(1120), y: Y(70), w: X(400), h: Y(300) };
  const MS = 1.55 * K; // ขนาดโมจิ
  const INK = Ch.mochi.colors.INK;
  // ลายเส้นสะอาดกว่ากระดาษปกติ (แนวการ์ตูนเด็ก): สั่นน้อย ไม่แรเงาเส้น
  G.setStyle('paper', { amp: 0.35, hatch: false, second: false, post: { paper: 0.25, grain: 0.02, vignette: 0.18 } });

  const seg = (t, [a, b]) => clamp((t - a) / (b - a));

  // ---------- แดด: อยู่ที่ไหน ณ เวลา t ----------
  function sun(t) {
    if (t < ev.slide1[0]) return { x: SPOT.a, wall: 0 };
    if (t < ev.slide2[0]) return { x: lerp(SPOT.a, SPOT.b, ease.inOutQuad(seg(t, ev.slide1))), wall: 0 };
    if (t < ev.slide3[0]) return { x: lerp(SPOT.b, SPOT.c, ease.inOutQuad(seg(t, ev.slide2))), wall: 0 };
    if (t < ev.slide4[0]) return { x: SPOT.c, wall: ease.inOutQuad(seg(t, ev.slide3)) }; // ไต่ขึ้นผนัง
    return { x: SPOT.c, wall: 1 - ease.inOutQuad(seg(t, ev.slide4)) }; // กลับลงมาหาโมจิ
  }

  // ---------- โมจิ: ตำแหน่ง/ท่าทาง ณ เวลา t ----------
  function hopX(t, hops, x0, x1) {
    const n = hops.length;
    for (let i = 0; i < n; i++) {
      const a = hops[i], b = a + BEAT * 0.8;
      if (t < a) return { x: lerp(x0, x1, i / n), y: 0, land: i ? Math.exp(-(t - (hops[i - 1] + BEAT * 0.8)) * 9) : 0 };
      if (t < b) { const u = (t - a) / (b - a); return { x: lerp(x0, x1, (i + ease.inOutQuad(u)) / n), y: Math.sin(Math.PI * u) * 70, air: 1 }; }
    }
    return { x: x1, y: 0, land: Math.exp(-(t - (hops[n - 1] + BEAT * 0.8)) * 9) };
  }
  function mochi(t) {
    const o = { x: X(SPOT.a), y: GROUND, s: MS, eyes: 'closed', mouth: 'w', blush: 0.7, tail: Math.sin(t * 1.6) * 0.6, sx: 1, sy: 1 };
    const breathe = Math.sin(t * 2.2) * 0.015;
    let hop = null;
    if (t < ev.hops1[0]) {
      o.sy = 1 + breathe;
      if (t >= ev.wake1) { o.eyes = 'sleepy'; o.mouth = t >= ev.mew1 && t < ev.mew1 + 0.5 ? 'o' : 'flat'; o.x += Math.sin(t * 60) * 2 * K; } // หนาว สั่น
    } else if (t < ev.hops2[0]) {
      hop = hopX(t, ev.hops1, SPOT.a, SPOT.b);
      o.eyes = t > ev.hops1[2] + BEAT * 1.4 ? 'closed' : 'sleepy';
      if (t >= ev.wake2) { o.eyes = 'sleepy'; o.mouth = t >= ev.mew2 && t < ev.mew2 + 0.5 ? 'o' : 'flat'; o.x += Math.sin(t * 60) * 2 * K; }
    } else if (t < ev.gasp) {
      hop = hopX(t, ev.hops2, SPOT.b, SPOT.c);
      o.eyes = t > ev.hops2[3] + BEAT * 1.2 ? 'closed' : 'open';
      if (t >= ev.slide3[0] + BEAT) { o.eyes = 'open'; o.look = 0.5; }
    } else if (t < ev.jump[0]) { // เห็นแดดหนีขึ้นหน้าต่าง
      o.x = X(SPOT.c); o.eyes = 'wide'; o.mouth = 'o';
      const u = seg(t, [ev.gasp, ev.gasp + 0.25]); o.sy = 1 + 0.12 * Math.sin(Math.PI * u); o.sx = 1 - 0.06 * Math.sin(Math.PI * u);
    } else if (t < ev.jump[1]) { // กระโดด... ไม่ถึง
      const u = seg(t, ev.jump);
      o.x = X(SPOT.c); o.y = GROUND - 4 * Y(210) * u * (1 - u); o.eyes = 'wide'; o.mouth = 'open';
      o.sy = u < 0.15 ? 0.8 : 1.12; o.sx = u < 0.15 ? 1.15 : 0.92; // ย่อตัวแล้วยืด
    } else if (t < ev.idea) { // ตกลงมาบุ๋ง แล้วร้องไห้
      const a = t - ev.jump[1];
      const sq = Math.exp(-a * 7) * Math.cos(a * 22);
      o.x = X(SPOT.c); o.sy = 1 - 0.3 * sq; o.sx = 1 + 0.25 * sq;
      o.eyes = t < ev.cry[0] ? 'wide' : 'sad'; o.mouth = t < ev.cry[0] ? 'o' : 'open';
      o.tears = t >= ev.cry[0] ? (t - ev.cry[0]) : 0; o.blush = 1;
    } else { // คิดได้ เอาผ้าพันคอมาห่ม
      o.x = X(SPOT.c);
      o.eyes = t < ev.wrap[0] ? 'wide' : t < ev.cozy ? 'happy' : 'closed';
      o.mouth = t < ev.wrap[0] ? 'o' : 'w';
      o.scarf = t < ev.wrap[0];
      o.blush = 1;
      o.sy = 1 + breathe;
    }
    if (hop) { o.x = X(hop.x); o.y = GROUND - Y(hop.y) * 1.3; const l = hop.land || 0; o.sy = hop.air ? 1.08 : 1 - 0.18 * l; o.sx = hop.air ? 0.94 : 1 + 0.14 * l; }
    return o;
  }

  // ---------- ห้อง ----------
  function room(ctx, t) {
    ctx.fillStyle = '#FCE6D8'; ctx.fillRect(0, 0, W, FLOOR); // ผนังพีช
    for (let x = X(80); x < W; x += X(160)) { ctx.fillStyle = 'rgba(255,255,255,0.35)'; ctx.fillRect(x, 0, X(60), FLOOR); } // ลายผนัง
    G.poly(ctx, [[0, FLOOR], [W, FLOOR], [W, H], [0, H]], { fill: '#E9C9A3', lw: 0, seed: 2, second: false }); // พื้นไม้
    for (let k = 1; k < 6; k++) G.line(ctx, [[0, FLOOR + k * Y(66)], [W, FLOOR + k * Y(66)]], { color: 'rgba(150,100,60,0.25)', lw: 3, seed: 3 + k });
    G.rrect(ctx, 0, FLOOR - Y(26), W, Y(26), 4, { fill: '#F7F1EA', lw: 3, stroke: INK, seed: 5 }); // บัวพื้น
    // หน้าต่าง + ขอบ
    G.rrect(ctx, WIN.x, WIN.y, WIN.w, WIN.h, 10, { fill: '#BFE3F5', lw: 5, stroke: INK, seed: 6 });
    G.ellipse(ctx, WIN.x + WIN.w * 0.72, WIN.y + WIN.h * 0.3, X(46), X(46), { fill: '#FFE08A', lw: 3, stroke: INK, seed: 7 }); // ดวงอาทิตย์
    G.ellipse(ctx, WIN.x + WIN.w * 0.3, WIN.y + WIN.h * 0.62, X(70), Y(28), { fill: '#FFFFFF', lw: 0, seed: 8, second: false }); // เมฆ
    G.line(ctx, [[WIN.x + WIN.w / 2, WIN.y], [WIN.x + WIN.w / 2, WIN.y + WIN.h]], { color: INK, lw: 5, seed: 9 });
    G.line(ctx, [[WIN.x, WIN.y + WIN.h / 2], [WIN.x + WIN.w, WIN.y + WIN.h / 2]], { color: INK, lw: 5, seed: 10 });
    G.rrect(ctx, WIN.x - X(40), LEDGE - Y(10), WIN.w + X(80), Y(26), 6, { fill: '#F7F1EA', lw: 4, stroke: INK, seed: 11 }); // ขอบหน้าต่าง
    // กระถางต้นไม้ซ้าย
    G.rrect(ctx, X(150), FLOOR - Y(130), X(110), Y(130), 12, { fill: '#E58F6B', lw: 4, stroke: INK, seed: 12 });
    for (const [dx, h, sd] of [[-30, 150, 13], [0, 200, 14], [30, 140, 15]]) G.ellipse(ctx, X(205 + dx), FLOOR - Y(130 + h / 2), X(30), Y(h / 2), { fill: '#8CCB88', lw: 4, stroke: INK, seed: sd });
  }

  // แสงแดดลอดหน้าต่าง: รูปบานหน้าต่าง 4 ช่อง ขอบนุ่ม + ลำแสงจางๆ จากหน้าต่างลงมา (ผู้ใช้ว่าแผ่นเหลืองสี่เหลี่ยมเดิม "แปลกๆ")
  function panes(ctx, cx, cy, w, h, skew, alpha) {
    ctx.save();
    ctx.translate(cx, cy); ctx.transform(1, 0, skew, 1, 0, 0);
    ctx.filter = `blur(${Math.round(7 * K)}px)`;
    ctx.globalAlpha = alpha; ctx.fillStyle = '#FFE7A0';
    const g = w * 0.05;
    for (const [i, j] of [[0, 0], [1, 0], [0, 1], [1, 1]]) ctx.fillRect(i * (w / 2) + g / 2, j * (h / 2) + g / 2, w / 2 - g, h / 2 - g); // มุมซ้ายบนอยู่ที่ (cx, cy)
    ctx.restore();
  }
  function shaft(ctx, x0, x1, y1, w1, alpha) { // ลำแสงจากหน้าต่าง (x0) ลงไปที่จุดแดด (x1, y1)
    ctx.save();
    const gr = ctx.createLinearGradient(0, WIN.y, 0, y1);
    gr.addColorStop(0, `rgba(255,236,170,${alpha})`); gr.addColorStop(1, `rgba(255,236,170,${alpha * 0.25})`);
    ctx.fillStyle = gr; ctx.filter = `blur(${Math.round(10 * K)}px)`;
    ctx.beginPath(); ctx.moveTo(x0 - WIN.w * 0.45, WIN.y + WIN.h * 0.2); ctx.lineTo(x0 + WIN.w * 0.45, WIN.y + WIN.h * 0.2);
    ctx.lineTo(x1 + w1 / 2, y1); ctx.lineTo(x1 - w1 / 2, y1); ctx.fill();
    ctx.restore();
  }
  function glow(ctx, x, y, a) { // ไออุ่นสีส้มนวลรอบจุดที่แดดตก
    const r = X(380), g = ctx.createRadialGradient(x, y, 0, x, y, r);
    g.addColorStop(0, `rgba(255,214,140,${0.32 * a})`); g.addColorStop(1, 'rgba(255,214,140,0)');
    ctx.fillStyle = g; ctx.fillRect(x - r, y - r, r * 2, r * 2);
  }
  function sunbeam(ctx, t) {
    const s = sun(t), cx = X(s.x), w = X(420);
    const winX = WIN.x + WIN.w / 2;
    if (s.wall <= 0.001) {
      glow(ctx, cx, GROUND - Y(150), 1);
      shaft(ctx, winX, cx, GROUND, w * 1.4, 0.22);
      panes(ctx, cx - w * 0.75, GROUND - Y(80), w * 1.5, Y(170), -0.45, 0.7);
    } else {
      const top = lerp(FLOOR - Y(40), LEDGE - Y(70), s.wall);
      if (s.wall < 0.6) { const a = 1 - s.wall / 0.6; glow(ctx, cx, GROUND - Y(150), a); shaft(ctx, winX, cx, GROUND, w * 1.4, 0.22 * a); panes(ctx, cx - w * 0.75, GROUND - Y(80), w * 1.5, Y(170), -0.45, 0.7 * a); }
      glow(ctx, cx, top + Y(55), 0.7);
      panes(ctx, cx - w * 0.35, top, w * 0.7, Y(110), 0, 0.6);
    }
    // ประกายฝุ่นในแดด
    const base = s.wall > 0.001 ? lerp(FLOOR - Y(40), LEDGE - Y(70), s.wall) + Y(50) : GROUND - Y(120);
    for (let i = 0; i < 7; i++) {
      const a = t * 0.6 + i * 1.7, px = cx + Math.sin(a) * w * 0.35, py = base + Math.cos(a * 1.3) * Y(60) - Y(20);
      ctx.fillStyle = `rgba(255,250,220,${0.5 + 0.4 * Math.sin(t * 3 + i)})`; ctx.beginPath(); ctx.arc(px, py, 3 * K, 0, Math.PI * 2); ctx.fill();
    }
  }

  // ผ้าห่ม (ผ้าพันคอที่คลายออกมาห่ม) คลี่จากซ้ายไปขวา
  function blanket(ctx, t, o) {
    const u = ease.outBack(seg(t, ev.wrap), 1.6);
    if (u <= 0) return;
    const bw = Ch.mochi.bodyW() / 350; // ผ้าห่มออกแบบไว้กว้าง 350 หน่วย ปรับตามความกว้างตัวโมจิจริงในภาพ
    ctx.save(); ctx.translate(o.x, o.y); ctx.scale(o.s * bw * 1.08, o.s * bw);
    ctx.beginPath(); ctx.rect(-200, -200, 400 * Math.min(1, u), 220); ctx.clip();
    // ผ้าห่มถักสีมิ้นต์คลุมตัว ชายผ้าย้วยกองบนพื้น (เดิมมีพู่ชายผ้าที่ดูเหมือนขาเล็กๆ ผู้ใช้ว่าแปลก)
    const drape = [[-190, 6], [-182, -60], [-150, -118], [-80, -140], [0, -146], [80, -140], [150, -118], [182, -60], [190, 6], [120, 12], [60, 4], [0, 12], [-60, 4], [-120, 12]];
    G.shape(ctx, drape, { fill: '#A9D6A5', lw: 4.5, stroke: INK, seed: 40, amp: 0.3 });
    ctx.save(); ctx.beginPath(); G.path(ctx, drape, true); ctx.clip();
    for (let k = 0; k < 4; k++) G.line(ctx, [[-200, -112 + k * 32], [-100, -122 + k * 32], [0, -126 + k * 32], [100, -122 + k * 32], [200, -112 + k * 32]], { color: 'rgba(255,255,255,0.45)', lw: 7, seed: 41 + k, step: 30 });
    ctx.restore();
    ctx.restore();
  }

  // Zzz ลอยตอนหลับ
  function zzz(ctx, t, o, on) {
    if (!on) return;
    for (let i = 0; i < 3; i++) {
      const p = ((t * 0.5 + i / 3) % 1);
      G.text(ctx, 'z', o.x + X(170) + p * X(80), o.y - Ch.mochi.height * o.s - p * Y(130), { size: (36 + i * 10) * K, color: '#8C88B8', alpha: Math.sin(Math.PI * p), fam: 'Patrick Hand' });
    }
  }
  // เครื่องหมายเหนือหัว: ? ตอนหนาว, ! ตอนตกใจ, หลอดไฟตอนคิดออก
  function mark(ctx, t, o) {
    const top = o.y - (Ch.mochi.height * o.s + Y(70)) * (o.sy || 1);
    const pop = (t0, d = 1) => (t >= t0 && t < t0 + d ? ease.outBack(clamp((t - t0) / 0.2), 2) : 0);
    const q = Math.max(pop(ev.mew1, 1.1), pop(ev.mew2, 1.1));
    if (q) G.text(ctx, '?', o.x, top, { size: 90 * K * q, color: INK, align: 'center', fam: 'Patrick Hand' });
    const g = pop(ev.gasp, BEAT * 2);
    if (g) G.text(ctx, '!', o.x, top, { size: 110 * K * g, color: '#E0703E', align: 'center', fam: 'Patrick Hand' });
    const id = pop(ev.idea, BEAT * 1.5);
    if (id) {
      ctx.save(); ctx.translate(o.x, top - Y(30)); ctx.scale(id, id);
      G.ellipse(ctx, 0, 0, X(34), X(38), { fill: '#FFE08A', lw: 4, stroke: INK, seed: 50 });
      G.rrect(ctx, -X(14), X(32), X(28), X(18), 4, { fill: '#D9D3C7', lw: 3, stroke: INK, seed: 51 });
      for (let i = 0; i < 6; i++) { const a = i / 6 * Math.PI * 2 - Math.PI / 2; G.line(ctx, [[Math.cos(a) * X(50), Math.sin(a) * X(50)], [Math.cos(a) * X(66), Math.sin(a) * X(66)]], { color: '#E0A43E', lw: 4, seed: 52 + i }); }
      ctx.restore();
    }
  }

  function titleCard(ctx, t, show, big) {
    if (show <= 0) return;
    ctx.save(); ctx.globalAlpha *= show;
    const y = big ? Y(250) : Y(150);
    const tx = big ? X(560) : W / 2;
    G.text(ctx, 'Mochi', tx, y, { size: (big ? 150 : 110) * K, color: '#7D79B5', align: 'center', stroke: '#FFFFFF', strokeW: 14 });
    G.text(ctx, 'The Warm Sunbeam', tx, y + Y(big ? 110 : 80), { size: (big ? 70 : 54) * K, color: INK, align: 'center', stroke: '#FFFFFF', strokeW: 10 });
    ctx.restore();
  }

  Studio.film({
    init: () => Ch.mochi.load(),
    draw(ctx, t) {
      room(ctx, t);
      sunbeam(ctx, t);
      const o = mochi(t);
      Ch.mochi(ctx, o);
      if (t >= ev.wrap[0]) blanket(ctx, t, o);
      zzz(ctx, t, o, o.eyes === 'closed');
      mark(ctx, t, o);
      const [ta, tb] = ev.title;
      titleCard(ctx, t, clamp((t - ta) / 0.4) * (1 - clamp((t - tb) / 0.5)), false);
      titleCard(ctx, t, clamp((t - ev.end - BEAT) / 0.6), true);
      if (t < 0.4) { ctx.fillStyle = `rgba(252,230,216,${1 - t / 0.4})`; ctx.fillRect(0, 0, W, H); }
    },
  });
})();
