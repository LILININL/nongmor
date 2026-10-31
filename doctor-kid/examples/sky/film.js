// THE FILM: น้องหมอ explains why the sky is blue. A sketch is drawn on graph paper beat by beat
// (sun -> rainbow beam -> air -> blue scatter -> blue sky) while he bounces with his own voice.
(function () {
  const U = globalThis.U, G = globalThis.G, S = globalThis.SCORE, Studio = globalThis.Studio;
  const { ev, lines } = S;
  const { clamp, lerp, ease } = U;
  const W = G.W, H = G.H;
  const TH = 'Leelawadee UI';
  const ENV = globalThis.VOICE_ENV || [];
  const INK = '#2E2A4A';

  // the sketch box
  const BX = 80, BY = 420, BW = W - 160, BH = 640;
  const SUN = [BX + 140, BY + 130];
  const HIT = [BX + BW * 0.52, BY + BH * 0.55]; // where the beam meets the air
  const RAINBOW = ['#E5484D', '#F28C28', '#F5C518', '#46A758', '#3E8EDE', '#5B5BD6', '#8E4EC6'];
  const rnd = (i, k) => U.hash(i, k);
  // air dots, kept clear of the sun and its label
  const AIR = Array.from({ length: 40 }, (_, i) => [BX + 60 + rnd(i, 1) * (BW - 120), BY + 60 + rnd(i, 2) * (BH - 230)])
    .filter(([x, y]) => Math.hypot(x - SUN[0], y - SUN[1] - 40) > 190).slice(0, 24);
  const AIR_LABEL = [BX + BW * 0.45, BY + 70];

  const prog = (t, t0, d) => clamp((t - t0) / d);
  // the first k (0..1) of a polyline: lets any stroke "draw itself"
  function partial(pts, k) {
    if (k >= 1) return pts;
    const seg = []; let tot = 0;
    for (let i = 1; i < pts.length; i++) { const l = Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]); seg.push(l); tot += l; }
    let left = tot * k; const out = [pts[0]];
    for (let i = 1; i < pts.length; i++) {
      if (left >= seg[i - 1]) { out.push(pts[i]); left -= seg[i - 1]; continue; }
      const f = left / seg[i - 1]; out.push([lerp(pts[i - 1][0], pts[i][0], f), lerp(pts[i - 1][1], pts[i][1], f)]); break;
    }
    return out;
  }
  const draw = (ctx, pts, k, o) => { if (k > 0) G.line(ctx, partial(pts, k), o); };

  // ---------- the character: AI-drawn chibi, white background keyed out once ----------
  let hero = null;
  function keyOut(img) {
    const c = G.makeCanvas(img.width, img.height), x = c.getContext('2d');
    x.drawImage(img, 0, 0);
    const d = x.getImageData(0, 0, c.width, c.height), p = d.data, w = c.width, h = c.height;
    const white = (i) => p[i] > 228 && p[i + 1] > 228 && p[i + 2] > 228;
    // flood fill from the border: only the background is reached, the white coat is fenced by its outline
    const seen = new Uint8Array(w * h), stack = [];
    for (let i = 0; i < w; i++) stack.push(i, (h - 1) * w + i);
    for (let j = 0; j < h; j++) stack.push(j * w, j * w + w - 1);
    while (stack.length) {
      const q = stack.pop(); if (seen[q]) continue; seen[q] = 1;
      if (!white(q * 4)) continue;
      p[q * 4 + 3] = 0;
      const qx = q % w, qy = (q / w) | 0;
      if (qx > 0) stack.push(q - 1); if (qx < w - 1) stack.push(q + 1); if (qy > 0) stack.push(q - w); if (qy < h - 1) stack.push(q + w);
    }
    let x0 = w, y0 = h, x1 = 0, y1 = 0;
    for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) if (p[(j * w + i) * 4 + 3]) { x0 = Math.min(x0, i); x1 = Math.max(x1, i); y0 = Math.min(y0, j); y1 = Math.max(y1, j); }
    x.putImageData(d, 0, 0);
    return { c, x0, y0, w: x1 - x0 + 1, h: y1 - y0 + 1 };
  }

  function character(ctx, t) {
    if (!hero) return;
    const f = Math.floor(t * S.FPS), e = ENV[f] || 0;
    const hopT = t - ev.wow, hop = hopT > 0 && hopT < 0.55 ? Math.sin((hopT / 0.55) * Math.PI) : 0;
    const Hh = 700, Ww = (hero.w / hero.h) * Hh;
    const fx = W - 300, fy = H - 70; // feet
    const curious = t >= ev.question && t < lines[1].t ? -0.06 : 0;
    ctx.save();
    ctx.translate(fx, fy - 18 * e - 130 * hop + Math.sin(t * 2.2) * 4);
    ctx.rotate(curious + Math.sin(t * 1.7) * 0.02);
    ctx.scale(1 - 0.02 * e + 0.05 * hop, 1 + 0.04 * e - 0.03 * hop);
    ctx.fillStyle = 'rgba(46,42,74,0.12)'; ctx.beginPath(); ctx.ellipse(0, 4, Ww * 0.35, 16, 0, 0, Math.PI * 2); ctx.fill();
    ctx.drawImage(hero.c, hero.x0, hero.y0, hero.w, hero.h, -Ww / 2, -Hh, Ww, Hh);
    ctx.restore();
  }

  function paper(ctx) {
    G.bg(ctx, '#F6F1E4');
    ctx.save(); ctx.strokeStyle = 'rgba(90,130,190,0.13)'; ctx.lineWidth = 2;
    for (let x = 0; x <= W; x += 60) { ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, H); ctx.stroke(); }
    for (let y = 0; y <= H; y += 60) { ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(W, y); ctx.stroke(); }
    ctx.restore();
  }

  function title(ctx, t) {
    const k = prog(t, ev.question, 1.0);
    if (k <= 0) return;
    ctx.save(); ctx.beginPath(); ctx.rect(0, 0, W * ease.outQuad(k) + 10, H); ctx.clip();
    G.text(ctx, 'ทำไมท้องฟ้า', W / 2, 285, { size: 92, fam: TH, color: INK, align: 'center' });
    G.text(ctx, 'ถึงเป็นสีฟ้า?', W / 2, 385, { size: 92, fam: TH, color: '#3E8EDE', align: 'center' });
    ctx.restore();
    draw(ctx, [[W / 2 - 250, 405], [W / 2 + 250, 398]], prog(t, ev.question + 0.6, 0.5), { lw: 7, color: '#F28C28', seed: 3 });
  }

  function sketch(ctx, t) {
    // the sky washes in first so every stroke sits on top of it
    const fill = prog(t, ev.fill, 1.4);
    if (fill > 0) {
      ctx.save(); ctx.beginPath(); ctx.rect(BX, BY, BW, BH - 120); ctx.clip();
      const g = ctx.createLinearGradient(0, BY, 0, BY + BH);
      g.addColorStop(0, `rgba(80,160,235,${0.75 * fill})`); g.addColorStop(1, `rgba(170,215,250,${0.6 * fill})`);
      ctx.fillStyle = g; ctx.fillRect(BX, BY, BW, (BH - 120) * ease.outQuad(fill)); ctx.restore();
      const cl = prog(t, ev.fill + 0.6, 0.6);
      for (const [cx, cy, s] of [[BX + 620, BY + 110, 1], [BX + 380, BY + 230, 0.7]]) if (cl > 0) for (const [dx, dy, r] of [[-40, 0, 34], [0, -18, 44], [44, 0, 34]]) G.ellipse(ctx, cx + dx * s, cy + dy * s, r * s * cl, r * s * 0.8 * cl, { fill: '#FFFFFF', lw: 3, seed: cx + dx });
    }
    // frame of the drawing
    const fr = prog(t, ev.question, 0.9);
    draw(ctx, [[BX, BY], [BX + BW, BY], [BX + BW, BY + BH], [BX, BY + BH], [BX, BY - 2]], fr, { lw: 5, color: INK, seed: 11, step: 30 });

    // "?" floating before the answer
    const qa = clamp(prog(t, ev.question + 0.4, 0.4) - prog(t, ev.sun - 0.3, 0.3));
    if (qa > 0) for (let i = 0; i < 3; i++) G.text(ctx, '?', BX + 260 + i * 200, BY + 340 + Math.sin(t * 4 + i * 2) * 18, { size: 130 + i * 20, fam: TH, color: ['#3E8EDE', '#F28C28', '#8E4EC6'][i], align: 'center', alpha: qa });

    // ground: the earth
    draw(ctx, [[BX + 4, BY + BH - 110], [BX + BW * 0.3, BY + BH - 140], [BX + BW * 0.7, BY + BH - 140], [BX + BW - 4, BY + BH - 110]], prog(t, ev.air, 0.6), { lw: 6, color: '#46A758', seed: 21, step: 24 });
    if (t > ev.air + 0.5) G.text(ctx, 'โลก', BX + BW / 2, BY + BH - 40, { size: 50, fam: TH, color: '#46A758', align: 'center', alpha: prog(t, ev.air + 0.5, 0.3) });

    // the sun: stamped with a pop, then its rays draw out
    const sp = prog(t, ev.sun, 0.35);
    if (sp > 0) {
      const r = 62 * ease.outBack(sp, 2.5);
      for (let i = 0; i < 10; i++) {
        const a = (i / 10) * Math.PI * 2 + t * 0.4;
        draw(ctx, [[SUN[0] + Math.cos(a) * 80, SUN[1] + Math.sin(a) * 80], [SUN[0] + Math.cos(a) * 112, SUN[1] + Math.sin(a) * 112]], prog(t, ev.sun + 0.2 + i * 0.03, 0.2), { lw: 6, color: '#F28C28', seed: 30 + i });
      }
      G.ellipse(ctx, SUN[0], SUN[1], r, r, { fill: '#F5C518', lw: 5, stroke: '#D9822B', seed: 41 });
      if (sp >= 1) { // a face, so the sun belongs in the same world as น้องหมอ
        for (const sd of [-1, 1]) G.ellipse(ctx, SUN[0] + sd * 20, SUN[1] - 8, 5, 7, { fill: INK, lw: 0, seed: 42 + sd });
        G.line(ctx, [[SUN[0] - 16, SUN[1] + 14], [SUN[0], SUN[1] + 24], [SUN[0] + 16, SUN[1] + 14]], { lw: 4, color: INK, seed: 45 });
      }
      G.text(ctx, 'แสงแดด', SUN[0], SUN[1] + 165, { size: 46, fam: TH, color: '#D9822B', align: 'center', alpha: prog(t, ev.sun + 0.3, 0.3) });
    }

    // the white beam, which fans into its colours on "หลายสี"
    draw(ctx, [[SUN[0] + 70, SUN[1] + 40], HIT], prog(t, ev.sun + 0.5, 0.5), { lw: 16, color: '#FFFBEA', seed: 50 });
    draw(ctx, [[SUN[0] + 70, SUN[1] + 40], HIT], prog(t, ev.sun + 0.5, 0.5), { lw: 4, color: '#E8C76A', seed: 51 });
    RAINBOW.forEach((c, i) => {
      const end = [BX + BW - 30, BY + 150 + i * 46];
      draw(ctx, [HIT, end], prog(t, ev.split + i * 0.05, 0.45), { lw: 9, color: c, seed: 60 + i });
    });

    // air: little dots pop in one after another
    AIR.forEach(([x, y], i) => {
      const a = prog(t, ev.air + i * 0.025, 0.2);
      if (a > 0) G.ellipse(ctx, x, y, 9 * ease.outBack(a, 2), 9 * ease.outBack(a, 2), { fill: '#C9D6E8', lw: 2.5, stroke: '#7D8CA8', seed: 70 + i });
    });
    if (t > ev.air + 0.4 && t < ev.fill + 0.8) G.text(ctx, 'อากาศ', AIR_LABEL[0], AIR_LABEL[1], { size: 40, fam: TH, color: '#7D8CA8', align: 'center', alpha: clamp(prog(t, ev.air + 0.4, 0.3) - prog(t, ev.fill, 0.6)) });

    // blue light bouncing from air dot to air dot; the trails fade once the sky turns blue
    const trail = 1 - prog(t, ev.fill, 0.8);
    for (let j = 0; j < 6; j++) {
      const t0 = ev.scatter + j * 0.22, d = 1.5;
      const k = prog(t, t0, d);
      if (k <= 0) continue;
      const path = [HIT, ...[0, 1, 2].map((n) => AIR[Math.floor(rnd(j, 10 + n) * AIR.length)])];
      if (trail > 0) draw(ctx, path, k, { lw: 4, color: '#3E8EDE', alpha: 0.75 * trail, seed: 90 + j, step: 14 });
      const tip = partial(path, k).slice(-1)[0];
      if (k < 1) G.ellipse(ctx, tip[0], tip[1], 11, 11, { fill: '#3E8EDE', lw: 2.5, seed: 110 + j });
    }
  }

  function wow(ctx, t) {
    const a = t - ev.wow;
    if (a < 0) return;
    const s = ease.outBack(clamp(a / 0.3), 3);
    ctx.save(); ctx.translate(250, 1400); ctx.rotate(-0.12); ctx.scale(s, s); // the empty paper left of น้องหมอ
    G.rrect(ctx, -130, -62, 260, 104, 26, { fill: '#F28C28', lw: 5, seed: 130 });
    G.text(ctx, 'เจ๋ง!', 0, 20, { size: 76, fam: TH, color: '#FFFFFF', align: 'center' });
    ctx.restore();
    for (let i = 0; i < 6; i++) {
      const k = clamp((a - i * 0.06) / 0.5);
      if (k <= 0 || k >= 1) continue;
      const ang = -Math.PI / 2 + (i - 2.5) * 0.45;
      G.star(ctx, W - 300 + Math.cos(ang) * 420 * k, H - 520 + Math.sin(ang) * 320 * k, 26 * (1 - k * 0.5), { fill: i % 2 ? '#F5C518' : '#FFFFFF', seed: 140 + i });
    }
  }

  function subtitle(ctx, t) {
    const l = lines.find((x) => t >= x.t - 0.05 && t < x.end + 0.25);
    if (!l) return;
    const pop = ease.outBack(clamp((t - l.t + 0.05) / 0.18), 2);
    let size = 58; ctx.font = G.font(size, TH, 700);
    const tw = ctx.measureText(l.text).width;
    if (tw > W - 140) size = Math.floor(size * (W - 140) / tw);
    ctx.font = G.font(size, TH, 700);
    const w = ctx.measureText(l.text).width + 60, y = 1150;
    ctx.save(); ctx.translate(W / 2, y); ctx.scale(pop, pop);
    G.rrect(ctx, -w / 2, -size * 0.95, w, size * 1.6, 22, { fill: '#FFFFFF', lw: 4, stroke: INK, seed: 150 });
    G.text(ctx, l.text, 0, size * 0.3, { size, fam: TH, color: INK, align: 'center' });
    ctx.restore();
  }

  Studio.film({
    async init() { hero = keyOut(await Studio.loadImage('assets/nongmor-chibi.png')); },
    draw(ctx, t) {
      paper(ctx);
      title(ctx, t);
      sketch(ctx, t);
      character(ctx, t);
      wow(ctx, t);
      subtitle(ctx, t);
    },
    post: { paper: 0.35, vignette: 0.15, grain: 0.03 },
  });
})();
