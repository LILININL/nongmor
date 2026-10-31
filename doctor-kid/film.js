// THE FILM for any น้องหมอ clip (scene.js from nongmor.py): the title on top, one drawing per line in the middle
// (a hand-drawn whiteboard explainer from sketch.js, or a taped real photo), the subtitle, and น้องหมอ in that line's
// pose, bouncing with his voice. Poses are AI-drawn PNGs on white; the white is keyed out once at load.
// Animated poses (2026-10-31): assets/poses/anim/index.json lists poses that also have a drawn frame sequence
// (assets/poses/anim/<pose>/<pose>-fNN.webp, already keyed to transparent, cropped to one box per pose, 640 px tall).
// Those play at 24 drawings/s, looping from the first frame each time the pose appears; any pose without a
// sequence (or whose frames fail to load) falls back to its single PNG exactly as before.
(function () {
  const U = globalThis.U, G = globalThis.G, S = globalThis.SCORE, Studio = globalThis.Studio;
  const { segments, lines } = S;
  const { clamp, ease } = U;
  const W = G.W, H = G.H;
  const TH = 'Leelawadee UI';
  const ENV = globalThis.VOICE_ENV || [];
  const INK = '#2E2A4A';
  const COLORS = ['#3E8EDE', '#F28C28', '#8E4EC6', '#46A758', '#E5484D'];
  const BOARD = { x: W / 2, y: 760, w: 860, h: 560 };

  const pose = {}, photo = {}, anim = {};
  // per-clip seeded hand variety (s6): scale, tilt and which boards the hand enters from the left
  const CLIP_SEED = [...String(S.title)].reduce((h, c) => Math.imul(h ^ c.codePointAt(0), 16777619) >>> 0, 2166136261);
  const crand = (k) => { let x = (CLIP_SEED + k * 2654435761) >>> 0; x ^= x << 13; x >>>= 0; x ^= x >>> 17; x ^= x << 5; return ((x >>> 0) % 10000) / 10000; };
  const HV_SCALE = 0.56 + 0.1 * crand(1), HV_TILT = -0.04 + 0.12 * crand(2);
  const leftEntry = (beat) => crand(10 + [...String(beat)].reduce((h, c) => (h * 31 + c.charCodeAt(0)) % 997, 0)) < 0.4;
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

  // the segment on screen at t: the last one that has started (the first one before anyone speaks)
  const segAt = (t) => { let k = 0; segments.forEach((s, i) => { if (t >= s.t - 0.05) k = i; }); return k; };

  function paper(ctx) {
    G.bg(ctx, '#F6F1E4');
    ctx.save(); ctx.strokeStyle = 'rgba(90,130,190,0.13)'; ctx.lineWidth = 2;
    for (let x = 0; x <= W; x += 60) { ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, H); ctx.stroke(); }
    for (let y = 0; y <= H; y += 60) { ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(W, y); ctx.stroke(); }
    ctx.restore();
  }

  // fit Thai text (no spaces to wrap on) into a width by shrinking, splitting at the space nearest the middle first
  function fitRows(ctx, text, size, width) {
    ctx.font = G.font(size, TH, 700);
    let rows = [text];
    if (ctx.measureText(text).width > width && text.includes(' ')) {
      const cuts = [...text].map((c, i) => (c === ' ' ? i : -1)).filter((i) => i > 0);
      const cut = cuts.reduce((a, b) => (Math.abs(b - text.length / 2) < Math.abs(a - text.length / 2) ? b : a));
      rows = [text.slice(0, cut).trim(), text.slice(cut).trim()];
    }
    const widest = Math.max(...rows.map((r) => ctx.measureText(r).width));
    return { rows, size: widest > width ? Math.floor(size * width / widest) : size };
  }

  // cold-open hook (2026-10-31e): 3-6 bold Thai words in the top area for the first ~2 s (above the photo/board, clear of the
  // subtitle at y=1130 and the hand), popping in with a punch; the clip title wipes in after it fades
  const HOOK = String(S.hook || '').trim(), HOOK_T = 2.2, LOOK = (S.style && S.style.hook_look) || 'punch';
  const HOOK_COLORS = ['#FFD43B', '#FF8A65', '#7BD389'], HOOK_BG = HOOK_COLORS[Math.floor(crand(31) * HOOK_COLORS.length) % HOOK_COLORS.length];
  function hook(ctx, t) {
    if (!HOOK || t >= HOOK_T + 0.3) return;
    const out = clamp((t - HOOK_T) / 0.3), a = clamp(t / 0.22);
    const { rows, size } = fitRows(ctx, HOOK, 96, W - 200);
    ctx.font = G.font(size, TH, 700);
    const w = Math.max(...rows.map((r) => ctx.measureText(r).width)) + 70, h = rows.length * size * 1.18 + 40;
    let sc = 1, rot = -0.035, dx = 0;
    if (LOOK === 'stamp') { sc = 1 + 1.2 * (1 - ease.outQuad(a)); rot = -0.06 + 0.03 * a; }
    else if (LOOK === 'slide') { dx = -W * (1 - ease.outQuad(a)); rot = 0.02; }
    else sc = ease.outBack(a, 2.4) || 0.01; // punch
    ctx.save(); ctx.globalAlpha = 1 - out; ctx.translate(W / 2 + dx, 250); ctx.rotate(rot); ctx.scale(sc, sc);
    G.rrect(ctx, -w / 2, -h / 2, w, h, 18, { fill: HOOK_BG, lw: 6, stroke: INK, seed: 77 });
    rows.forEach((r, j) => G.text(ctx, r, 0, (j - (rows.length - 1) / 2) * size * 1.18 + size * 0.36, { size, fam: TH, color: INK, align: 'center' }));
    ctx.restore();
  }

  function title(ctx, t) {
    if (HOOK && t < HOOK_T) return;
    const k = clamp((t - (HOOK ? HOOK_T : 0)) / 0.8);
    const { rows, size } = fitRows(ctx, S.title, 76, W - 180);
    ctx.save(); ctx.beginPath(); ctx.rect(0, 0, W * ease.outQuad(k) + 10, 460); ctx.clip();
    rows.forEach((r, i) => G.text(ctx, r, W / 2, 300 + i * size * 1.15 - (rows.length - 1) * size * 0.4, { size, fam: TH, color: i ? '#3E8EDE' : INK, align: 'center' }));
    ctx.restore();
  }

  function board(ctx, t) {
    // hand-drawn explainer board (sketch.js, 2026-10-31): one marker draws the line's picture stroke by stroke, the hand
    // follows the pen, then the ink "boils" a little. Template = segment.draw, words/icons = segment.draw_text.
    let i = segAt(t), s = segments[i];
    if (s.image) return photoBeat(ctx, t, s); // photo beat: the photo big, no frame (no board drawn over it)
    if (s.beat) { // one board for the whole beat (2-3 lines): first line of the beat starts it, it runs to the beat's last line
      let i0 = i; while (i0 > 0 && segments[i0 - 1].beat === s.beat) i0--;
      let i1 = i; while (i1 < segments.length - 1 && segments[i1 + 1].beat === s.beat) i1++;
      s = { ...segments[i0], end: segments[i1].end, text: segments.slice(i0, i1 + 1).map((x) => x.text).join(' ') }; i = i0;
    }
    const a = Math.max(0, t - s.t), img = s.image && photo[s.image];
    globalThis.HAND_MIRROR = !!s.beat && leftEntry(s.beat); // entry side varies per board (seeded per clip)
    if (!globalThis.SKETCH) return;
    ctx.save(); ctx.translate(BOARD.x, BOARD.y);
    try { globalThis.SKETCH.board(ctx, s, i, a, img || null, t); } catch (e) { console.error('board: ' + String(e)); }
    ctx.restore();
  }

  // photo beat (s6 sample): the photo shown big with no frame, slowly zooming; panned so the target sits within reach
  const PH = { x: 50, y: 400, w: 980, h: 650 };
  function photoLayout(s, t) {
    const img = photo[s.image]; if (!img) return null;
    const a = Math.max(0, t - s.t), first = s === segments[0];
    // first photo = the cold open: a quick punch-in (starts 12% closer and settles), on screen from frame 0
    const z = (1.18 + 0.05 * clamp(a / Math.max(1, s.end - s.t))) * (first ? 1 + 0.12 * (1 - ease.outQuad(clamp(t / 0.45))) : 1);
    const sc = Math.max(PH.w / img.width, PH.h / img.height) * z, dw = img.width * sc, dh = img.height * sc;
    const drift = clamp(a / Math.max(1, s.end - s.t)), want = { x: PH.x + PH.w / 2 + ((Array.isArray(s.point) ? s.point[0] : 0.5) - 0.5) * 60 * (1 - drift), y: PH.y + PH.h / 2 }; // gentle pan toward the subject
    const pt = Array.isArray(s.point) ? s.point : [0.5, 0.45], px = pt[0] * dw, py = pt[1] * dh;
    const ox = clamp((want.x - PH.x - px), PH.w - dw, 0) + PH.x, oy = clamp((want.y - PH.y - py), PH.h - dh, 0) + PH.y;
    return { img, ox, oy, dw, dh, tx: ox + px, ty: oy + py };
  }
  function photoBeat(ctx, t, s) {
    const L = photoLayout(s, t); if (!L) return;
    const k = s === segments[0] ? 1 : ease.outQuad(clamp((t - s.t + 0.05) / 0.35));
    ctx.save(); ctx.globalAlpha = k;
    ctx.beginPath(); ctx.rect(PH.x, PH.y, PH.w, PH.h); ctx.clip();
    ctx.drawImage(L.img, L.ox, L.oy, L.dw, L.dh);
    ctx.restore();
  }
  function subtitle(ctx, t) {
    const l = lines.find((x) => t >= x.t && t < x.end);
    if (!l) return;
    const pop = ease.outBack(clamp((t - l.t + 0.05) / 0.18), 2);
    const { rows, size } = fitRows(ctx, l.text.trim(), 54, W - 160);
    ctx.font = G.font(size, TH, 700);
    const w = Math.max(...rows.map((r) => ctx.measureText(r).width)) + 60, h = rows.length * size * 1.3 + 24, y = 1130;
    ctx.save(); ctx.translate(W / 2, y); ctx.scale(pop, pop);
    G.rrect(ctx, -w / 2, -h / 2, w, h, 22, { fill: '#FFFFFF', lw: 4, stroke: INK, seed: 150 });
    rows.forEach((r, j) => G.text(ctx, r, 0, (j - (rows.length - 1) / 2) * size * 1.3 + size * 0.35, { size, fam: TH, color: INK, align: 'center' }));
    ctx.restore();
  }

  // how each pose moves (2026-10-31): every pose breathes, hops in when it appears, and some poses add their own motion
  // on top. Poses not listed only breathe + bounce with the voice. A new pose PNG can join a group by adding its name here.
  const MOTION = {
    shocked: 'jolt', gasp: 'jolt', mindblown: 'jolt', warn: 'jolt', megaphone: 'jolt', idea: 'jolt',
    scared: 'tremble', worried: 'tremble', flashlight: 'tremble', peek: 'tremble',
    angry: 'shake', fight: 'shake', pout: 'shake',
    cheer: 'hop', fanboy: 'hop', lightstick: 'hop', laugh: 'hop', hero: 'hop', 'thumbs-up': 'hop', peace: 'hop', dance: 'hop',
    sad: 'droop', sob: 'droop', sigh: 'droop', touched: 'droop', yawn: 'droop', relieved: 'droop',
    think: 'tilt', curious: 'tilt', confused: 'tilt', magnify: 'tilt', shrug: 'tilt', whistle: 'tilt', hope: 'tilt',
    sneak: 'tiptoe', whisper: 'tiptoe', nod: 'nod', bow: 'nod', run: 'run',
  };
  // animated poses already move their whole body in the drawings, so the preset is turned down for them
  // (jolt stays at half as a quick entrance accent; the others would double up and are switched off)
  const SEQ_MOTION = { jolt: 0.5 };
  // a = seconds since this pose appeared; returns offsets in stage pixels / radians / scale factors
  function motion(kind, t, a) {
    const m = { dx: 0, dy: 0, rot: 0, sx: 1, sy: 1 };
    const fade = Math.exp(-Math.max(0, a) * 4);
    if (kind === 'jolt') { m.dx = Math.sin(a * 55) * 16 * fade; m.rot = Math.sin(a * 47) * 0.04 * fade; m.sy = 1 + 0.06 * fade; m.sx = 1 - 0.04 * fade; }
    else if (kind === 'tremble') { m.dx = Math.sin(t * 46) * 3.5; m.rot = Math.sin(t * 39) * 0.012; }
    else if (kind === 'shake') { const k = 0.4 + 0.6 * Math.abs(Math.sin(t * 2.6)); m.dx = Math.sin(t * 32) * 6 * k; m.sy = 1.01; }
    else if (kind === 'hop') { const h = Math.abs(Math.sin(t * 6.3)); m.dy = -26 * h; m.sy = 1 + 0.035 * h - 0.04 * Math.pow(1 - h, 6); m.sx = 2 - m.sy; }
    else if (kind === 'droop') { m.dy = 6 + Math.sin(t * 1.3) * 4; m.rot = Math.sin(t * 0.9) * 0.035; m.sy = 0.985; }
    else if (kind === 'tilt') { m.rot = Math.sin(t * 1.4) * 0.055; m.dx = Math.sin(t * 1.4) * 6; }
    else if (kind === 'tiptoe') { m.dx = Math.sin(t * 2.4) * 20; m.rot = Math.cos(t * 2.4) * 0.035; m.dy = -Math.abs(Math.sin(t * 4.8)) * 6; }
    else if (kind === 'nod') { const n = Math.max(0, Math.sin(t * 5)); m.sy = 1 - 0.03 * n; m.dy = 4 * n; }
    else if (kind === 'run') { m.dy = -Math.abs(Math.sin(t * 13)) * 16; m.rot = -0.05 + Math.sin(t * 13) * 0.02; m.dx = Math.sin(t * 1.6) * 12; }
    return m;
  }

  function character(ctx, t) {
    const i = segAt(t), s = segments[i];
    const e = ENV[Math.floor(t * S.FPS)] || 0;
    const a = t - s.t;
    const seq = anim[s.pose];
    let hero;
    if (seq) {
      // drawn sequence: frame from the time since this pose appeared, looping; no mouth swap (the drawings talk)
      const img = seq.frames[Math.floor(Math.max(0, a) * seq.fps) % seq.frames.length];
      hero = { c: img, x0: 0, y0: 0, w: img.width, h: img.height };
    } else {
      let name = s.pose;
      if (e < 0.15 && pose[name + '-closed']) name += '-closed'; // mouth flap: closed twin in the quiet gaps between words
      hero = pose[name] || pose.base;
    }
    if (!hero) return;
    // entrance on every pose change: a small hop (0-0.28 s) then a squash on landing (0.28-0.5 s)
    const on = a > -0.05;
    const jump = on && a < 0.28 ? Math.sin(Math.PI * Math.max(0, a) / 0.28) : 0;
    const land = on && a >= 0.28 && a < 0.5 ? Math.sin(Math.PI * (a - 0.28) / 0.22) : 0;
    const breath = Math.sin(t * 2.6);
    const m = motion(MOTION[s.pose], t, a);
    if (seq) {
      const f = SEQ_MOTION[MOTION[s.pose]] || 0;
      m.dx *= f; m.dy *= f; m.rot *= f; m.sx = 1 + (m.sx - 1) * f; m.sy = 1 + (m.sy - 1) * f;
    }
    const Hh = 640, Ww = (hero.w / hero.h) * Hh;
    const sy = (1 + 0.012 * breath + 0.04 * e + 0.05 * jump - 0.09 * land) * m.sy;
    const sx = (1 - 0.006 * breath - 0.02 * e - 0.03 * jump + 0.07 * land) * m.sx;
    ctx.save();
    ctx.translate((s.side === 'left' ? 290 : W - 290) + m.dx, H - 60);
    // the floor shadow stays on the floor and shrinks while he is in the air
    const air = 42 * jump + 18 * e - m.dy;
    ctx.fillStyle = 'rgba(46,42,74,0.12)'; ctx.beginPath(); ctx.ellipse(0, 4, Ww * 0.35 * (1 - Math.min(0.4, air / 160)), 16, 0, 0, Math.PI * 2); ctx.fill();
    ctx.translate(0, -air + Math.sin(t * 2.2) * 4);
    ctx.rotate(Math.sin(t * 1.7) * 0.02 + m.rot);
    ctx.scale(sx, sy);
    ctx.drawImage(hero.c, hero.x0, hero.y0, hero.w, hero.h, -Ww / 2, -Hh, Ww, Hh);
    ctx.restore();
  }

  Studio.film({
    async init() {
      const names = new Set([...segments.map((s) => s.pose), 'base', ...(globalThis.SCENE.closed || []).map((n) => n + '-closed')]);
      for (const n of names) { try { pose[n] = keyOut(await Studio.loadImage(`assets/poses/${n}.png`)); } catch (e) { console.error(String(e)); } }
      // drawn sequences for the poses this clip uses (index.json missing = no animated poses, stills only)
      const index = (await Studio.loadJSON('assets/poses/anim/index.json')) || {};
      for (const n of new Set(segments.map((s) => s.pose))) {
        const info = index[n];
        if (!info || !info.frames) continue;
        try {
          const frames = await Promise.all(Array.from({ length: info.frames }, (_, k) =>
            Studio.loadImage(`assets/poses/anim/${n}/${n}-f${String(k + 1).padStart(2, '0')}.webp`)));
          anim[n] = { frames, fps: info.fps || 24 };
        } catch (e) { console.error('anim fallback to still: ' + n + ' ' + String(e)); }
      }
      // the drawing hand + the hand-lettering font for the board (missing files = vector marker / system font)
      try { await Studio.loadFont('Mali', 'assets/fonts/Mali-SemiBold.ttf', 600); } catch (e) { console.error(String(e)); }
      try { // น้องหมอ's own hand (lab-coat sleeve + mint cuff): 4 drawn grips (slanted, slanted-tight, upright, low/flat) mixed
        // on pen lifts, each with a subtle extra angle; marker nib/cap tinted to the stroke colour. tip = nib point in the PNG.
        const L = (f) => Studio.loadImage('assets/' + f).catch(() => null);
        const HV = [
          { f: 'hand-1', tipX: 6.9, tipY: 160.4, len: 248.5 }, { f: 'hand-2', tipX: 6.5, tipY: 158.8, len: 248.0 },
          { f: 'hand-3', tipX: 6.7, tipY: 235.8, len: 265.3 }, { f: 'hand-4', tipX: 6.5, tipY: 119.2, len: 256.1 },
        ];
        const imgs = await Promise.all(HV.map(async (h) => ({ ...h, img: await L(h.f + '.png'), tint: await L(h.f + '-tint.png'), shadow: await L(h.f + '-shadow.png') })));
        const ok = imgs.filter((h) => h.img);
        if (ok.length) {
          const MIX = [['hand-1', 0], ['hand-3', 0.03], ['hand-2', 0.045], ['hand-4', 0], ['hand-1', -0.04], ['hand-3', -0.03]], variants = [];
          MIX.forEach(([f, r], i) => { const h = ok.find((x) => x.f === f) || ok[i % ok.length]; variants.push({ id: h.f + ':' + i, img: h.img, tint: h.tint, shadow: h.shadow, tipX: h.tipX, tipY: h.tipY, s: HV_SCALE * 248.5 / h.len, rot: r + HV_TILT }); });
          globalThis.SKETCH && globalThis.SKETCH_CORE.setHand({ variants });
        } else { const hand = await Studio.loadImage('assets/hand.png'); globalThis.SKETCH && globalThis.SKETCH_CORE.setHand({ img: hand, tipX: 6.9, tipY: 160.4, s: 0.66 }); }
      } catch (e) { console.error(String(e)); }
      for (const s of segments) if (s.image && !photo[s.image]) { try { photo[s.image] = await Studio.loadImage(`clip/${s.image}`); } catch (e) { console.error(String(e)); } }
    },
    draw(ctx, t) {
      paper(ctx);
      title(ctx, t);
      board(ctx, t);
      character(ctx, t);
      subtitle(ctx, t);
      hook(ctx, t);
    },
    post: { paper: 0.35, vignette: 0.15, grain: 0.03 },
  });
})();
