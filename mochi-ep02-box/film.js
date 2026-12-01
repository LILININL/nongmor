// Mochi ตอน 2 "Mochi and the Box" — วาดเฟรม t (ฟังก์ชันของ t ล้วน)
(function () {
  const U = globalThis.U, G = globalThis.G, Ch = globalThis.Ch, S = globalThis.SCORE, Studio = globalThis.Studio;
  const { ev, BEAT } = S;
  const { clamp, lerp, ease } = U;
  const W = G.W, H = G.H;
  const X = (x) => (x * W) / 1920, Y = (y) => (y * H) / 1080, K = Math.min(W, H) / 1080;
  const FLOOR = Y(720), GROUND = Y(905), LEDGE = Y(380), WIN = { x: X(1120), y: Y(70), w: X(400), h: Y(300) };
  const MS = 1.55 * K, INK = Ch.mochi.colors.INK;
  const BX = X(S.X.box), SUNX = X(S.X.sun), M0 = X(S.X.mochi0);
  const BOX = { w: 340 * 1.8 * K, h: 210 * 1.8 * K, d: 60 * 1.8 * K }; // ใหญ่พอให้ 'ติดครึ่งตัว' ดูออก // กล่อง: กว้าง สูง ความลึกด้านข้าง
  const CB = '#D9A86C', CB_D = '#B98A50', CB_IN = '#8E6A3E', TAPE = '#EAD7A6';
  G.setStyle('paper', { amp: 0.35, hatch: false, second: false, post: { paper: 0.25, grain: 0.02, vignette: 0.18 } });

  const seg = (t, [a, b]) => clamp((t - a) / (b - a));
  const after = (t, a) => t >= a;
  const pop = (t, t0, d) => (t >= t0 && t < t0 + d ? ease.outBack(clamp((t - t0) / 0.2), 2) : 0);

  // ---------- ห้อง + แสงแดด (เหมือนตอนแรก แดดอยู่ที่เดิมทั้งตอน) ----------
  function room(ctx) {
    ctx.fillStyle = '#FCE6D8'; ctx.fillRect(0, 0, W, FLOOR);
    for (let x = X(80); x < W; x += X(160)) { ctx.fillStyle = 'rgba(255,255,255,0.35)'; ctx.fillRect(x, 0, X(60), FLOOR); }
    G.poly(ctx, [[0, FLOOR], [W, FLOOR], [W, H], [0, H]], { fill: '#E9C9A3', lw: 0, seed: 2, second: false });
    for (let k = 1; k < 6; k++) G.line(ctx, [[0, FLOOR + k * Y(66)], [W, FLOOR + k * Y(66)]], { color: 'rgba(150,100,60,0.25)', lw: 3, seed: 3 + k });
    G.rrect(ctx, 0, FLOOR - Y(26), W, Y(26), 4, { fill: '#F7F1EA', lw: 3, stroke: INK, seed: 5 });
    G.rrect(ctx, WIN.x, WIN.y, WIN.w, WIN.h, 10, { fill: '#BFE3F5', lw: 5, stroke: INK, seed: 6 });
    G.ellipse(ctx, WIN.x + WIN.w * 0.72, WIN.y + WIN.h * 0.3, X(46), X(46), { fill: '#FFE08A', lw: 3, stroke: INK, seed: 7 });
    G.ellipse(ctx, WIN.x + WIN.w * 0.3, WIN.y + WIN.h * 0.62, X(70), Y(28), { fill: '#FFFFFF', lw: 0, seed: 8, second: false });
    G.line(ctx, [[WIN.x + WIN.w / 2, WIN.y], [WIN.x + WIN.w / 2, WIN.y + WIN.h]], { color: INK, lw: 5, seed: 9 });
    G.line(ctx, [[WIN.x, WIN.y + WIN.h / 2], [WIN.x + WIN.w, WIN.y + WIN.h / 2]], { color: INK, lw: 5, seed: 10 });
    G.rrect(ctx, WIN.x - X(40), LEDGE - Y(10), WIN.w + X(80), Y(26), 6, { fill: '#F7F1EA', lw: 4, stroke: INK, seed: 11 });
    G.rrect(ctx, X(150), FLOOR - Y(130), X(110), Y(130), 12, { fill: '#E58F6B', lw: 4, stroke: INK, seed: 12 });
    for (const [dx, h, sd] of [[-30, 150, 13], [0, 200, 14], [30, 140, 15]]) G.ellipse(ctx, X(205 + dx), FLOOR - Y(130 + h / 2), X(30), Y(h / 2), { fill: '#8CCB88', lw: 4, stroke: INK, seed: sd });
  }
  function sunlight(ctx, t) {
    const cx = SUNX, w = X(420), winX = WIN.x + WIN.w / 2;
    const g = ctx.createRadialGradient(cx, GROUND - Y(150), 0, cx, GROUND - Y(150), X(380));
    g.addColorStop(0, 'rgba(255,214,140,0.32)'); g.addColorStop(1, 'rgba(255,214,140,0)');
    ctx.fillStyle = g; ctx.fillRect(cx - X(380), GROUND - Y(530), X(760), Y(760));
    ctx.save();
    const gr = ctx.createLinearGradient(0, WIN.y, 0, GROUND);
    gr.addColorStop(0, 'rgba(255,236,170,0.22)'); gr.addColorStop(1, 'rgba(255,236,170,0.05)');
    ctx.fillStyle = gr; ctx.filter = `blur(${Math.round(10 * K)}px)`;
    ctx.beginPath(); ctx.moveTo(winX - WIN.w * 0.45, WIN.y + WIN.h * 0.2); ctx.lineTo(winX + WIN.w * 0.45, WIN.y + WIN.h * 0.2);
    ctx.lineTo(cx + w * 0.7, GROUND); ctx.lineTo(cx - w * 0.7, GROUND); ctx.fill();
    ctx.restore();
    ctx.save();
    ctx.translate(cx - w * 0.75, GROUND - Y(80)); ctx.transform(1, 0, -0.45, 1, 0, 0);
    ctx.filter = `blur(${Math.round(7 * K)}px)`; ctx.globalAlpha = 0.7; ctx.fillStyle = '#FFE7A0';
    const ww = w * 1.5, hh = Y(170), gp = ww * 0.05;
    for (const [i, j] of [[0, 0], [1, 0], [0, 1], [1, 1]]) ctx.fillRect(i * (ww / 2) + gp / 2, j * (hh / 2) + gp / 2, ww / 2 - gp, hh / 2 - gp);
    ctx.restore();
    for (let i = 0; i < 7; i++) {
      const a = t * 0.6 + i * 1.7, px = cx + Math.sin(a) * w * 0.35, py = GROUND - Y(120) + Math.cos(a * 1.3) * Y(60);
      ctx.fillStyle = `rgba(255,250,220,${0.5 + 0.4 * Math.sin(t * 3 + i)})`; ctx.beginPath(); ctx.arc(px, py, 3 * K, 0, Math.PI * 2); ctx.fill();
    }
  }

  // ---------- กล่อง ----------
  function boxState(t) {
    let x = BX, rot = 0, sx = 1, sy = 1;
    if (t < ev.boxIn[0]) return null;
    if (t < ev.boxLand) { const u = ease.outQuad(seg(t, ev.boxIn)); x = lerp(-BOX.w, BX, u); rot = -0.12 * (1 - u); }
    else if (t < ev.boxLand + 0.4) { const a = t - ev.boxLand; sy = 1 - 0.08 * Math.exp(-a * 10) * Math.cos(a * 40); sx = 2 - sy; }
    if (t >= ev.poke && t < ev.flaps) rot = Math.sin((t - ev.poke) * 40) * 0.03 * Math.exp(-(t - ev.poke) * 4);
    for (const w of ev.wiggles) if (t >= w && t < w + BEAT) { const a = t - w; rot = Math.sin(a * 30) * 0.05 * Math.exp(-a * 4); sx = 1.04; }
    if (t >= ev.stuck && t < ev.popOut[0]) sx = Math.max(sx, 1.06);
    if (t >= ev.bulge[0] && t < ev.burst) { const u = seg(t, ev.bulge); sx = 1 + 0.32 * u; sy = 1 + 0.12 * u; rot = Math.sin(t * 28) * 0.03 * u; }
    const open = t >= ev.flaps, broken = t >= ev.burst;
    return { x, rot, sx, sy, open, broken };
  }
  function boxBack(ctx, b) { // ด้านในกล่อง (วาดก่อนโมจิ)
    if (!b || b.broken || !b.open) return;
    ctx.save(); ctx.translate(b.x, GROUND); ctx.rotate(b.rot); ctx.scale(b.sx, b.sy);
    const { w, h, d } = BOX;
    G.poly(ctx, [[-w / 2, -h], [w / 2, -h], [w / 2 + d * 0.6, -h - d * 0.5], [-w / 2 + d * 0.6, -h - d * 0.5]], { fill: CB_IN, lw: 4, stroke: INK, seed: 61, step: 30 });
    ctx.restore();
  }
  function boxFront(ctx, b, t) {
    if (!b) return;
    const { w, h, d } = BOX;
    if (b.broken) { debris(ctx, t); return; }
    ctx.save(); ctx.translate(b.x, GROUND); ctx.rotate(b.rot); ctx.scale(b.sx, b.sy);
    ctx.fillStyle = 'rgba(60,40,30,0.16)'; ctx.beginPath(); ctx.ellipse(d * 0.3, 2, w * 0.62, 14 * K, 0, 0, Math.PI * 2); ctx.fill();
    G.poly(ctx, [[w / 2, 0], [w / 2 + d * 0.6, -d * 0.5], [w / 2 + d * 0.6, -h - d * 0.5], [w / 2, -h]], { fill: CB_D, lw: 4, stroke: INK, seed: 62, step: 30 }); // ข้าง
    G.rrect(ctx, -w / 2, -h, w, h, 6, { fill: CB, lw: 4.5, stroke: INK, seed: 63 }); // หน้า
    G.line(ctx, [[-w * 0.18, -h * 0.55], [w * 0.18, -h * 0.55]], { color: CB_D, lw: 5, seed: 64 }); // ลายพิมพ์บนกล่อง
    G.line(ctx, [[-w * 0.12, -h * 0.45], [w * 0.12, -h * 0.45]], { color: CB_D, lw: 5, seed: 65 });
    if (!b.open) { // ฝาปิด + เทป
      G.poly(ctx, [[-w / 2, -h], [w / 2, -h], [w / 2 + d * 0.6, -h - d * 0.5], [-w / 2 + d * 0.6, -h - d * 0.5]], { fill: '#E3B67C', lw: 4, stroke: INK, seed: 66, step: 30 });
      G.poly(ctx, [[-w * 0.06, -h], [w * 0.06, -h], [w * 0.06 + d * 0.6, -h - d * 0.5], [-w * 0.06 + d * 0.6, -h - d * 0.5]], { fill: TAPE, lw: 2.5, stroke: INK, seed: 67, step: 30 });
      G.rrect(ctx, -w * 0.06, -h, w * 0.12, h * 0.35, 2, { fill: TAPE, lw: 2.5, stroke: INK, seed: 68 });
    } else { // ฝาเปิดพับออก (เด้งตอนเปิด)
      const f = t < ev.flaps + 0.5 ? ease.outBack(clamp((t - ev.flaps) / 0.35), 2.5) : 1;
      for (const sd of [-1, 1]) {
        ctx.save(); ctx.translate(sd * w / 2, -h); ctx.rotate(sd * (0.6 + 0.25 * f) * f);
        G.poly(ctx, [[0, 0], [sd * w * 0.32, -h * 0.05], [sd * w * 0.3, -h * 0.32], [0, -h * 0.3]], { fill: '#E3B67C', lw: 4, stroke: INK, seed: 69 + sd, step: 20 });
        ctx.restore();
      }
    }
    ctx.restore();
  }
  // เศษกล่องหลังแตก: แผ่นหน้าล้มราบ (ไว้ทับเบาะแมวจนถึงตอนเปิดเผย) ข้างกล่องกระเด็นซ้าย-ขวา
  function debris(ctx, t) {
    const a = t - ev.burst, fly = ease.outQuad(clamp(a / 0.5));
    const { w, h } = BOX;
    const gone = 1 - seg(t, [ev.bedReveal[1], ev.bedReveal[1] + 1]);
    if (gone > 0) for (const [sd, dist, seed] of [[-1, 300, 71], [1, 240, 72]]) { // ข้างกล่องกระเด็นแล้วล้มราบ หายไปหลังเผยเบาะ
      const x = BX + sd * (w * 0.4 + X(dist) * fly), y = GROUND + Y(20) - Y(170) * 4 * fly * (1 - fly);
      ctx.save(); ctx.globalAlpha *= gone; ctx.translate(x, y); ctx.rotate(sd * 2.2 * Math.PI * fly);
      G.poly(ctx, [[-w * 0.2, 0], [w * 0.2, 0], [w * 0.2 - X(20), -Y(26)], [-w * 0.2 - X(20), -Y(26)]], { fill: CB_D, lw: 4, stroke: INK, seed, step: 30 });
      ctx.restore();
    }
    const away = seg(t, ev.bedReveal); // แผ่นหน้าเลื่อนออกเผยเบาะ
    const fx = BX - X(40) - X(520) * ease.inOutQuad(away), fall = ease.outBounce ? ease.outBounce(clamp(a / 0.6)) : clamp(a / 0.6);
    ctx.save(); ctx.translate(fx, GROUND + Y(10));
    G.poly(ctx, [[-w / 2, 0], [w / 2, 0], [w / 2 - X(40) * fall, -h * (1 - 0.82 * fall)], [-w / 2 - X(40) * fall, -h * (1 - 0.82 * fall)]], { fill: CB, lw: 4.5, stroke: INK, seed: 73, step: 30 });
    ctx.restore();
  }

  // ---------- แผ่นกันกระแทก 7x4 เม็ด (+1 เม็ดแรก) ----------
  const WRAP = { x: X(1100), w: X(700), h: Y(150) };
  function wrapPos() { // ตำแหน่งเม็ดทั้ง 29 เม็ด (เม็ดแรกกลางซ้าย แล้วไล่แถว)
    const out = [], cols = 7, rows = 4;
    for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) out.push([WRAP.x - WRAP.w / 2 + (c + 0.5) * (WRAP.w / cols) + (r % 2) * X(20), GROUND - WRAP.h + (r + 0.5) * (WRAP.h / rows)]);
    return [[WRAP.x - WRAP.w / 2 + X(40), GROUND - WRAP.h / 2], ...out];
  }
  const BUBBLES = wrapPos();
  function bubbleWrap(ctx, t) {
    if (t < ev.wrapOut[0] || t >= ev.bedReveal[1] + 2) return;
    const u = ease.outBack(seg(t, ev.wrapOut), 1.5);
    const fade = 1 - seg(t, [ev.bedReveal[0], ev.bedReveal[0] + 1]); // จางไปตอนเบาะโผล่ ไม่ซ้อนกัน
    ctx.save(); ctx.globalAlpha *= fade;
    const x0 = lerp(BX, WRAP.x, u);
    ctx.translate(x0 - WRAP.x, 0);
    ctx.save(); ctx.translate(WRAP.x, GROUND - WRAP.h / 2); ctx.transform(1, 0, -0.35, 1, 0, 0);
    G.rrect(ctx, -WRAP.w / 2, -WRAP.h / 2, WRAP.w, WRAP.h, 10, { fill: 'rgba(220,240,250,0.85)', lw: 3.5, stroke: INK, seed: 80 });
    ctx.restore();
    S.popNotes.forEach((n, i) => {
      const [bx, by] = BUBBLES[i];
      const xx = bx - (by - (GROUND - WRAP.h / 2)) * 0.35;
      if (t < n.t) { ctx.fillStyle = 'rgba(255,255,255,0.95)'; ctx.strokeStyle = 'rgba(107,70,54,0.55)'; ctx.lineWidth = 2 * K; ctx.beginPath(); ctx.ellipse(xx, by, X(20), Y(12), 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke(); }
      else if (t < n.t + 0.35) { const a = (t - n.t) / 0.35; G.star(ctx, xx, by - Y(20) * a, X(22) * (1 - a * 0.5), { fill: '#FFE08A', seed: 90 + i }); }
      else { ctx.strokeStyle = 'rgba(107,70,54,0.35)'; ctx.lineWidth = 2 * K; ctx.beginPath(); ctx.ellipse(xx, by, X(14), Y(6), 0, 0, Math.PI * 2); ctx.stroke(); }
    });
    ctx.restore();
  }

  // ---------- เบาะแมว ----------
  function bedState(t) {
    if (t < ev.bedReveal[0]) return null;
    let x = BX;
    if (t >= ev.push[0]) x = lerp(BX, SUNX, ease.inOutQuad(seg(t, ev.push)));
    return { x };
  }
  const BED = { w: 680 * K, h: 170 * K }; // กว้างกว่าตัวโมจิ ให้เห็นขอบเบาะรอบตัว
  function bedBack(ctx, b) {
    if (!b) return;
    G.ellipse(ctx, b.x, GROUND - BED.h * 0.55, BED.w / 2, BED.h * 0.5, { fill: '#F3C7D3', lw: 4.5, stroke: INK, seed: 100 }); // ขอบหลัง
    G.ellipse(ctx, b.x, GROUND - BED.h * 0.55, BED.w * 0.4, BED.h * 0.32, { fill: '#FDF3E7', lw: 3, stroke: INK, seed: 101 }); // เบาะใน
  }
  function bedFront(ctx, b) {
    if (!b) return;
    ctx.save(); ctx.beginPath(); ctx.rect(b.x - BED.w, GROUND - BED.h * 0.55, BED.w * 2, BED.h * 2); ctx.clip();
    G.ellipse(ctx, b.x, GROUND - BED.h * 0.4, BED.w / 2, BED.h * 0.42, { fill: '#F3C7D3', lw: 4.5, stroke: INK, seed: 102 }); // ขอบหน้า
    for (const k of [-0.25, 0, 0.25]) G.ellipse(ctx, b.x + BED.w * k, GROUND - BED.h * 0.28, X(10), Y(8), { fill: '#FFFFFF', lw: 0, seed: 103 + k * 10, second: false }); // ลายจุด
    ctx.restore();
  }

  // ---------- โมจิ: สถานะ ณ เวลา t ----------
  function hopAlong(t, a, b, x0, x1, step = BEAT, height = 46) { // กระดึ๊บทีละจังหวะ
    const n = Math.max(1, Math.round((b - a) / step)), u = clamp((t - a) / (b - a)) * n, i = Math.min(n - 1, Math.floor(u)), f = u - i;
    return { x: lerp(x0, x1, (i + ease.inOutQuad(f)) / n), y: Math.sin(Math.PI * f) * height * K, step: i };
  }
  function mochi(t) {
    const o = { x: M0, y: GROUND, s: MS, eyes: 'closed', sx: 1, sy: 1, layer: 'front' };
    const breathe = Math.sin(t * 2.2) * 0.015;
    if (t < ev.yawn) { o.sy = 1 + breathe; }
    else if (t < ev.stretch[0]) { o.pose = 'yawn'; o.sy = 1 + 0.08 * Math.sin(Math.PI * seg(t, [ev.yawn, ev.stretch[0]])); }
    else if (t < ev.pout) { const u = Math.sin(Math.PI * seg(t, ev.stretch)); o.eyes = 'happy'; o.sy = 1 + 0.22 * u; o.sx = 1 - 0.1 * u; } // บิดขี้เกียจ ยืดตัว
    else if (t < ev.notice) { o.pose = t < ev.boxIn[0] ? 'pout' : 'sleepy'; o.sy = 1 + breathe; }
    else if (t < ev.walk[0]) { o.eyes = 'wide'; const a = t - ev.notice; o.sy = 1 + 0.12 * Math.exp(-a * 6); o.sx = 2 - o.sy; }
    else if (t < ev.sniffs[0]) { // เดินไปหากล่อง (หันซ้าย)
      const h = hopAlong(t, ev.walk[0], ev.walk[1], M0, BX + BOX.w / 2 + X(190), BEAT, 30);
      o.x = h.x; o.y = GROUND - h.y; o.pose = h.step % 2 ? 'side' : 'side-walk'; o.facing = -1;
    } else if (t < ev.poke) { // ดมกล่อง
      o.x = BX + BOX.w / 2 + X(190); o.pose = 'side'; o.facing = -1;
      const last = [...ev.sniffs].reverse().find((s) => t >= s), a = t - last;
      o.x -= X(18) * Math.sin(Math.PI * clamp(a / 0.3)); o.rot = -0.05 * Math.sin(Math.PI * clamp(a / 0.3));
    } else if (t < ev.flaps) { o.x = BX + BOX.w / 2 + X(190); o.pose = 'side'; o.facing = -1; const a = t - ev.poke; o.x -= X(40) * Math.sin(Math.PI * clamp(a / 0.25)); }
    else if (t < ev.delight) { o.x = BX + BOX.w / 2 + X(230); o.eyes = 'wide'; const a = t - ev.flaps; o.y = GROUND - Y(60) * Math.max(0, Math.sin(Math.PI * clamp(a / 0.4))); }
    else if (t < ev.crouch1) { o.x = BX + BOX.w / 2 + X(230); o.pose = 'delight'; o.sy = 1 + 0.04 * Math.sin(t * 12); }
    else if (t < ev.jump1[0]) { o.x = BX + BOX.w / 2 + X(230); o.pose = 'delight'; o.sy = 0.82; o.sx = 1.12; }
    else if (t < ev.stuck) { // กระโดดลงกล่อง
      const u = seg(t, ev.jump1); o.x = lerp(BX + BOX.w / 2 + X(230), BX, u); o.y = lerp(GROUND, GROUND - BOX.h * 0.55, u) - Y(260) * 4 * u * (1 - u);
      o.eyes = 'happy'; o.sy = 1.1; o.sx = 0.92; if (u > 0.5) o.layer = 'inbox';
    } else if (t < ev.popOut[0]) { // ติดครึ่งตัว ดิ้นดุ๊กดิ๊ก
      o.x = BX; o.y = GROUND - BOX.h * 0.55; o.layer = 'inbox'; o.sx = 1.12; o.sy = 0.9;
      o.pose = t < ev.wiggles[0] ? null : 'pout'; o.eyes = 'wide';
      for (const w of ev.wiggles) if (t >= w && t < w + BEAT) { const a = t - w; o.rot = Math.sin(a * 30) * 0.08 * Math.exp(-a * 3); o.y -= Y(12) * Math.sin(Math.PI * clamp(a / 0.3)); }
      const a0 = t - ev.stuck; if (a0 < 0.4) { o.sy = 0.9 - 0.12 * Math.exp(-a0 * 8); o.sx = 2.02 - o.sy; }
    } else if (t < ev.popOut[1]) { // หลุดกระเด็น หมุนตัว
      const u = seg(t, ev.popOut); o.x = lerp(BX, BX + X(460), u); o.y = lerp(GROUND - BOX.h * 0.55, GROUND, u) - Y(330) * 4 * u * (1 - u);
      o.rot = Math.PI * 2 * ease.inOutQuad(u); o.eyes = 'wide';
    } else if (t < ev.idea) { // งงๆ ดาวหมุน
      o.x = BX + X(460); const a = t - ev.popOut[1]; o.sy = 1 - 0.25 * Math.exp(-a * 7) * Math.cos(a * 22); o.sx = 2 - o.sy;
      o.pose = t < ev.dizzy[1] ? 'surprised' : 'pout'; o.rot = t < ev.dizzy[1] ? Math.sin(t * 6) * 0.06 : 0;
    } else if (t < ev.squish[0]) { o.x = BX + X(460); o.pose = 'delight'; }
    else if (t < ev.slideIn[0]) { // ยืดตัวแบนเป็นแป้งโมจิ
      const u = ease.inOutQuad(seg(t, ev.squish)); o.x = BX + X(460); o.eyes = 'happy'; o.sy = 1 - 0.58 * u; o.sx = 1 + 0.7 * u + 0.05 * Math.sin(t * 9) * u;
    } else if (t < ev.peek) { // ไถลเข้ากล่องทั้งตัวแบนๆ
      const u = seg(t, ev.slideIn); o.x = lerp(BX + X(460), BX, ease.inOutQuad(u)); o.y = GROUND - Y(220) * Math.sin(Math.PI * u) - BOX.h * 0.2 * u;
      o.eyes = 'happy'; o.sy = 0.42; o.sx = 1.7; if (u > 0.55) o.layer = 'inbox';
    } else if (t < ev.burst) { // โผล่หัวพ้นขอบ แล้วตัวพองกลับจนกล่องป่อง
      const g = seg(t, ev.bulge); o.x = BX; o.layer = 'inbox'; o.pose = g > 0 ? 'surprised' : 'happy';
      o.y = GROUND - BOX.h * (0.2 + 0.25 * seg(t, [ev.peek, ev.peek + 0.4])); o.sx = 1 + 0.3 * g; o.sy = 0.75 + 0.25 * seg(t, [ev.peek, ev.peek + 0.4]) + 0.1 * g;
    } else if (t < ev.wrapOut[0]) { // กล่องแตก นั่งงง แล้วร้องไห้
      o.x = BX; const a = t - ev.burst; o.y = GROUND - Y(120) * Math.max(0, Math.sin(Math.PI * clamp(a / 0.45)));
      o.eyes = t < ev.sad[0] ? 'wide' : 'sad'; o.tears = t >= ev.sad[0] ? 1 : 0;
    } else if (t < ev.firstPop) { // แผ่นกันกระแทกโผล่ เดินไปเหยียบ
      const u = seg(t, [ev.wrapOut[1], ev.firstPop]); o.x = lerp(BX, BUBBLES[0][0] + X(30), ease.inOutQuad(u)); o.y = GROUND - Y(80) * Math.sin(Math.PI * u);
      o.pose = t < ev.wrapOut[1] ? 'open' : 'side'; o.facing = 1;
    } else if (t < ev.tired) { // ป๊อปๆ ทีละเม็ด กระโดดไปตามเม็ด
      const i = S.popNotes.findIndex((n) => n.t > t) - 1, k = i < 0 ? S.popNotes.length - 1 : i;
      const p0 = BUBBLES[Math.max(0, k)], p1 = BUBBLES[Math.min(S.popNotes.length - 1, k + 1)];
      const t0 = S.popNotes[k].t, f = clamp((t - t0) / BEAT);
      o.x = lerp(p0[0], p1[0], ease.inOutQuad(f)) + X(30); o.y = GROUND - Y(70) * Math.sin(Math.PI * f);
      const land = Math.exp(-(t - t0) * 10); o.sy = 1 - 0.18 * land; o.sx = 1 + 0.14 * land;
      o.pose = k === 0 && t < ev.firstPop + BEAT ? 'surprised' : 'delight';
    } else if (t < ev.bedReveal[0]) { // เหนื่อย หาว
      o.x = BUBBLES[S.popNotes.length - 1][0] + X(30); o.pose = t < ev.yawn2 ? 'happy' : 'yawn'; o.sy = 1 + breathe;
    } else if (t < ev.delight2) { o.x = BUBBLES[S.popNotes.length - 1][0] + X(30); o.eyes = t < ev.wow ? 'open' : 'wide'; }
    else if (t < ev.push[0]) { // กระดึ๊บไปอยู่ซ้ายเบาะ
      const h = hopAlong(t, ev.delight2, ev.push[0], BUBBLES[S.popNotes.length - 1][0] + X(30), BX - BED.w / 2 - X(150), BEAT, 40);
      o.x = h.x; o.y = GROUND - h.y; o.pose = h.step % 2 ? 'side' : 'side-walk'; o.facing = -1;
    } else if (t < ev.hopIn[0]) { // ดันเบาะไปที่แดด
      const b = bedState(t); o.x = b.x - BED.w / 2 - X(150); o.pose = Math.floor((t - ev.push[0]) / BEAT) % 2 ? 'side' : 'side-walk'; o.facing = 1;
      o.rot = 0.06;
    } else if (t < ev.fit) { // กระโดดลงเบาะ
      const u = seg(t, ev.hopIn); o.x = lerp(SUNX - BED.w / 2 - X(150), SUNX, u); o.y = lerp(GROUND, GROUND - BED.h * 0.35, u) - Y(240) * 4 * u * (1 - u);
      o.eyes = 'happy'; o.layer = u > 0.6 ? 'bed' : 'front';
    } else { // พอดีเป๊ะ หลับในแดด
      o.x = SUNX; o.y = GROUND - BED.h * 0.35; o.layer = 'bed'; const a = t - ev.fit;
      o.sy = 1 - 0.2 * Math.exp(-a * 6) * Math.cos(a * 18) + breathe; o.sx = 2 - o.sy;
      o.eyes = t < ev.cozy ? 'happy' : 'closed';
    }
    return o;
  }

  // ---------- เครื่องหมายเหนือหัว ----------
  function marks(ctx, t, o) {
    const top = o.y - (Ch.mochi.height * o.s + Y(70)) * Math.max(0.5, o.sy || 1);
    const txt = (s, t0, d, color = INK, size = 100) => { const p = pop(t, t0, d); if (p) G.text(ctx, s, o.x, top, { size: size * K * p, color, align: 'center', fam: 'Patrick Hand' }); };
    txt('?', ev.notice, BEAT * 2.5); txt('!', ev.flaps, BEAT * 1.5, '#E0703E', 120); txt('?', ev.bedReveal[1] - BEAT, BEAT * 1.5);
    txt('!', ev.wow, BEAT * 1.5, '#E0703E', 120);
    if (t >= ev.dizzy[0] && t < ev.dizzy[1]) for (let i = 0; i < 3; i++) { const a = t * 5 + (i * Math.PI * 2) / 3; G.star(ctx, o.x + Math.cos(a) * X(120), top + Y(60) + Math.sin(a) * Y(30), X(20), { fill: '#FFE08A', seed: 110 + i }); }
    const id = pop(t, ev.idea, BEAT * 2);
    if (id) {
      ctx.save(); ctx.translate(o.x, top - Y(20)); ctx.scale(id, id);
      G.ellipse(ctx, 0, 0, X(34), X(38), { fill: '#FFE08A', lw: 4, stroke: INK, seed: 50 });
      G.rrect(ctx, -X(14), X(32), X(28), X(18), 4, { fill: '#D9D3C7', lw: 3, stroke: INK, seed: 51 });
      for (let i = 0; i < 6; i++) { const a = i / 6 * Math.PI * 2 - Math.PI / 2; G.line(ctx, [[Math.cos(a) * X(50), Math.sin(a) * X(50)], [Math.cos(a) * X(66), Math.sin(a) * X(66)]], { color: '#E0A43E', lw: 4, seed: 52 + i }); }
      ctx.restore();
    }
    if (o.eyes === 'closed' && (t < ev.yawn || t >= ev.sleep)) for (let i = 0; i < 3; i++) {
      const p = (t * 0.5 + i / 3) % 1;
      G.text(ctx, 'z', o.x + X(170) + p * X(80), o.y - Ch.mochi.height * o.s - p * Y(130), { size: (36 + i * 10) * K, color: '#8C88B8', alpha: Math.sin(Math.PI * p), fam: 'Patrick Hand' });
    }
  }

  function titleCard(ctx, show, big) {
    if (show <= 0) return;
    ctx.save(); ctx.globalAlpha *= show;
    const y = big ? Y(250) : Y(150), tx = big ? X(620) : W / 2;
    G.text(ctx, 'Mochi', tx, y, { size: (big ? 150 : 110) * K, color: '#7D79B5', align: 'center', stroke: '#FFFFFF', strokeW: 14 });
    G.text(ctx, 'and the Box', tx, y + Y(big ? 110 : 80), { size: (big ? 70 : 54) * K, color: INK, align: 'center', stroke: '#FFFFFF', strokeW: 10 });
    ctx.restore();
  }

  Studio.film({
    init: () => Ch.mochi.load(),
    draw(ctx, t) {
      room(ctx);
      sunlight(ctx, t);
      const b = boxState(t), bed = bedState(t), o = mochi(t);
      // ลำดับชั้น: เบาะ (โมจินั่งในเบาะ) -> แผ่นกันกระแทก -> กล่อง (โมจิในกล่อง / เศษกล่องทับเบาะจนเปิดเผย) -> โมจิด้านหน้า
      bedBack(ctx, bed);
      if (o.layer === 'bed') Ch.mochi(ctx, o);
      bedFront(ctx, bed);
      bubbleWrap(ctx, t);
      boxBack(ctx, b);
      if (o.layer === 'inbox') Ch.mochi(ctx, o);
      boxFront(ctx, b, t);
      if (o.layer === 'front') Ch.mochi(ctx, o);
      marks(ctx, t, o);
      const [ta, tb] = ev.title;
      titleCard(ctx, clamp((t - ta) / 0.4) * (1 - clamp((t - tb) / 0.5)), false);
      titleCard(ctx, clamp((t - ev.end) / 0.6), true);
      if (t < 0.4) { ctx.fillStyle = `rgba(252,230,216,${1 - t / 0.4})`; ctx.fillRect(0, 0, W, H); }
    },
  });
})();
