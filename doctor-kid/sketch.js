// sketch.js (2026-10-31): the hand-drawn whiteboard engine behind น้องหมอ's paper board.
// Every board is built once per line as a list of pen "ops" (strokes, scribble fills, hand-lettered text, photos),
// then played back like a person drawing: one pen, strokes in order, slower at corners, tapered pressure, a small
// wobble from low-frequency noise (never uniform jitter), ellipses that overshoot and don't close, marker fills that
// spill over the line, Thai lettered cluster by cluster, a hand holding the marker that follows the tip, and a 10 fps
// line boil once it is drawn. Pure function of (line, seconds since the line started): any frame renders alone.
// Loaded by index.html before film.js; film.js calls SKETCH.board(ctx, seg, index, a, img, t).
(function () {
  const clamp = (v, a = 0, b = 1) => Math.max(a, Math.min(b, v));
  const lerp = (a, b, k) => a + (b - a) * k;
  const INK = '#2A2740';
  const HANDFONT = "'Mali', 'Itim', 'Leelawadee UI', sans-serif";
  const hfont = (size, w = 600) => `${w} ${Math.round(size)}px ${HANDFONT}`;
  const PALETTES = [
    ['#2F7FD8', '#F08A24', '#E5484D', '#2FA36B'], ['#2FA36B', '#8E4EC6', '#F2B620', '#E5484D'], ['#E5484D', '#2F7FD8', '#F2B620', '#8E4EC6'],
    ['#8E4EC6', '#2FA36B', '#F08A24', '#2F7FD8'], ['#0FA3B1', '#E5484D', '#F2B620', '#8E4EC6'], ['#F08A24', '#2F7FD8', '#2FA36B', '#E5484D'],
  ];
  const SKIN = '#F6C9A0', RED = '#E5484D', GREEN = '#2FA36B', YEL = '#F2B620', BLUE = '#2F7FD8', GREY = '#9AA0AC', PINK = '#F28CA0', BROWN = '#A0673A';

  // ---------- randomness: seeded, smooth ----------
  function rng(seed) { let s = (seed >>> 0) || 1; return () => { s = (s + 0x6D2B79F5) | 0; let t = s; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }
  function h1(i, s) { let h = Math.imul((i | 0) ^ Math.imul(s | 0, 0x9E3779B1), 0x85EBCA6B); h ^= h >>> 13; h = Math.imul(h, 0xC2B2AE35); h ^= h >>> 16; return (h >>> 0) / 4294967296; }
  function noise(x, s) { const i = Math.floor(x), f = x - i, u = f * f * (3 - 2 * f); return lerp(h1(i, s), h1(i + 1, s), u) * 2 - 1; }
  const fbm = (x, s) => noise(x, s) * 0.72 + noise(x * 2.7, s + 7) * 0.28;
  function strHash(str) { let h = 2166136261; for (const ch of String(str)) { h ^= ch.codePointAt(0); h = Math.imul(h, 16777619); } return h >>> 0; }

  // ---------- geometry ----------
  function resample(pts, step) {
    const out = [pts[0]]; let carry = 0;
    for (let i = 1; i < pts.length; i++) {
      const [x0, y0] = pts[i - 1], [x1, y1] = pts[i]; const d = Math.hypot(x1 - x0, y1 - y0); if (d < 1e-6) continue;
      let pos = step - carry;
      while (pos <= d) { out.push([x0 + ((x1 - x0) * pos) / d, y0 + ((y1 - y0) * pos) / d]); pos += step; }
      carry = d - (pos - step);
    }
    const a = pts[pts.length - 1], b = out[out.length - 1];
    if (Math.hypot(a[0] - b[0], a[1] - b[1]) > step * 0.3) out.push(a);
    return out;
  }
  // Catmull-Rom through points (a smooth hand curve)
  function spline(P, closed = false, per = 10) {
    if (P.length < 3) return P;
    const out = [], n = P.length, g = (i) => P[closed ? (i + n) % n : clamp(i, 0, n - 1)];
    const last = closed ? n : n - 1;
    for (let i = 0; i < last; i++) {
      const p0 = g(i - 1), p1 = g(i), p2 = g(i + 1), p3 = g(i + 2);
      for (let j = 0; j < per; j++) {
        const t = j / per, t2 = t * t, t3 = t2 * t;
        out.push([0, 1].map((k) => 0.5 * (2 * p1[k] + (-p0[k] + p2[k]) * t + (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * t2 + (-p0[k] + 3 * p1[k] - 3 * p2[k] + p3[k]) * t3)));
      }
    }
    out.push(closed ? P[0] : P[n - 1]);
    return out;
  }
  const ellPts = (cx, cy, rx, ry, a0 = 0, sweep = Math.PI * 2, n = 48) => Array.from({ length: n + 1 }, (_, i) => { const q = a0 + (sweep * i) / n; return [cx + Math.cos(q) * rx, cy + Math.sin(q) * ry]; });
  const centroid = (P) => { let x = 0, y = 0; for (const p of P) { x += p[0]; y += p[1]; } return [x / P.length, y / P.length]; };

  // ---------- ops: stroke ----------
  function buildStroke(raw, o, sd) {
    let pts = resample(raw, 4);
    if (pts.length < 2) pts = [raw[0], [raw[0][0] + 0.6, raw[0][1] + 0.6]];
    const n = pts.length, s = [0];
    for (let i = 1; i < n; i++) s.push(s[i - 1] + Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]));
    const L = s[n - 1] || 1, nx = [], ny = [], curv = [];
    for (let i = 0; i < n; i++) {
      const a = pts[Math.max(0, i - 2)], b = pts[Math.min(n - 1, i + 2)]; const tx = b[0] - a[0], ty = b[1] - a[1], l = Math.hypot(tx, ty) || 1;
      nx.push(-ty / l); ny.push(tx / l);
      if (i < 2 || i > n - 3) { curv.push(0); continue; }
      const p = pts[i - 2], q = pts[i], r = pts[i + 2];
      let d = Math.abs(Math.atan2(r[1] - q[1], r[0] - q[0]) - Math.atan2(q[1] - p[1], q[0] - p[0])); if (d > Math.PI) d = 2 * Math.PI - d; curv.push(d);
    }
    const amp = o.rough ?? 1.8, bow = (h1(1, sd) - 0.5) * Math.min(L * 0.04, 14) * (o.bow ?? 1), w = o.w ?? 6.5, hook = (h1(2, sd) - 0.5) * 5 * (L > 30 ? 1 : 0);
    const X = [], Y = [], Wd = [];
    for (let i = 0; i < n; i++) {
      const u = s[i] / L, lf = Math.min(1, L / 400), hk = s[i] < 10 ? hook * Math.pow(1 - s[i] / 10, 2) : 0;
      const off = amp * (1 + 0.5 * lf) * fbm(s[i] / 75 + (sd % 97) * 0.37, sd) + amp * 1.4 * lf * (noise(s[i] / 260 + (sd % 13), sd + 9) - 0.5) * 2 + bow * Math.sin(Math.PI * u) + hk;
      X.push(pts[i][0] + nx[i] * off); Y.push(pts[i][1] + ny[i] * off);
      const head = clamp(s[i] / Math.min(14, L * 0.3)), tail = clamp((L - s[i]) / Math.min(24, L * 0.35));
      Wd.push(w * (0.4 + 0.6 * Math.pow(head, 0.6)) * (0.28 + 0.72 * Math.pow(tail, 0.7)) * (0.8 + 0.2 * noise(s[i] / 110, sd + 3)));
    }
    const C = [0];
    for (let i = 1; i < n; i++) C.push(C[i - 1] + (s[i] - s[i - 1]) * (1 + 3.2 * clamp(curv[i] / 0.55)));
    return { type: 's', X, Y, nx, ny, s, Wd, C, n, color: o.c || INK, alpha: o.a ?? 0.94, sd, dur: o.dur ?? ((C[n - 1] < 60 ? 0.05 : 0.1) + (Math.min(C[n - 1], 300) + Math.max(0, C[n - 1] - 300) * 0.5) / ((o.speed || 1500) * 0.75)), /* long strokes: the hand speeds up after the first 300 px, like a real marker */ gap: o.gap,
      start: [X[0], Y[0]], end: [X[n - 1], Y[n - 1]] };
  }
  function strokeAt(op, k, boil) {
    const { X, Y, nx, ny, Wd, C, n } = op;
    let m = n - 1, f = 0;
    if (k < 1) {
      const kk = 0.3 * k + 0.7 * (0.5 - 0.5 * Math.cos(Math.PI * k)), tgt = kk * C[n - 1];
      let lo = 0, hi = n - 1; while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (C[mid] <= tgt) lo = mid; else hi = mid; }
      m = lo; f = C[hi] > C[lo] ? clamp((tgt - C[lo]) / (C[hi] - C[lo])) : 0;
    }
    const bp = boil * 5.31 + (op.sd % 89);
    const P = [];
    for (let i = 0; i <= m; i++) { const b = 0.85 * noise(op.s[i] / 40 + bp, op.sd + 11); P.push([X[i] + nx[i] * b, Y[i] + ny[i] * b, Wd[i], nx[i], ny[i]]); }
    if (k < 1 && m < n - 1) { const a = P[P.length - 1]; P.push([lerp(a[0], X[m + 1], f), lerp(a[1], Y[m + 1], f), Math.max(Wd[m], Wd[m + 1]), nx[m], ny[m]]); }
    return P;
  }
  function drawStroke(ctx, op, k, boil) {
    if (k <= 0) return null;
    const P = strokeAt(op, k, boil);
    if (k < 1) { const live = P[P.length - 1]; const full = op.Wd[Math.floor(op.n / 2)]; live[2] = Math.max(live[2], full * 0.9); }
    ctx.globalAlpha = op.alpha; ctx.fillStyle = op.color;
    ctx.beginPath();
    for (let i = 0; i < P.length; i++) { const [x, y, w, a, b] = P[i]; i ? ctx.lineTo(x + (a * w) / 2, y + (b * w) / 2) : ctx.moveTo(x + (a * w) / 2, y + (b * w) / 2); }
    for (let i = P.length - 1; i >= 0; i--) { const [x, y, w, a, b] = P[i]; ctx.lineTo(x - (a * w) / 2, y - (b * w) / 2); }
    ctx.closePath(); ctx.fill();
    for (const j of [0, P.length - 1]) { const [x, y, w] = P[j]; ctx.beginPath(); ctx.arc(x, y, w / 2, 0, Math.PI * 2); ctx.fill(); }
    const t = P[P.length - 1]; return [t[0], t[1]];
  }

  // ---------- ops: scribble fill (marker colouring that spills a little) ----------
  function buildFill(poly, o, sd) {
    const r = rng(sd), ang = o.ang ?? -0.7 + (r() - 0.5) * 0.6, ca = Math.cos(ang), sa = Math.sin(ang);
    const UV = poly.map(([x, y]) => [x * ca + y * sa, -x * sa + y * ca]);
    let vmin = Infinity, vmax = -Infinity; for (const p of UV) { vmin = Math.min(vmin, p[1]); vmax = Math.max(vmax, p[1]); }
    const span = vmax - vmin, gap = o.gap ?? clamp(span / 9, 7, 13), lw = o.lw ?? gap * 1.55, Z = [];
    let dir = 1;
    for (let v = vmin + gap * 0.45; v < vmax - gap * 0.2; v += gap) {
      const xs = [];
      for (let i = 0; i < UV.length; i++) { const [u1, v1] = UV[i], [u2, v2] = UV[(i + 1) % UV.length]; if ((v1 <= v && v2 > v) || (v2 <= v && v1 > v)) xs.push(u1 + ((v - v1) / (v2 - v1)) * (u2 - u1)); }
      if (xs.length < 2) continue;
      const a = Math.min(...xs) + (r() - 0.35) * 9, b = Math.max(...xs) - (r() - 0.35) * 9, vv = v + (r() - 0.5) * gap * 0.35;
      if (dir > 0) Z.push([a, vv], [b, vv + gap * 0.45]); else Z.push([b, vv], [a, vv + gap * 0.45]);
      dir = -dir;
    }
    const pts = Z.map(([u, v]) => [u * ca - v * sa, u * sa + v * ca]);
    const cum = [0]; for (let i = 1; i < pts.length; i++) cum.push(cum[i - 1] + Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]));
    const [cx, cy] = centroid(poly); let rad = 0; for (const p of poly) rad = Math.max(rad, Math.hypot(p[0] - cx, p[1] - cy));
    const grow = 1 + 7 / Math.max(20, rad);
    const clip = poly.map(([x, y]) => [cx + (x - cx) * grow, cy + (y - cy) * grow]);
    return { type: 'f', pts, cum, clip, poly, lw, color: o.c, alpha: o.a ?? 0.5, wash: o.wash ?? 0.16, sd, gap: o.gapT ?? 0.06,
      dur: o.dur ?? ((cum[cum.length - 1] || 0) < 400 ? 0.08 + (cum[cum.length - 1] || 0) / 2500 : clamp(0.22 + (cum[cum.length - 1] || 0) / 9000, 0.25, 0.6)), start: pts[0] || [cx, cy], end: pts[pts.length - 1] || [cx, cy] };
  }
  function drawFill(ctx, op, k) {
    if (k <= 0 || op.pts.length < 2) return null;
    const total = op.cum[op.cum.length - 1], tgt = k * total;
    ctx.save();
    ctx.beginPath(); op.clip.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y))); ctx.closePath(); ctx.clip();
    ctx.globalCompositeOperation = 'multiply';
    if (op.wash) { ctx.globalAlpha = op.wash * clamp(k * 1.5); ctx.fillStyle = op.color; ctx.beginPath(); op.poly.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y))); ctx.closePath(); ctx.fill(); }
    ctx.strokeStyle = op.color; ctx.lineWidth = op.lw; ctx.lineCap = 'round'; ctx.lineJoin = 'round'; ctx.globalAlpha = op.alpha;
    let tip = op.pts[0], i = 1;
    while (i < op.pts.length && op.cum[i - 1] < tgt) {
      ctx.beginPath(); ctx.moveTo(op.pts[i - 1][0], op.pts[i - 1][1]);
      const stop = Math.min(op.pts.length, i + 4);
      for (; i < stop; i++) {
        if (op.cum[i] <= tgt) { ctx.lineTo(op.pts[i][0], op.pts[i][1]); tip = op.pts[i]; }
        else { const f = (tgt - op.cum[i - 1]) / (op.cum[i] - op.cum[i - 1]); tip = [lerp(op.pts[i - 1][0], op.pts[i][0], f), lerp(op.pts[i - 1][1], op.pts[i][1], f)]; ctx.lineTo(tip[0], tip[1]); i = op.pts.length; break; }
      }
      ctx.stroke();
      if (i < op.pts.length) i -= 0; // next chunk starts where this one ended (chunks overlap a hair: darker joins like a real marker)
    }
    ctx.restore();
    return tip;
  }

  // ---------- ops: hand-lettered text ----------
  let mctx = null;
  const measure = (text, size, w) => { mctx = mctx || document.createElement('canvas').getContext('2d'); mctx.font = hfont(size, w); return mctx.measureText(text).width; };
  const GRAPH = typeof Intl !== 'undefined' && Intl.Segmenter ? new Intl.Segmenter('th', { granularity: 'grapheme' }) : null;
  const WORDS = typeof Intl !== 'undefined' && Intl.Segmenter ? new Intl.Segmenter('th', { granularity: 'word' }) : null;
  const graphemes = (s) => (GRAPH ? [...GRAPH.segment(s)].map((x) => x.segment) : [...s]);
  // fit into maxW: shrink a little, else two rows split at the word boundary nearest the middle, then shrink again
  function fitText(text, maxW, size, min = 22, maxRows = 2, w = 600) {
    text = String(text ?? '').trim();
    let z = size; const floor = maxRows < 2 ? min : Math.max(min, size * 0.74);
    while (z > floor && measure(text, z, w) > maxW) z -= 2;
    if (measure(text, z, w) <= maxW || maxRows < 2) { while (z > 14 && measure(text, z, w) > maxW) z -= 2; return { rows: [text], size: z }; }
    const cuts = []; let pos = 0;
    if (/\s/.test(text)) [...text].forEach((c, i) => { if (c === ' ') cuts.push(i); });
    else if (WORDS) for (const x of WORDS.segment(text)) { if (x.index > 0) cuts.push(x.index); }
    else for (pos = 1; pos < text.length; pos++) cuts.push(pos);
    if (!cuts.length) { while (z > 14 && measure(text, z, w) > maxW) z -= 2; return { rows: [text], size: z }; }
    const cut = cuts.reduce((a, b) => (Math.abs(b - text.length / 2) < Math.abs(a - text.length / 2) ? b : a));
    const rows = [text.slice(0, cut).trim(), text.slice(cut).trim()];
    z = size; while (z > 14 && Math.max(...rows.map((r) => measure(r, z, w))) > maxW) z -= 2;
    return { rows, size: z };
  }
  function buildText(text, x, y, o, sd, m) {
    const { rows, size } = fitText(text, o.maxW ?? 600, o.size ?? 48, o.min ?? 22, o.rows ?? 2, o.weight ?? 600);
    const r = rng(sd), lh = size * 1.22, align = o.align || 'center', cl = [];
    let t = 0;
    rows.forEach((row, ri) => {
      const wRow = measure(row, size, o.weight ?? 600), x0 = align === 'center' ? x - wRow / 2 : align === 'right' ? x - wRow : x;
      const yb = y + (ri - (rows.length - 1) / 2) * lh + size * 0.36;
      let acc = '';
      for (const g of graphemes(row)) {
        const gx = x0 + measure(acc, size, o.weight ?? 600); acc += g;
        const gw = measure(acc, size, o.weight ?? 600) + x0 - gx;
        if (g.trim()) { cl.push({ g, x: gx, w: gw, y: yb + (r() - 0.5) * size * 0.05, rot: (r() - 0.5) * 0.06, t0: t, sc: 1 + (r() - 0.5) * 0.05 }); t += (o.per ?? 0.065) * (0.7 + r() * 0.6); }
        else t += 0.07;
      }
      t += 0.1;
    });
    const tp = (p) => [m[0] * p[0] + m[2] * p[1] + m[4], m[1] * p[0] + m[3] * p[1] + m[5]];
    const first = cl[0] || { x, y, w: 0 }, last = cl[cl.length - 1] || first;
    return { type: 't', cl, size, color: o.c || INK, weight: o.weight ?? 600, m: m.slice(), sd, dur: o.dur ?? Math.max(0.15, t), per: t, gap: o.gap,
      start: tp([first.x, first.y - size * 0.3]), end: tp([last.x + last.w, last.y - size * 0.3]), bbox: [x, y, rows, size] };
  }
  function drawText(ctx, op, k) {
    if (k <= 0) return null;
    const T = k * op.per; let tip = null;
    ctx.save(); ctx.transform(...op.m);
    ctx.font = hfont(op.size, op.weight); ctx.fillStyle = op.color; ctx.textBaseline = 'alphabetic'; ctx.globalAlpha = 0.95;
    for (let j = 0; j < op.cl.length; j++) {
      const c = op.cl[j], nx = op.cl[j + 1]; if (T < c.t0) break;
      const dt = (nx ? nx.t0 : op.per) - c.t0, f = clamp((T - c.t0) / Math.max(0.01, Math.min(dt, 0.06)));
      ctx.save();
      if (f < 1) { ctx.beginPath(); ctx.rect(c.x - op.size * 0.2, c.y - op.size * 1.3, (c.w + op.size * 0.2) * f + op.size * 0.2, op.size * 1.9); ctx.clip(); }
      ctx.translate(c.x, c.y); ctx.rotate(c.rot); ctx.scale(c.sc, c.sc); ctx.fillText(c.g, 0, 0);
      ctx.restore();
      if (f < 1 || !nx || T < nx.t0) tip = [c.x + c.w * f, c.y - op.size * (0.3 + 0.25 * Math.sin(f * Math.PI * 2))];
    }
    ctx.restore();
    if (!tip) return null;
    const m = op.m; return [m[0] * tip[0] + m[2] * tip[1] + m[4], m[1] * tip[0] + m[3] * tip[1] + m[5]];
  }

  // ---------- the builder: shapes in local space -> ops on the board ----------
  class Builder {
    constructor(sd, pal) { this.ops = []; this.m = [1, 0, 0, 1, 0, 0]; this.st = []; this.sd = sd; this.n = 0; this.r = rng(sd); this.pal = pal; }
    rnd(a = 0, b = 1) { return a + this.r() * (b - a); }
    pick(arr) { return arr[Math.floor(this.r() * arr.length) % arr.length]; }
    nsd() { this.n++; return (this.sd * 31 + this.n * 7919) >>> 0; }
    tp(x, y) { const m = this.m; return [m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]]; }
    scl() { const m = this.m; return Math.sqrt(Math.abs(m[0] * m[3] - m[1] * m[2])); }
    push(tx = 0, ty = 0, s = 1, rot = 0) {
      this.st.push(this.m); const m = this.m, c = Math.cos(rot) * s, si = Math.sin(rot) * s;
      this.m = [m[0] * c + m[2] * si, m[1] * c + m[3] * si, -m[0] * si + m[2] * c, -m[1] * si + m[3] * c, m[0] * tx + m[2] * ty + m[4], m[1] * tx + m[3] * ty + m[5]];
      return this;
    }
    pop() { this.m = this.st.pop() || [1, 0, 0, 1, 0, 0]; return this; }
    at(x, y, s, rot, fn) { this.push(x, y, s, rot); try { fn(); } finally { this.pop(); } return this; }
    W(o) { const sc = this.scl(); return clamp((o.w ?? 6.5) * Math.pow(sc, 0.45), 2.6, 12); }
    stroke(pts, o = {}) {
      if (!pts || pts.length < 1) return this;
      const P = pts.map((p) => this.tp(p[0], p[1])), sc = this.scl();
      const op = buildStroke(P, { ...o, w: this.W(o), rough: (o.rough ?? 1.7) * clamp(Math.sqrt(sc), 0.6, 1.3) }, this.nsd()); this.ops.push(op);
      if (o.dbl) { const q = buildStroke(P.map(([x, y]) => [x + this.rnd(-2.5, 2.5), y + this.rnd(-2.5, 2.5)]), { ...o, w: this.W(o) * 0.55, a: 0.7, rough: 2.6 }, this.nsd()); q.dur *= 0.55; q.gap = 0.02; q.opt = true; this.ops.push(q); }
      return this;
    }
    fillPts(pts, c, o = {}) { if (!c) return this; this.ops.push(buildFill(pts.map((p) => this.tp(p[0], p[1])), { ...o, c, gap: o.gap ? o.gap * this.scl() : undefined }, this.nsd())); return this; }
    line(x1, y1, x2, y2, o = {}) { return this.stroke([[x1, y1], [x2, y2]], o); }
    poly(pts, o = {}) { return this.stroke(pts, o); }
    curve(pts, o = {}) { return this.stroke(spline(pts, false, 12), o); }
    // a closed outline drawn like a person: start anywhere, go round, overshoot past the start
    loop(pts, o = {}) {
      const n = pts.length, s0 = Math.floor(this.r() * n), P = [];
      const over = o.over ?? this.rnd(0.06, 0.16);
      for (let i = 0; i <= n * (1 + over); i++) P.push(pts[(s0 + i) % n]);
      const smooth = o.smooth === false ? P : P;
      this.stroke(smooth, o); if (o.f) this.fillPts(pts, o.f, o);
      return this;
    }
    blob(pts, o = {}) { return this.loop(spline(pts, true, 8), o); }
    ell(cx, cy, rx, ry, o = {}) {
      const a0 = this.rnd(0, Math.PI * 2), sweep = Math.PI * 2 * (1 + (o.over ?? this.rnd(0.05, 0.13))), drift = this.rnd(-0.06, 0.06), n = Math.max(24, Math.round((rx + ry) / 4));
      const P = Array.from({ length: n + 1 }, (_, i) => { const u = i / n, q = a0 + sweep * u, k = 1 + drift * u; return [cx + Math.cos(q) * rx * k, cy + Math.sin(q) * ry * k]; });
      this.stroke(P, o); if (o.f) this.fillPts(ellPts(cx, cy, rx, ry, 0, Math.PI * 2, 40), o.f, o);
      return this;
    }
    circ(cx, cy, r, o = {}) { return this.ell(cx, cy, r, r * this.rnd(0.95, 1.03), o); }
    // a box: one continuous stroke with soft corners and an overshoot, or two strokes, or four lines that cross at the corners
    rect(cx, cy, w, h, o = {}) {
      const x0 = cx - w / 2, y0 = cy - h / 2, x1 = cx + w / 2, y1 = cy + h / 2, rr = Math.min(o.r ?? 10, w / 3, h / 3);
      const style = o.style ?? this.pick(['loop', 'loop', 'two', 'cross']);
      if (style === 'cross') {
        const e = () => this.rnd(4, 11);
        this.line(x0 - e(), y0, x1 + e(), y0, o).line(x1, y0 - e(), x1, y1 + e(), o).line(x1 + e(), y1, x0 - e(), y1, o).line(x0, y1 + e(), x0, y0 - e(), o);
      } else {
        const corner = (x, y, ax, ay, bx, by) => [[x + ax * rr, y + ay * rr], [x + (ax + bx) * rr * 0.3, y + (ay + by) * rr * 0.3], [x + bx * rr, y + by * rr]];
        const P = [...corner(x0, y0, 0, 1, 1, 0), ...corner(x1, y0, -1, 0, 0, 1), ...corner(x1, y1, 0, -1, -1, 0), ...corner(x0, y1, 1, 0, 0, -1)];
        if (style === 'two') { this.stroke(resample([...P.slice(0, 7)], 6), o); this.stroke(resample([...P.slice(6), P[0], P[1]], 6), o); }
        else { const Q = resample([...P, P[0]], 6), k = Math.floor(this.rnd(0, Q.length)); this.stroke([...Q.slice(k), ...Q.slice(1, k + Math.max(3, Math.round(Q.length * this.rnd(0.03, 0.07))))], o); }
      }
      if (o.f) this.fillPts([[x0, y0], [x1, y0], [x1, y1], [x0, y1]], o.f, o);
      return this;
    }
    arrow(x1, y1, x2, y2, o = {}) {
      const bend = o.bend ?? this.rnd(-0.25, 0.25), mx = (x1 + x2) / 2 - (y2 - y1) * bend, my = (y1 + y2) / 2 + (x2 - x1) * bend;
      const P = Array.from({ length: 17 }, (_, i) => { const t = i / 16; return [(1 - t) ** 2 * x1 + 2 * (1 - t) * t * mx + t * t * x2, (1 - t) ** 2 * y1 + 2 * (1 - t) * t * my + t * t * y2]; });
      if (o.dash) { for (let i = 0; i < 16; i += 2) this.stroke(P.slice(i, i + 2), { ...o, gap: 0.01 }); }
      else this.stroke(P, o);
      const ang = Math.atan2(y2 - P[14][1], x2 - P[14][0]), hl = o.head ?? 26, sp = this.rnd(0.42, 0.6);
      this.stroke([[x2 - Math.cos(ang - sp) * hl, y2 - Math.sin(ang - sp) * hl], [x2, y2], [x2 - Math.cos(ang + sp) * hl, y2 - Math.sin(ang + sp) * hl]], { ...o, gap: 0.03 });
      return this;
    }
    text(str, x, y, o = {}) { if (str == null || String(str).trim() === '') return this; this.ops.push(buildText(String(str), x, y, o, this.nsd(), this.m)); return this; }
    custom(fn, o = {}) { const m = this.m.slice(); const [sx, sy] = this.tp(o.x ?? 0, o.y ?? 0); this.ops.push({ type: 'c', fn, m, dur: o.dur ?? 0.4, gap: o.gap, start: [sx, sy], end: [sx, sy], pen: o.pen ?? false }); return this; }
    wait(sec) { this.ops.push({ type: 'w', dur: sec, gap: 0 }); return this; }
  }

  // ---------- timing: one pen, ops in order, squeezed to fit the line ----------
  // s6 pacing: slower strokes, real gaps + "thinking" pauses; never faster than 1.15x - optional ops are skipped instead
  const MAX_SPEEDUP = 1.3;
  function schedule(ops, avail) {
    const run = (pauses) => {
      let t = 0.25, prev = null, n = 0;
      for (const op of ops) {
        const d = prev && op.start && prev.end ? Math.hypot(op.start[0] - prev.end[0], op.start[1] - prev.end[1]) : 0;
        const jit = ((ops.indexOf(op) * 7919) % 100) / 100;
        const tiny = op.type !== 'w' && op.dur < 0.12 && d < 80; // small detail strokes right next to the last one (icon parts, fills): drawn in one go
        let gap = op.gap ?? (op.type === 'w' ? 0 : tiny ? 0.05 + jit * 0.03 : 0.1 + d / 2200 + jit * 0.06);
        if (pauses && op.type !== 'w' && !op.opt && !tiny && ++n % 4 === 0) gap += 0.35 + jit * 0.3; // pen lifts, he thinks
        op.t0 = t + gap; t = op.t0 + op.dur; if (op.end) prev = op;
      }
      return t;
    };
    let t = run(true), skipped = 0;
    if (t > avail) t = run(false);
    for (let k = ops.length - 1; k >= 0 && t > avail * MAX_SPEEDUP; k--) if (ops[k].opt) { ops.splice(k, 1); skipped++; t = run(false); } // drop optional strokes one at a time, last first
    // main content is never dropped: past the cap it still finishes (logged as over-cap so the planner picks a lighter layout)
    const f = t > avail ? avail / t : 1;
    for (const op of ops) { op.t0 *= f; op.dur *= f; }
    ops.skipped = skipped; ops.speed = 1 / f;
    return t * f;
  }

  // ---------- the hand ----------
  // HAND: { variants: [{ img, tint?, shadow?, tipX, tipY, s, rot? }] }  (legacy { img, tipX, tipY, s } also accepted)
  let HAND = null;
  function penAt(ops, a, done) {
    let last = null, next = null;
    for (const op of ops) { if (!op.start) continue; if (a >= op.t0 && a < op.t0 + op.dur) return { op, live: true }; if (op.t0 + op.dur <= a) last = op; else if (!next) next = op; }
    return { last, next, live: false };
  }
  const tintCache = new Map();
  function tinted(v, color) { // marker nib + cap recoloured to the current stroke colour (shading kept via multiply)
    if (!v.tint || !color || color === INK) return null;
    const key = v.id + '|' + color; if (tintCache.has(key)) return tintCache.get(key);
    let c = null;
    try {
      c = document.createElement('canvas'); c.width = v.tint.width; c.height = v.tint.height; const g = c.getContext('2d');
      g.drawImage(v.tint, 0, 0); g.globalCompositeOperation = 'multiply'; g.fillStyle = color; g.fillRect(0, 0, c.width, c.height);
      g.globalCompositeOperation = 'destination-in'; g.drawImage(v.tint, 0, 0);
    } catch (e) { c = null; }
    tintCache.set(key, c); return c;
  }
  // keep the arm out of the subtitle band: the lower the pen goes on the board, the more the forearm swings up to the right
  // (pivoting on the nib, so the tip never moves). Board y > ~60 starts the swing, full at ~+260.
  const SUB_SWING = 0.5;
  const MIR = () => (globalThis.HAND_MIRROR ? -1 : 1), MSZ = () => (globalThis.HAND_MIRROR ? 0.82 : 1);
  function drawHand(ctx, x, y, lift, a, vi = 0, color = null, hk = 1) {
    const list = HAND ? (HAND.variants || (HAND.img ? [HAND] : [])) : [];
    const v = list.length ? list[((vi % list.length) + list.length) % list.length] : null;
    ctx.save(); ctx.globalAlpha = 1; ctx.globalCompositeOperation = 'source-over';
    const low = clamp((y - 60) / 200), rot = -0.06 + lift * 0.05 + (v && v.rot || 0) + Math.sin(a * 2.3) * 0.012 - SUB_SWING * low * low * (3 - 2 * low);
    if (v && v.img) {
      const s = v.s, w = v.img.width * s, h = v.img.height * s, ox = -v.tipX * s, oy = -v.tipY * s;
      // soft shadow cast by the hand/sleeve silhouette (drifts & fades as the hand lifts)
      if (v.shadow) { ctx.save(); ctx.globalAlpha = 0.2 - lift * 0.07; ctx.translate(x + MIR() * (10 + lift * 26), y + 14 + lift * 34); ctx.scale(hk * MIR() * MSZ(), hk * MSZ()); ctx.rotate(rot); ctx.drawImage(v.shadow, ox, oy, w, h); ctx.restore(); }
      else { ctx.save(); ctx.globalAlpha = 0.13 - lift * 0.05; ctx.fillStyle = '#2A2740'; ctx.translate(x + 120 + lift * 30, y + 150 + lift * 40); ctx.rotate(0.75); ctx.beginPath(); ctx.ellipse(0, 0, 150, 70, 0, 0, Math.PI * 2); ctx.fill(); ctx.restore(); }
      ctx.translate(x, y - lift * 14); ctx.scale(hk * MIR() * MSZ(), hk * MSZ()); ctx.rotate(rot);
      ctx.drawImage(v.img, ox, oy, w, h);
      const tc = tinted(v, color); if (tc) { ctx.globalAlpha = 0.95; ctx.drawImage(tc, ox, oy, w, h); }
    } else { // fallback: a plain marker
      ctx.save(); ctx.globalAlpha = 0.13 - lift * 0.05; ctx.fillStyle = '#2A2740'; ctx.translate(x + 120 + lift * 30, y + 150 + lift * 40); ctx.rotate(0.75); ctx.beginPath(); ctx.ellipse(0, 0, 150, 70, 0, 0, Math.PI * 2); ctx.fill(); ctx.restore();
      ctx.translate(x, y - lift * 14); ctx.rotate(rot + 0.85); ctx.fillStyle = '#26232F'; ctx.beginPath(); ctx.roundRect(8, -16, 240, 32, 10); ctx.fill(); ctx.fillStyle = color || '#4A4757'; ctx.fillRect(40, -16, 14, 32);
      ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(12, -9); ctx.lineTo(12, 9); ctx.closePath(); ctx.fill();
    }
    ctx.restore();
  }
  // which hand variant / marker colour belongs to an op (stable per op, subtle swaps between strokes)
  const opVar = (ops, op) => op ? (h1(ops.indexOf(op) >> 1, 77) * 1000) | 0 : 0;
  const opCol = (op) => op && (op.type === 's' || op.type === 'f' || op.type === 't') ? op.color : null;
  function drawPen(ctx, ops, a, done, tipLive, hk = 1) {
    const exitT = done + 0.05;
    if (a > exitT + 0.45) return;
    let x, y, lift = 0, cur = null;
    const st = penAt(ops, a, done);
    if (st.live && tipLive) { [x, y] = tipLive; cur = st.op; }
    else if (a > exitT) { const p = st.last ? st.last.end : [300, 200], k = U2.easeIn(clamp((a - exitT) / 0.45)); x = lerp(p[0], 700 * MIR(), k); y = lerp(p[1], 700, k); lift = 1; cur = st.last; }
    else if (st.next) {
      const p = st.last ? st.last.end : [520 * MIR(), 520], q = st.next.start, t0 = st.last ? st.last.t0 + st.last.dur : 0, k = clamp((a - t0) / Math.max(0.01, st.next.t0 - t0)), e = 0.5 - 0.5 * Math.cos(Math.PI * k);
      x = lerp(p[0], q[0], e); y = lerp(p[1], q[1], e); lift = Math.sin(Math.PI * k) * (Math.hypot(q[0] - p[0], q[1] - p[1]) > 40 ? 1 : 0.4);
      cur = k < 0.5 ? (st.last || st.next) : st.next; // swap grip mid-air, hidden by the lift
    } else if (st.last) { [x, y] = st.last.end; lift = 0.3; cur = st.last; }
    else return;
    drawHand(ctx, x, y, lift, a, opVar(ops, cur), opCol(cur), hk);
  }
  const U2 = { easeIn: (k) => k * k * k };

  // ---------- play a board ----------
  function play(ctx, B, a, t, opt = {}) {
    const boil = Math.floor(t * 10);
    let tipLive = null;
    ctx.save(); ctx.lineCap = 'round'; ctx.lineJoin = 'round';
    for (const op of B.ops) {
      if (op.type === 'w') continue;
      const k = clamp((a - op.t0) / Math.max(0.001, op.dur));
      if (k <= 0) continue;
      let tip = null;
      ctx.save(); ctx.globalCompositeOperation = op.type === 's' && op.color !== INK ? 'multiply' : 'source-over';
      if (op.type === 's') tip = drawStroke(ctx, op, k, boil);
      else if (op.type === 'f') tip = drawFill(ctx, op, k);
      else if (op.type === 't') tip = drawText(ctx, op, k);
      else if (op.type === 'c') { ctx.transform(...op.m); op.fn(ctx, k, Math.max(0, a - op.t0), boil); }
      ctx.restore();
      if (k < 1 && tip && op.type !== 'c') tipLive = tip;
    }
    ctx.restore();
    if (opt.hand !== false) drawPen(ctx, B.ops, a, B.done, tipLive, opt.handK || 1);
  }

  globalThis.SKETCH_CORE = { clamp, lerp, INK, HANDFONT, hfont, PALETTES, SKIN, RED, GREEN, YEL, BLUE, GREY, PINK, BROWN, rng, h1, noise, fbm, strHash, spline, ellPts, resample, Builder, schedule, play, fitText, measure, setHand: (h) => { HAND = h; } };
})();
// ---------- icons: each drawn in a ±100 box, like a person would sketch it (outline first, then colour) ----------
(function () {
  const K = globalThis.SKETCH_CORE;
  const { RED, GREEN, YEL, BLUE, GREY, PINK, BROWN, SKIN, INK } = K;
  const ORANGE = '#F08A24', PURPLE = '#8E4EC6', TEAL = '#0FA3B1', WHITE = '#FFFFFF', LIGHT = '#DCE9F7';
  const heartPts = (s = 1, dx = 0, dy = 0) => Array.from({ length: 40 }, (_, i) => { const q = (i / 40) * Math.PI * 2; return [dx + 16 * Math.sin(q) ** 3 * 5.6 * s, dy + (-(13 * Math.cos(q) - 5 * Math.cos(2 * q) - 2 * Math.cos(3 * q) - Math.cos(4 * q)) * 5.6 - 8) * s]; });
  const star = (cx, cy, R, r = R * 0.45, n = 5, rot = -Math.PI / 2) => Array.from({ length: n * 2 }, (_, i) => { const q = rot + (i * Math.PI) / n, rr = i % 2 ? r : R; return [cx + Math.cos(q) * rr, cy + Math.sin(q) * rr]; });
  const dropPts = (cx, cy, s) => Array.from({ length: 36 }, (_, i) => { const q = (i / 36) * Math.PI * 2; return [cx + Math.sin(q) * Math.sin(q / 2) ** 1.1 * 62 * s, cy + (-Math.cos(q) * 85 + 18) * s]; });
  const cloudPts = (cx, cy, s) => { const B = [[-70, 20, 32], [-38, -12, 38], [10, -30, 44], [55, -8, 36], [78, 22, 26]]; const P = []; P.push([cx + 95 * s, cy + 45 * s], [cx - 95 * s, cy + 45 * s]); for (const [x, y, r] of B) for (let a = Math.PI * 0.95; a <= Math.PI * 2.05; a += 0.35) P.push([cx + (x + Math.cos(a) * r) * s, cy + (y + Math.sin(a) * r) * s]); return P; };

  // stick figures: angles are from straight down, + turns toward +x
  function fig(B, o = {}) {
    const s = o.s ?? 1, lean = o.lean ?? 0, P = o.pose || {}, col = o.c ?? INK;
    B.push(o.x ?? 0, o.y ?? 0, s, lean);
    const seg = (x, y, a, l) => [x + Math.sin(a) * l, y + Math.cos(a) * l];
    const limb = (x, y, [a1, a2], l1, l2) => { const p = seg(x, y, a1, l1), q = seg(p[0], p[1], a2, l2); B.curve([[x, y], p, q], { w: 6.5, c: col }); return q; };
    B.circ(0, -62, 20, { w: 6, f: o.skin === false ? null : SKIN, c: col });
    const face = o.face ?? 'happy';
    if (face === 'sleep') { B.line(-11, -64, -3, -64, { w: 3.5 }); B.line(4, -64, 12, -64, { w: 3.5 }); }
    else if (face !== 'none') { B.circ(-7, -66, 2.2, { w: 3.5 }); B.circ(7, -66, 2.2, { w: 3.5 }); }
    if (face === 'happy') B.curve([[-8, -55], [0, -50], [8, -55]], { w: 3.5 });
    if (face === 'sad' || face === 'sick') B.curve([[-8, -50], [0, -55], [8, -50]], { w: 3.5 });
    if (face === 'shock') B.circ(0, -52, 4, { w: 3.5 });
    if (face === 'sick') { B.curve([[22, -78], [26, -70], [22, -66], [18, -70], [22, -78]], { w: 3, c: BLUE, f: LIGHT }); }
    B.line(0, -42, 0, 12, { w: 6.5, c: col });
    const hands = [limb(0, -34, P.la || [-0.45, -0.15], 26, 26), limb(0, -34, P.ra || [0.45, 0.15], 26, 26)];
    const feet = [limb(0, 12, P.ll || [-0.22, -0.05], 32, 32), limb(0, 12, P.rl || [0.22, 0.05], 32, 32)];
    if (o.coat) { B.poly([[-3, -40], [-24, 30], [24, 30], [3, -40]], { w: 4, c: '#7A8BA3' }); }
    B.pop();
    return { hands, feet };
  }
  const POSES = {
    stand: {}, wave: { ra: [2.5, 2.9] }, cheer: { la: [-2.5, -2.8], ra: [2.5, 2.8] },
    run: { la: [0.9, 2.1], ra: [-0.9, -0.2], ll: [0.95, 0.15], rl: [-0.6, -1.5] },
    think: { ra: [0.5, 2.75], la: [-0.3, 0.6] }, cough: { ra: [0.9, 2.6], la: [-0.2, 0.1] }, eat: { ra: [0.7, 2.6], la: [0.6, 1.4] },
    point: { ra: [1.6, 1.7] }, walk: { la: [0.4, 0.2], ra: [-0.4, -0.2], ll: [0.35, 0.1], rl: [-0.3, -0.05] },
  };

  const I = {};
  // ----- body & health -----
  I.heart = (B) => { B.loop(heartPts(1.05), { f: RED, w: 7 }); B.curve([[-48, -38], [-30, -55], [-12, -52]], { c: WHITE, w: 7 }); };
  I.lungs = (B) => { B.line(0, -95, 0, -35, { w: 8 }); B.curve([[0, -40], [-18, -22], [-30, -8]], { w: 6 }); B.curve([[0, -40], [18, -22], [30, -8]], { w: 6 }); for (const s of [-1, 1]) B.blob([[s * 12, -60], [s * 55, -70], [s * 88, -10], [s * 90, 60], [s * 60, 88], [s * 18, 75], [s * 14, 10]], { f: PINK }); };
  I.brain = (B) => { const P = []; for (let i = 0; i < 26; i++) { const q = (i / 26) * Math.PI * 2, r = i % 2 ? 1 : 1.1; P.push([Math.cos(q) * 90 * r, Math.sin(q) * 68 * r - 5]); } B.blob(P, { f: '#F7A8C0' }); B.curve([[0, -70], [8, -35], [-6, 0], [6, 35], [0, 60]], { w: 5 }); B.curve([[-70, -20], [-45, -32], [-28, -8]], { w: 4.5 }); B.curve([[30, 10], [52, -6], [72, 12]], { w: 4.5 }); B.curve([[-60, 30], [-38, 22], [-25, 40]], { w: 4.5 }); };
  I.stomach = (B) => { B.line(-20, -100, -22, -70, { w: 7 }); B.blob([[-30, -72], [5, -78], [18, -40], [62, -20], [82, 30], [55, 82], [-15, 88], [-62, 60], [-40, 30], [-2, 22], [-18, -25], [-38, -55]], { f: PINK }); B.line(-55, 66, -78, 95, { w: 7 }); };
  I.kidney = (B) => { B.blob([[-20, -88], [40, -80], [70, -20], [62, 50], [20, 88], [-28, 70], [-30, 28], [2, 4], [-30, -20], [-45, -60]], { f: '#C9575A' }); B.curve([[0, 4], [-40, 20], [-60, 90]], { w: 6, c: '#E6A13A' }); };
  I.liver = (B) => { B.blob([[-95, -30], [-20, -62], [60, -60], [95, -35], [70, 5], [10, 40], [-50, 50], [-90, 20]], { f: '#A0533A' }); B.curve([[-15, -58], [-5, -10], [-25, 40]], { w: 4 }); };
  I.intestine = (B) => { B.rect(0, 0, 170, 170, { r: 50, style: 'loop', f: '#F8C7C7' }); B.curve([[-55, -55], [55, -50], [50, -20], [-50, -15], [-50, 15], [50, 18], [50, 50], [-40, 55]], { w: 9, c: '#D9707E' }); };
  I.bone = (B) => { const P = []; for (const [cx, cy, a0] of [[70, -18, -1.6], [70, 18, -0.2]]) for (let a = a0; a <= a0 + 2.6; a += 0.4) P.push([cx + Math.cos(a) * 22, cy + Math.sin(a) * 22]); const Q = P.concat(P.map(([x, y]) => [-x, -y])); B.blob([[48, 0], ...P.slice(0, 7), [48, 6], ...P.slice(7), [0, 12], ...P.map(([x, y]) => [-x, -y]).slice(0, 7), [-48, -6], ...P.map(([x, y]) => [-x, -y]).slice(7), [0, -12]].slice(0, Q.length), { f: '#F4EEDC' }); };
  I.skull = (B) => { B.blob([[-70, -10], [-55, -75], [0, -95], [55, -75], [70, -10], [45, 35], [40, 70], [-40, 70], [-45, 35]], { f: '#F4EEDC' }); B.circ(-28, -15, 18, { f: INK }); B.circ(28, -15, 18, { f: INK }); B.poly([[0, 12], [-8, 28], [8, 28], [0, 12]], { w: 5 }); for (const x of [-20, 0, 20]) B.line(x, 50, x, 70, { w: 4 }); };
  I.tooth = (B) => { B.blob([[-70, -60], [-35, -85], [0, -70], [35, -85], [70, -60], [62, 0], [45, 85], [18, 85], [5, 30], [-5, 30], [-18, 85], [-45, 85], [-62, 0]], { f: WHITE }); B.curve([[-40, -50], [-20, -60]], { w: 5, c: '#9CC9F0' }); B.poly(star(78, -80, 16, 6, 4), { w: 4, c: YEL }); };
  I.eye = (B) => { B.curve([[-95, 0], [-45, -55], [45, -55], [95, 0]], { w: 7 }); B.curve([[-95, 0], [-45, 52], [45, 52], [95, 0]], { w: 7 }); B.circ(0, 0, 38, { f: BLUE }); B.circ(0, 0, 15, { f: INK }); for (const x of [-50, -20, 15, 48]) B.line(x, -42, x * 1.15, -66, { w: 4.5 }); };
  I.ear = (B) => { B.blob([[-10, -90], [45, -80], [62, -20], [40, 40], [10, 90], [-20, 70], [-10, 30], [-40, -20], [-40, -70]], { f: SKIN }); B.curve([[0, -60], [30, -45], [28, 0], [8, 20], [10, 45]], { w: 5 }); };
  I.nose = (B) => { B.curve([[-10, -90], [0, -20], [30, 40], [5, 55]], { w: 7 }); B.curve([[-35, 45], [-20, 58], [-5, 50]], { w: 6 }); B.curve([[10, 50], [25, 58], [38, 45]], { w: 6 }); };
  I.mouth = (B) => { B.blob([[-85, 0], [-40, -32], [0, -18], [40, -32], [85, 0], [40, 38], [-40, 38]], { f: RED }); B.curve([[-80, 0], [0, 8], [80, 0]], { w: 5 }); };
  I.hand = (B) => { B.rect(0, 30, 110, 100, { r: 30, f: SKIN, style: 'loop' }); for (const [x, h] of [[-38, 70], [-12, 85], [14, 82], [38, 66]]) B.rect(x, -20 - h / 2 + 30, 24, h, { r: 12, f: SKIN, style: 'loop' }); B.rect(-68, 30, 30, 70, { r: 14, f: SKIN, style: 'loop' }); };
  I.foot = (B) => { B.blob([[-30, -40], [30, -50], [45, 20], [30, 90], [-15, 92], [-40, 30]], { f: SKIN }); [[-30, -70, 14], [-5, -82, 12], [17, -80, 11], [36, -70, 10], [50, -56, 9]].forEach(([x, y, r]) => B.circ(x, y, r, { f: SKIN })); };
  I.muscle = (B) => { B.blob([[-90, 60], [-60, 20], [-20, 5], [10, -20], [0, -60], [25, -90], [60, -70], [55, -30], [45, 0], [60, 35], [20, 70], [-40, 80]], { f: SKIN }); B.curve([[-30, 30], [5, 10], [30, 30]], { w: 5 }); };
  I.blood = (B) => { B.loop(dropPts(0, 0, 1), { f: RED }); B.curve([[-30, 30], [-22, 55]], { w: 6, c: WHITE }); };
  I.rbc = (B) => { B.ell(-15, 10, 70, 55, { f: RED }); B.ell(-15, 10, 32, 22, { w: 4, c: '#8E1E22' }); B.ell(55, -45, 38, 30, { f: '#F06A6A' }); };
  I.wbc = (B) => { const P = []; for (let i = 0; i < 18; i++) { const q = (i / 18) * Math.PI * 2; P.push([Math.cos(q) * 82 * (i % 2 ? 0.94 : 1.04), Math.sin(q) * 78 * (i % 2 ? 0.94 : 1.04)]); } B.blob(P, { f: '#E8E1FA' }); B.blob([[-35, -15], [0, -35], [30, -10], [20, 25], [-10, 15], [-35, 25]], { f: PURPLE }); };
  I.bacteria = (B) => { B.at(0, 0, 1, -0.4, () => { B.rect(0, 0, 150, 70, { r: 35, f: GREEN, style: 'loop' }); for (const x of [-40, 0, 40]) B.circ(x, (x / 40) * 8, 7, { f: '#1F7A4E' }); B.curve([[75, 0], [90, -12], [100, 8], [112, -6]], { w: 4.5 }); B.curve([[-75, 5], [-90, 18], [-100, 0], [-112, 14]], { w: 4.5 }); }); };
  I.virus = (B) => { B.circ(0, 0, 58, { f: '#86CF7E' }); for (let j = 0; j < 9; j++) { const q = (j / 9) * Math.PI * 2; B.line(Math.cos(q) * 58, Math.sin(q) * 58, Math.cos(q) * 84, Math.sin(q) * 84, { w: 5.5 }); B.circ(Math.cos(q) * 92, Math.sin(q) * 92, 9, { f: YEL }); } B.circ(-18, -12, 9, { f: '#3F9A49' }); B.circ(18, 14, 11, { f: '#3F9A49' }); };
  I.dna = (B) => { const a = [], b = []; for (let i = 0; i <= 20; i++) { const y = -95 + i * 9.5, x = Math.sin(i * 0.55) * 42; a.push([x, y]); b.push([-x, y]); } B.curve(a, { w: 6.5, c: BLUE }); B.curve(b, { w: 6.5, c: RED }); for (let i = 1; i < 20; i += 2) B.line(a[i][0], a[i][1], b[i][0], b[i][1], { w: 4 }); };
  I.cell = (B) => { B.blob([[-85, -20], [-40, -75], [30, -80], [85, -30], [80, 40], [30, 82], [-40, 75], [-90, 30]], { f: '#D5F0E3' }); B.circ(-5, 0, 30, { f: PURPLE }); B.ell(45, 40, 16, 9, { f: ORANGE }); B.ell(-50, -30, 14, 8, { f: ORANGE }); };
  I.syringe = (B) => B.at(0, 0, 1, -0.7, () => { B.rect(0, 0, 130, 44, { r: 6, f: '#9FD0F5', style: 'cross' }); B.line(65, 0, 108, 0, { w: 7 }); B.line(-65, 0, -100, 0, { w: 7 }); B.line(-100, -22, -100, 22, { w: 7 }); B.line(110, 0, 145, 0, { w: 3.5 }); for (const x of [-30, -5, 20]) B.line(x, -22, x, -8, { w: 4 }); });
  I.pill = (B) => B.at(0, 0, 1, -0.6, () => { B.rect(-42, 0, 84, 70, { r: 34, f: RED, style: 'loop' }); B.rect(42, 0, 84, 70, { r: 34, f: WHITE, style: 'loop' }); B.curve([[-60, -18], [-30, -22]], { w: 6, c: WHITE }); });
  I.tablet = (B) => { B.circ(-25, 10, 55, { f: WHITE }); B.line(-60, 10, 10, 10, { w: 5 }); B.circ(55, -40, 38, { f: '#BFE3FF' }); };
  I.bottle = (B) => { B.rect(0, -72, 70, 30, { r: 5, f: ORANGE, style: 'cross' }); B.rect(0, 20, 110, 150, { r: 16, f: '#F5D9A8', style: 'loop' }); B.rect(0, 25, 80, 60, { r: 6, f: WHITE }); B.line(0, 5, 0, 45, { w: 7, c: RED }); B.line(-20, 25, 20, 25, { w: 7, c: RED }); };
  I.stethoscope = (B) => { B.curve([[-50, -90], [-55, -30], [-10, 20], [40, 0], [50, -60]], { w: 7 }); B.curve([[-10, 20], [-5, 60], [25, 75]], { w: 7 }); B.circ(45, 75, 22, { f: GREY }); B.circ(-50, -92, 8, { f: INK }); B.circ(50, -62, 8, { f: INK }); };
  I.thermometer = (B) => B.at(0, 0, 1, 0.35, () => { B.rect(0, -25, 36, 150, { r: 18, f: WHITE, style: 'loop' }); B.circ(0, 62, 26, { f: RED }); B.line(0, 45, 0, -50, { w: 12, c: RED }); for (let y = -80; y <= 20; y += 20) B.line(10, y, 18, y, { w: 3.5 }); });
  I.bandage = (B) => B.at(0, 0, 1, -0.6, () => { B.rect(0, 0, 200, 70, { r: 30, f: '#F2C8A0', style: 'loop' }); B.rect(0, 0, 66, 54, { r: 8, f: '#FBE6D2', style: 'loop' }); for (const [x, y] of [[-12, -10], [12, -10], [-12, 10], [12, 10]]) B.circ(x, y, 3, { w: 3 }); });
  I.mask = (B) => { B.rect(0, 0, 150, 100, { r: 22, f: '#BFE3FF', style: 'loop' }); for (const y of [-18, 0, 18]) B.curve([[-62, y], [0, y + 4], [62, y]], { w: 4 }); B.curve([[-75, -30], [-100, 0], [-75, 30]], { w: 5 }); B.curve([[75, -30], [100, 0], [75, 30]], { w: 5 }); };
  I.microscope = (B) => { B.rect(0, 85, 150, 20, { r: 6, f: GREY, style: 'cross' }); B.curve([[30, 80], [55, 20], [30, -40]], { w: 10 }); B.at(-5, -30, 1, -0.5, () => B.rect(0, 0, 36, 110, { r: 8, f: BLUE, style: 'loop' })); B.line(-40, 40, 50, 40, { w: 7 }); B.circ(-30, 20, 5, { w: 4 }); };
  I.flask = (B) => { B.poly([[-20, -90], [-20, -30], [-80, 80], [80, 80], [20, -30], [20, -90]], { w: 7 }); B.fillPts([[-46, 20], [46, 20], [80, 80], [-80, 80]], GREEN); B.line(-30, -92, 30, -92, { w: 7 }); B.circ(-10, 45, 8, { w: 4 }); B.circ(15, 0, 6, { w: 4 }); B.circ(5, -40, 5, { w: 4 }); };
  I.tube = (B) => B.at(0, 0, 1, 0.3, () => { B.poly([[-28, -95], [-28, 60]], { w: 7 }); B.curve([[-28, 60], [0, 92], [28, 60]], { w: 7 }); B.poly([[28, 60], [28, -95]], { w: 7 }); B.fillPts([[-28, 0], [28, 0], [28, 60], [0, 90], [-28, 60]], PURPLE); B.line(-40, -95, 40, -95, { w: 7 }); });
  I.atom = (B) => { for (const r of [0, 1.05, -1.05]) B.at(0, 0, 1, r, () => B.ell(0, 0, 95, 34, { w: 5.5, c: BLUE })); B.circ(0, 0, 16, { f: RED }); };
  I.molecule = (B) => { const P = [[-55, 30], [0, -15], [55, 30], [10, -75]]; B.line(...P[0], ...P[1], { w: 7 }); B.line(...P[1], ...P[2], { w: 7 }); B.line(...P[1], ...P[3], { w: 7 }); B.circ(0, -15, 32, { f: RED }); B.circ(-55, 30, 24, { f: WHITE }); B.circ(55, 30, 24, { f: WHITE }); B.circ(10, -75, 22, { f: BLUE }); };
  I.hospital = (B) => { B.rect(0, 15, 170, 150, { r: 4, f: WHITE, style: 'cross' }); B.rect(0, -80, 60, 40, { r: 4, f: WHITE }); B.line(0, -95, 0, -65, { w: 7, c: RED }); B.line(-14, -80, 14, -80, { w: 7, c: RED }); for (const x of [-50, 50]) for (const y of [-25, 25]) B.rect(x, y, 34, 28, { r: 3, f: '#9FD0F5', style: 'loop' }); B.rect(0, 65, 40, 50, { r: 3, f: BROWN, style: 'loop' }); };
  I.ambulance = (B) => { B.poly([[-95, 50], [-95, -40], [30, -40], [30, -10], [75, -10], [95, 20], [95, 50], [-95, 50]], { w: 7 }); B.fillPts([[-95, 50], [-95, -40], [30, -40], [30, -10], [75, -10], [95, 20], [95, 50]], WHITE); B.line(-35, -25, -35, 25, { w: 8, c: RED }); B.line(-60, 0, -10, 0, { w: 8, c: RED }); B.rect(55, 5, 34, 22, { r: 3, f: '#9FD0F5' }); B.rect(-60, -52, 26, 14, { r: 4, f: BLUE }); B.circ(-55, 55, 18, { f: GREY }); B.circ(55, 55, 18, { f: GREY }); };
  I.ecg = (B) => { B.rect(0, 0, 190, 130, { r: 14, f: '#1F2A44', a: 0.6 }); B.poly([[-85, 10], [-40, 10], [-28, -10], [-15, 10], [-2, 10], [10, -50], [24, 48], [36, 10], [85, 10]], { w: 6, c: '#3DDC84' }); };
  I.xray = (B) => { B.rect(0, 0, 150, 190, { r: 10, f: '#33405C' }); for (let j = 0; j < 5; j++) B.curve([[-45, -55 + j * 22], [0, -45 + j * 22], [45, -55 + j * 22]], { w: 5, c: WHITE }); B.line(0, -75, 0, 70, { w: 6, c: WHITE }); };
  // ----- food & drink -----
  I.apple = (B) => { B.blob([[0, -45], [45, -65], [80, -20], [65, 50], [25, 80], [0, 70], [-25, 80], [-65, 50], [-80, -20], [-45, -65]], { f: RED }); B.curve([[0, -45], [5, -75], [12, -95]], { w: 6, c: BROWN }); B.blob([[10, -80], [40, -100], [60, -85], [30, -70]], { f: GREEN }); };
  I.banana = (B) => { B.blob([[-85, -50], [-60, 20], [0, 60], [70, 45], [95, 10], [60, 25], [0, 25], [-45, -10], [-70, -60]], { f: YEL }); B.line(-85, -50, -80, -70, { w: 7, c: BROWN }); };
  I.rice = (B) => { B.blob([[-55, -10], [-30, -50], [0, -60], [30, -50], [55, -10]], { f: WHITE }); B.curve([[-95, -5], [-80, 55], [0, 85], [80, 55], [95, -5]], { w: 7 }); B.line(-95, -5, 95, -5, { w: 7 }); B.fillPts([[-95, -5], [95, -5], [80, 55], [0, 85], [-80, 55]], BLUE); B.line(40, -100, 90, -40, { w: 5, c: BROWN }); B.line(55, -105, 100, -50, { w: 5, c: BROWN }); };
  I.bread = (B) => { B.blob([[-85, 60], [-85, -10], [-60, -60], [0, -75], [60, -60], [85, -10], [85, 60]], { f: '#E8B46A' }); for (const x of [-35, 0, 35]) B.line(x - 10, -35, x + 10, -15, { w: 5, c: BROWN }); };
  I.fish = (B) => { B.blob([[-70, 0], [-20, -45], [40, -35], [65, 0], [40, 35], [-20, 45]], { f: TEAL }); B.loop([[65, 0], [100, -40], [95, 0], [100, 40]], { f: TEAL }); B.circ(-38, -8, 7, { f: INK }); B.curve([[-5, -30], [10, 0], [-5, 30]], { w: 4.5 }); };
  I.meat = (B) => { B.blob([[-90, -30], [-50, -80], [10, -70], [40, -20], [20, 30], [-40, 40], [-85, 15]], { f: '#C9763A' }); B.line(25, 15, 75, 65, { w: 16, c: '#F4EEDC' }); B.circ(82, 60, 13, { f: '#F4EEDC' }); B.circ(68, 76, 13, { f: '#F4EEDC' }); };
  I.egg = (B) => { B.blob([[-90, 0], [-60, -55], [0, -70], [60, -50], [90, 5], [50, 60], [-20, 70], [-75, 45]], { f: WHITE }); B.circ(0, 0, 32, { f: YEL }); };
  I.carrot = (B) => B.at(0, 0, 1, 0.5, () => { B.loop([[-30, -50], [30, -50], [0, 100]], { f: ORANGE }); for (const y of [-20, 10, 40]) B.line(-15 + y * 0.2, y, 0, y + 4, { w: 4 }); for (const a of [-0.4, 0, 0.4]) B.curve([[0, -50], [Math.sin(a) * 30, -75], [Math.sin(a) * 45, -100]], { w: 6, c: GREEN }); });
  I.broccoli = (B) => { B.poly([[-18, 90], [-14, 10], [14, 10], [18, 90], [-18, 90]], { w: 6, f: '#9ED36A' }); B.fillPts([[-18, 90], [-14, 10], [14, 10], [18, 90]], '#9ED36A'); [[-45, -10, 34], [0, -45, 40], [45, -10, 34], [-20, -5, 26], [22, -8, 26]].forEach(([x, y, r]) => B.circ(x, y, r, { f: GREEN })); };
  I.milk = (B) => { B.poly([[-45, -40], [0, -85], [45, -40]], { w: 7 }); B.rect(0, 25, 90, 130, { r: 6, f: WHITE, style: 'cross' }); B.rect(0, 30, 60, 40, { r: 6, f: '#9FD0F5' }); B.text('MILK', 0, 30, { size: 22, maxW: 56 }); };
  I.coffee = (B) => { B.rect(-10, 25, 120, 110, { r: 14, f: '#F2E3CF', style: 'loop' }); B.curve([[50, 0], [85, 5], [85, 45], [50, 50]], { w: 7 }); B.fillPts([[-65, -20], [45, -20], [45, -5], [-65, -5]], BROWN); for (const x of [-40, -10, 20]) B.curve([[x, -45], [x + 10, -65], [x - 5, -85], [x + 5, -100]], { w: 4.5, c: GREY }); };
  I.burger = (B) => { B.blob([[-85, -10], [-70, -60], [0, -80], [70, -60], [85, -10]], { f: '#E8B46A' }); B.curve([[-90, 5], [-60, -8], [-30, 8], [0, -6], [30, 8], [60, -8], [90, 5]], { w: 8, c: GREEN }); B.rect(0, 25, 180, 30, { r: 14, f: '#7A4527', style: 'loop' }); B.rect(0, 62, 170, 34, { r: 14, f: '#E8B46A', style: 'loop' }); };
  I.sugar = (B) => { for (const [x, y] of [[-45, 30], [40, 30], [0, -45]]) B.rect(x, y, 70, 70, { r: 6, f: WHITE, style: 'loop' }); B.circ(70, -60, 4, { w: 3 }); B.circ(-70, -50, 3, { w: 3 }); };
  I.salt = (B) => { B.rect(0, 20, 80, 130, { r: 18, f: WHITE, style: 'loop' }); B.rect(0, -60, 70, 36, { r: 14, f: GREY, style: 'cross' }); for (const x of [-15, 0, 15]) B.circ(x, -64, 3, { w: 3 }); };
  I.glass = (B) => { B.poly([[-55, -85], [-40, 85], [40, 85], [55, -85]], { w: 7 }); B.fillPts([[-50, -30], [50, -30], [40, 85], [-40, 85]], '#7FC1F2'); B.curve([[-48, -30], [-10, -24], [20, -34], [50, -30]], { w: 4, c: BLUE }); };
  I.soda = (B) => { B.rect(0, 0, 100, 170, { r: 12, f: RED, style: 'loop' }); B.ell(0, -82, 44, 9, { w: 4 }); B.curve([[-50, -10], [0, 20], [50, -10]], { w: 9, c: WHITE }); };
  I.cake = (B) => { B.rect(0, 30, 160, 100, { r: 8, f: '#F7C1D1', style: 'loop' }); B.curve([[-80, 0], [-55, 18], [-25, 2], [5, 18], [35, 2], [65, 18], [80, 2]], { w: 7, c: WHITE }); B.line(0, -20, 0, -60, { w: 7, c: BLUE }); B.blob([[0, -95], [10, -75], [0, -65], [-10, -75]], { f: ORANGE }); };
  // ----- nature & world -----
  I.sun = (B) => { B.circ(0, 0, 48, { f: YEL }); for (let j = 0; j < 10; j++) { const q = (j / 10) * Math.PI * 2; B.line(Math.cos(q) * 62, Math.sin(q) * 62, Math.cos(q) * 92, Math.sin(q) * 92, { w: 6, c: ORANGE }); } };
  I.moon = (B) => { const P = []; for (let a = -1.9; a <= 1.9; a += 0.2) P.push([Math.cos(a) * 85, Math.sin(a) * 85]); for (let a = 1.5; a >= -1.5; a -= 0.2) P.push([Math.cos(a) * 75 - 45, Math.sin(a) * 75]); B.blob(P.map(([x, y]) => [-x, y]), { f: YEL }); B.poly(star(55, -55, 16, 7), { w: 4 }); };
  I.star = (B) => { B.loop(star(0, 5, 95), { f: YEL, smooth: false }); };
  I.cloud = (B) => { B.loop(cloudPts(0, 0, 1), { f: '#E4E8EF' }); };
  I.rain = (B) => { B.loop(cloudPts(0, -25, 0.9), { f: '#C9CED8' }); for (const x of [-50, -10, 30, 70]) B.line(x, 40, x - 12, 75, { w: 6, c: BLUE }); };
  I.bolt = (B) => { B.loop([[15, -95], [-50, 10], [-5, 10], [-25, 95], [50, -15], [5, -15], [30, -95]], { f: YEL }); };
  I.snow = (B) => { for (let j = 0; j < 3; j++) { const q = (j / 3) * Math.PI; B.line(-Math.cos(q) * 85, -Math.sin(q) * 85, Math.cos(q) * 85, Math.sin(q) * 85, { w: 6, c: BLUE }); } };
  I.fire = (B) => { B.blob([[0, -95], [35, -40], [60, -55], [75, 10], [55, 75], [0, 92], [-55, 75], [-75, 10], [-45, -40], [-25, -10]], { f: ORANGE }); B.blob([[0, -20], [25, 25], [20, 70], [-20, 70], [-25, 25]], { f: YEL }); };
  I.smoke = (B) => { [[0, 60, 40], [-30, 10, 34], [20, -30, 30], [-10, -72, 24]].forEach(([x, y, r]) => B.circ(x, y, r, { f: '#B9BEC8' })); };
  I.gas = (B) => { B.loop(cloudPts(0, 0, 1.05), { f: '#C7E3B5' }); B.text('CO₂', 0, 14, { size: 54, maxW: 150, c: '#2E6B3A', weight: 700 }); };
  I.drop = (B) => { B.loop(dropPts(0, 0, 1), { f: '#6FB7F0' }); B.curve([[-30, 30], [-22, 55]], { w: 6, c: WHITE }); };
  I.wave = (B) => { for (const y of [-40, 0, 40]) B.curve([[-95, y], [-60, y - 22], [-25, y], [10, y - 22], [45, y], [80, y - 22], [100, y - 8]], { w: 7, c: BLUE }); };
  I.lake = (B) => { B.poly([[-95, -10], [-45, -80], [-5, -25], [35, -70], [95, -10]], { w: 6, c: '#5B7F4A' }); B.ell(0, 40, 95, 45, { f: '#6FB7F0' }); B.curve([[-40, 40], [-20, 32], [0, 40]], { w: 4, c: WHITE }); B.curve([[20, 58], [40, 50], [60, 58]], { w: 4, c: WHITE }); };
  I.mountain = (B) => { B.loop([[-100, 80], [-35, -60], [5, 10], [40, -90], [100, 80]], { f: '#9AAE8C', smooth: false }); B.poly([[22, -62], [40, -90], [58, -62], [40, -55], [22, -62]], { w: 5, f: WHITE }); };
  I.volcano = (B) => { B.loop([[-100, 85], [-30, -45], [30, -45], [100, 85]], { f: '#9C6B4E' }); B.curve([[-25, -45], [-10, -10], [-20, 25]], { w: 9, c: ORANGE }); [[0, -70, 22], [25, -95, 18], [-20, -100, 15]].forEach(([x, y, r]) => B.circ(x, y, r, { f: '#B9BEC8' })); };
  I.tree = (B) => { B.rect(0, 55, 28, 80, { r: 4, f: BROWN, style: 'two' }); B.blob([[-80, 0], [-70, -60], [-20, -95], [40, -85], [80, -40], [70, 15], [20, 30], [-40, 25]], { f: GREEN }); };
  I.leaf = (B) => B.at(0, 0, 1, -0.6, () => { B.blob([[-90, 0], [-30, -55], [60, -40], [95, 0], [60, 40], [-30, 55]], { f: GREEN }); B.line(-90, 0, 95, 0, { w: 5 }); for (const x of [-40, 0, 40]) { B.line(x, 0, x + 25, -30, { w: 3.5 }); B.line(x, 0, x + 25, 30, { w: 3.5 }); } });
  I.flower = (B) => { B.curve([[0, 20], [5, 60], [0, 100]], { w: 7, c: GREEN }); for (let j = 0; j < 6; j++) { const q = (j / 6) * Math.PI * 2; B.circ(Math.cos(q) * 36, -25 + Math.sin(q) * 36, 24, { f: PINK }); } B.circ(0, -25, 20, { f: YEL }); };
  I.earth = (B) => { B.circ(0, 0, 92, { f: '#6FB7F0' }); B.blob([[-60, -50], [-20, -60], [-10, -20], [-40, 10], [-70, -10]], { f: GREEN }); B.blob([[20, -10], [60, -20], [70, 30], [35, 70], [10, 40]], { f: GREEN }); };
  // ----- everyday objects -----
  I.house = (B) => { B.loop([[-90, -10], [0, -95], [90, -10]], { f: RED, smooth: false }); B.rect(0, 40, 150, 110, { r: 4, f: '#F5E3C3', style: 'cross' }); B.rect(-30, 60, 36, 70, { r: 3, f: BROWN }); B.rect(38, 30, 40, 36, { r: 3, f: '#9FD0F5' }); };
  I.car = (B) => { B.blob([[-95, 30], [-90, -10], [-55, -15], [-30, -55], [35, -55], [60, -15], [95, -5], [95, 30]], { f: BLUE }); B.rect(-12, -30, 60, 26, { r: 5, f: '#DCEFFF' }); B.circ(-50, 35, 20, { f: INK }); B.circ(55, 35, 20, { f: INK }); };
  I.bed = (B) => { B.line(-95, -40, -95, 70, { w: 8 }); B.line(95, 0, 95, 70, { w: 8 }); B.rect(0, 25, 190, 40, { r: 8, f: '#BFE3FF', style: 'loop' }); B.rect(-60, -2, 55, 26, { r: 12, f: WHITE, style: 'loop' }); };
  I.clock = (B, c, a) => { B.circ(0, 0, 88, { f: '#FFF6E0' }); for (let j = 0; j < 12; j++) { const q = (j / 12) * Math.PI * 2; B.line(Math.cos(q) * 70, Math.sin(q) * 70, Math.cos(q) * 80, Math.sin(q) * 80, { w: 4 }); } B.line(0, 0, 0, -55, { w: 7 }); B.line(0, 0, 40, 18, { w: 7, c: RED }); };
  I.phone = (B) => { B.rect(0, 0, 100, 180, { r: 16, f: '#2F3447', style: 'loop' }); B.rect(0, -5, 80, 130, { r: 6, f: '#9FD0F5' }); B.circ(0, 75, 6, { f: WHITE }); };
  I.money = (B) => { B.at(0, 0, 1, -0.15, () => { B.rect(0, 0, 190, 100, { r: 8, f: '#BDE5B0', style: 'loop' }); B.circ(0, 0, 30, { w: 5 }); B.text('฿', 0, 0, { size: 44, maxW: 40, c: '#2E6B3A', weight: 700 }); }); };
  I.coin = (B) => { B.circ(0, 0, 80, { f: YEL }); B.circ(0, 0, 60, { w: 4, c: ORANGE }); B.text('฿', 0, 2, { size: 70, maxW: 70, c: '#8A5A00', weight: 700 }); };
  I.book = (B) => { B.poly([[0, -60], [-90, -75], [-90, 70], [0, 85], [90, 70], [90, -75], [0, -60], [0, 85]], { w: 6.5 }); B.fillPts([[0, -60], [-90, -75], [-90, 70], [0, 85]], '#BFE3FF'); for (const y of [-35, -10, 15]) { B.line(-70, y - 8, -20, y, { w: 3.5 }); B.line(20, y, 70, y - 8, { w: 3.5 }); } };
  I.bulb = (B) => { B.blob([[-25, 35], [-60, -10], [-55, -60], [0, -92], [55, -60], [60, -10], [25, 35]], { f: '#FFE27A' }); B.rect(0, 55, 50, 36, { r: 6, f: GREY, style: 'cross' }); B.curve([[-12, 30], [-8, -20], [8, -20], [12, 30]], { w: 3.5 }); for (const q of [-2.6, -2.1, -1.57, -1.05, -0.55]) B.line(Math.cos(q) * 105, Math.sin(q) * 105 - 20, Math.cos(q) * 125, Math.sin(q) * 125 - 20, { w: 5, c: ORANGE }); };
  I.magnifier = (B) => { B.circ(-20, -20, 55, { f: '#DCEFFF', w: 8 }); B.line(20, 20, 85, 85, { w: 16, c: BROWN }); B.curve([[-50, -35], [-40, -55], [-20, -62]], { w: 5, c: WHITE }); };
  I.calendar = (B) => { B.rect(0, 10, 170, 160, { r: 10, f: WHITE, style: 'loop' }); B.fillPts([[-85, -70], [85, -70], [85, -35], [-85, -35]], RED); for (const x of [-45, 45]) B.line(x, -88, x, -58, { w: 7 }); for (let r = 0; r < 3; r++) for (let q = 0; q < 4; q++) B.circ(-54 + q * 36, -5 + r * 32, 3, { w: 4 }); };
  I.bell = (B) => { B.blob([[-70, 50], [-50, 10], [-45, -45], [0, -75], [45, -45], [50, 10], [70, 50]], { f: YEL }); B.line(-80, 52, 80, 52, { w: 7 }); B.circ(0, 68, 12, { f: ORANGE }); };
  I.lock = (B) => { B.curve([[-38, -10], [-38, -70], [38, -70], [38, -10]], { w: 9 }); B.rect(0, 35, 120, 100, { r: 12, f: YEL, style: 'loop' }); B.circ(0, 28, 10, { f: INK }); B.line(0, 30, 0, 55, { w: 7 }); };
  I.battery = (B) => { B.rect(-8, 0, 170, 90, { r: 10, style: 'loop' }); B.rect(88, 0, 16, 36, { r: 3, f: INK }); B.fillPts([[-85, -37], [10, -37], [10, 37], [-85, 37]], GREEN); };
  I.trash = (B) => { B.poly([[-55, -50], [-42, 85], [42, 85], [55, -50]], { w: 7, f: GREY }); B.fillPts([[-55, -50], [-42, 85], [42, 85], [55, -50]], '#C9CED8'); B.line(-70, -55, 70, -55, { w: 8 }); B.line(-15, -70, 15, -70, { w: 7 }); for (const x of [-20, 0, 20]) B.line(x, -25, x, 60, { w: 4 }); };
  I.gear = (B) => { const P = []; for (let j = 0; j < 32; j++) { const q = (j / 32) * Math.PI * 2, r = Math.floor(j / 2) % 2 ? 82 : 64; P.push([Math.cos(q) * r, Math.sin(q) * r]); } B.loop(P, { f: GREY, smooth: false }); B.circ(0, 0, 24, { f: WHITE }); };
  I.laptop = (B) => { B.rect(0, -20, 150, 100, { r: 8, f: '#2F3447', style: 'loop' }); B.rect(0, -20, 128, 80, { r: 3, f: '#9FD0F5' }); B.poly([[-95, 40], [95, 40], [80, 62], [-80, 62], [-95, 40]], { w: 6.5 }); };
  I.toothbrush = (B) => B.at(0, 0, 1, -0.5, () => { B.rect(-20, 0, 170, 22, { r: 10, f: BLUE, style: 'loop' }); for (let x = 50; x <= 95; x += 9) B.line(x, -12, x, -40, { w: 5, c: '#7FC1F2' }); });
  I.cigarette = (B) => { B.at(0, 0, 1, -0.2, () => { B.rect(0, 0, 180, 30, { r: 5, f: WHITE, style: 'cross' }); B.fillPts([[-90, -15], [-45, -15], [-45, 15], [-90, 15]], ORANGE); B.fillPts([[80, -15], [92, -15], [92, 15], [80, 15]], RED); }); B.curve([[95, -40], [80, -65], [100, -85], [85, -105]], { w: 4.5, c: GREY }); B.line(-40, -80, 40, 60, { w: 9, c: RED }); };
  I.beer = (B) => { B.rect(-10, 15, 110, 150, { r: 10, f: '#F5C04A', style: 'loop' }); B.curve([[45, -20], [85, -15], [85, 45], [45, 50]], { w: 7 }); [[-45, -62, 20], [-15, -70, 22], [18, -66, 20], [40, -58, 15]].forEach(([x, y, r]) => B.circ(x, y, r, { f: WHITE })); };
  I.dumbbell = (B) => { B.line(-60, 0, 60, 0, { w: 12 }); for (const s of [-1, 1]) { B.rect(s * 70, 0, 26, 110, { r: 6, f: GREY, style: 'loop' }); B.rect(s * 95, 0, 22, 76, { r: 6, f: GREY, style: 'loop' }); } };
  I.shoe = (B) => { B.blob([[-90, 40], [-85, -35], [-40, -40], [-20, -10], [50, 10], [95, 30], [90, 55], [-85, 55]], { f: ORANGE }); B.line(-88, 48, 92, 48, { w: 9, c: WHITE }); for (const x of [-45, -30, -15]) B.line(x, -30, x + 14, -18, { w: 4 }); };
  I.bike = (B) => { B.circ(-55, 35, 40, { w: 6 }); B.circ(55, 35, 40, { w: 6 }); B.poly([[-55, 35], [-15, -25], [40, -25], [55, 35]], { w: 6, c: RED }); B.poly([[-15, -25], [5, 35], [40, -25]], { w: 6, c: RED }); B.line(-25, -40, 0, -40, { w: 7 }); B.line(40, -25, 35, -50, { w: 6 }); };
  I.rocket = (B) => B.at(0, 0, 1, 0.6, () => { B.blob([[0, -95], [30, -45], [30, 45], [-30, 45], [-30, -45]], { f: WHITE }); B.circ(0, -20, 14, { f: '#9FD0F5' }); B.loop([[-30, 15], [-55, 55], [-30, 45]], { f: RED, smooth: false }); B.loop([[30, 15], [55, 55], [30, 45]], { f: RED, smooth: false }); B.blob([[-18, 50], [0, 95], [18, 50]], { f: ORANGE }); });
  I.camera = (B) => { B.rect(0, 10, 180, 120, { r: 14, f: GREY, style: 'loop' }); B.rect(-40, -58, 50, 20, { r: 4, f: GREY }); B.circ(0, 15, 40, { f: '#2F3447' }); B.circ(0, 15, 20, { f: '#9FD0F5' }); };
  I.scale = (B) => { B.line(0, -70, 0, 80, { w: 7 }); B.line(-80, 80, 80, 80, { w: 8 }); B.line(-85, -60, 85, -60, { w: 7 }); for (const s of [-1, 1]) { B.line(s * 85, -60, s * 60, 5, { w: 3.5 }); B.line(s * 85, -60, s * 110, 5, { w: 3.5 }); B.curve([[s * 55, 5], [s * 85, 30], [s * 115, 5]], { w: 6, f: null }); B.fillPts([[s * 55, 5], [s * 85, 28], [s * 115, 5]], YEL); } };
  I.pin = (B) => { B.blob([[0, 95], [-55, -10], [-50, -60], [0, -92], [50, -60], [55, -10]], { f: RED }); B.circ(0, -40, 20, { f: WHITE }); };
  I.flag = (B) => { B.line(-60, -95, -60, 95, { w: 8 }); B.loop([[-60, -90], [10, -100], [60, -80], [70, -20], [10, -35], [-60, -25]], { f: RED }); };
  I.trophy = (B) => { B.blob([[-55, -80], [55, -80], [50, -20], [0, 25], [-50, -20]], { f: YEL }); B.curve([[-52, -65], [-90, -55], [-75, -20], [-45, -20]], { w: 6 }); B.curve([[52, -65], [90, -55], [75, -20], [45, -20]], { w: 6 }); B.line(0, 25, 0, 60, { w: 9 }); B.rect(0, 75, 90, 30, { r: 6, f: BROWN }); };
  I.gift = (B) => { B.rect(0, 25, 160, 120, { r: 6, f: PURPLE, style: 'cross' }); B.rect(0, -50, 180, 34, { r: 6, f: PURPLE }); B.line(0, -66, 0, 85, { w: 12, c: YEL }); B.curve([[0, -66], [-40, -100], [-50, -70], [0, -66]], { w: 6 }); B.curve([[0, -66], [40, -100], [50, -70], [0, -66]], { w: 6 }); };
  I.key = (B) => { B.circ(-50, 0, 36, { f: YEL }); B.circ(-50, 0, 12, { w: 5 }); B.poly([[-14, 0], [90, 0], [90, 25], [70, 25], [70, 10], [55, 10], [55, 25]], { w: 7 }); };
  // ----- animals -----
  I.cat = (B) => { B.blob([[-60, 10], [-55, -60], [-30, -35], [30, -35], [55, -60], [60, 10], [40, 55], [-40, 55]], { f: '#F2B66D' }); B.circ(-22, 0, 6, { f: INK }); B.circ(22, 0, 6, { f: INK }); B.loop([[-6, 18], [6, 18], [0, 26]], { f: PINK }); for (const s of [-1, 1]) { B.line(s * 30, 25, s * 85, 15, { w: 3 }); B.line(s * 30, 32, s * 85, 38, { w: 3 }); } };
  I.dog = (B) => { B.blob([[-50, -50], [50, -50], [60, 30], [0, 70], [-60, 30]], { f: '#D9A066' }); B.blob([[-50, -50], [-90, -20], [-80, 40], [-55, 10]], { f: BROWN }); B.blob([[50, -50], [90, -20], [80, 40], [55, 10]], { f: BROWN }); B.circ(-20, -10, 6, { f: INK }); B.circ(20, -10, 6, { f: INK }); B.ell(0, 22, 14, 10, { f: INK }); B.curve([[0, 32], [0, 45], [-15, 50]], { w: 4 }); };
  I.mosquito = (B) => { B.ell(10, 0, 60, 16, { f: '#8B6F5A' }); B.circ(-55, -5, 15, { f: '#8B6F5A' }); B.line(-68, 0, -100, 20, { w: 3.5 }); for (const x of [-10, 15, 40]) { B.curve([[x, 12], [x - 20, 50], [x - 30, 80]], { w: 3 }); } B.ell(5, -40, 22, 40, { f: '#DCEFFF', w: 4 }); B.ell(35, -38, 18, 34, { f: '#DCEFFF', w: 4 }); };
  I.bird = (B) => { B.blob([[-60, 10], [-30, -40], [30, -40], [70, 0], [40, 45], [-30, 45]], { f: '#7FC1F2' }); B.loop([[60, -10], [92, 0], [60, 10]], { f: ORANGE }); B.circ(35, -12, 6, { f: INK }); B.curve([[-20, 0], [10, 15], [-15, 30]], { w: 5 }); };
  I.mouse = (B) => { B.blob([[-70, 40], [-50, -20], [20, -40], [75, 20], [40, 50]], { f: GREY }); B.circ(10, -45, 22, { f: '#D5D8DE' }); B.circ(60, 10, 5, { f: INK }); B.curve([[-70, 40], [-95, 20], [-85, -20], [-100, -40]], { w: 4 }); };
  // ----- symbols -----
  I.check = (B) => { B.circ(0, 0, 85, { f: '#CFEBD7', w: 6 }); B.poly([[-45, 0], [-12, 35], [50, -40]], { w: 14, c: GREEN }); };
  I.cross = (B) => { B.circ(0, 0, 85, { f: '#F8D2D3', w: 6 }); B.line(-40, -40, 40, 40, { w: 14, c: RED }); B.line(40, -40, -40, 40, { w: 14, c: RED }); };
  I.question = (B) => { B.curve([[-38, -40], [-30, -78], [10, -88], [42, -60], [30, -22], [0, 0], [0, 30]], { w: 16, c: PURPLE }); B.circ(0, 70, 11, { f: PURPLE }); };
  I.exclaim = (B) => { B.poly([[0, -90], [0, 30]], { w: 18, c: RED }); B.circ(0, 72, 12, { f: RED }); };
  I.plus = (B) => { B.rect(0, 0, 60, 170, { r: 8, f: RED, style: 'loop' }); B.rect(0, 0, 170, 60, { r: 8, f: RED, style: 'loop' }); };
  I.up = (B) => { B.arrow(0, 90, 0, -90, { w: 12, c: GREEN, head: 50, bend: 0 }); };
  I.down = (B) => { B.arrow(0, -90, 0, 90, { w: 12, c: RED, head: 50, bend: 0 }); };
  I.zzz = (B) => { for (const [x, y, s] of [[-50, 50, 1], [10, -5, 0.8], [55, -55, 0.6]]) B.poly([[x - 30 * s, y - 30 * s], [x + 30 * s, y - 30 * s], [x - 30 * s, y + 30 * s], [x + 30 * s, y + 30 * s]], { w: 8, c: BLUE }); };
  I.love = (B) => { B.loop(heartPts(0.6, -35, 10), { f: RED }); B.loop(heartPts(0.4, 50, -40), { f: PINK }); };
  I.sparkle = (B) => { B.loop(star(0, 0, 90, 22, 4), { f: YEL, smooth: false }); B.loop(star(70, -65, 30, 8, 4), { f: YEL, smooth: false }); };
  // ----- faces -----
  const face = (B, kind) => { B.circ(0, 0, 88, { f: kind === 'sick' ? '#CDEBC0' : kind === 'angry' ? '#F7B0A8' : '#FFE08A' });
    if (kind === 'happy') { B.circ(-30, -20, 8, { f: INK }); B.circ(30, -20, 8, { f: INK }); B.curve([[-45, 20], [0, 55], [45, 20]], { w: 7 }); }
    if (kind === 'sad') { B.circ(-30, -20, 8, { f: INK }); B.circ(30, -20, 8, { f: INK }); B.curve([[-40, 50], [0, 25], [40, 50]], { w: 7 }); B.loop(dropPts(-45, 15, 0.18), { f: '#7FC1F2' }); }
    if (kind === 'sick') { B.line(-42, -22, -18, -18, { w: 6 }); B.line(18, -18, 42, -22, { w: 6 }); B.curve([[-35, 40], [-12, 30], [12, 42], [35, 32]], { w: 6 }); B.at(55, 35, 0.3, 0.6, () => I.thermometer(B)); }
    if (kind === 'shock') { B.circ(-30, -22, 12, { f: WHITE }); B.circ(30, -22, 12, { f: WHITE }); B.ell(0, 35, 18, 24, { f: INK }); }
    if (kind === 'angry') { B.line(-50, -45, -15, -30, { w: 7 }); B.line(50, -45, 15, -30, { w: 7 }); B.circ(-30, -15, 7, { f: INK }); B.circ(30, -15, 7, { f: INK }); B.curve([[-35, 45], [0, 30], [35, 45]], { w: 7 }); }
    if (kind === 'love') { B.loop(heartPts(0.22, -32, -18), { f: RED }); B.loop(heartPts(0.22, 32, -18), { f: RED }); B.curve([[-40, 25], [0, 55], [40, 25]], { w: 7 }); } };
  for (const k of ['happy', 'sad', 'sick', 'shock', 'angry', 'love']) I['face-' + k] = (B) => face(B, k);
  // ----- people -----
  I.person = (B) => fig(B, { y: 10, s: 1.25 });
  I.hello = (B) => fig(B, { y: 10, s: 1.25, pose: POSES.wave });
  I.cheer = (B) => fig(B, { y: 10, s: 1.25, pose: POSES.cheer });
  I.run = (B) => { fig(B, { y: 10, s: 1.2, lean: 0.25, pose: POSES.run }); for (const y of [-40, -10, 20]) B.line(-95, y, -60, y, { w: 4, c: GREY }); };
  I.think = (B) => { fig(B, { x: -25, y: 15, s: 1.15, pose: POSES.think, face: 'none' }); B.circ(45, -75, 8, { w: 4 }); B.circ(62, -95, 12, { w: 4 }); B.text('?', 70, -80, { size: 46, maxW: 50, c: PURPLE }); };
  I.cough = (B) => { fig(B, { x: -20, y: 15, s: 1.15, lean: 0.3, pose: POSES.cough, face: 'sick' }); for (const [x, y] of [[50, -60], [70, -50], [62, -75], [85, -65], [80, -40]]) B.circ(x, y, 4, { f: GREEN }); };
  I.eat = (B) => { fig(B, { x: -20, y: 15, s: 1.15, pose: POSES.eat }); B.at(45, 25, 0.35, 0, () => I.rice(B)); };
  I.sleep = (B) => { I.bed(B); B.circ(-60, -20, 20, { f: SKIN }); B.line(-68, -22, -58, -22, { w: 3 }); B.curve([[-40, -5], [20, -25], [90, -10]], { w: 6, f: null }); B.fillPts([[-40, 5], [-40, -10], [20, -25], [90, -12], [90, 5]], '#9FD0F5'); B.at(10, -70, 0.35, 0, () => I.zzz(B)); };
  I.sick = (B) => { I.bed(B); B.circ(-60, -20, 20, { f: '#CDEBC0' }); B.curve([[-70, -12], [-60, -16], [-50, -12]], { w: 3 }); B.curve([[-40, -5], [20, -25], [90, -10]], { w: 6 }); B.fillPts([[-40, 5], [-40, -10], [20, -25], [90, -12], [90, 5]], '#F7C1D1'); B.at(-20, -60, 0.35, 0.8, () => I.thermometer(B)); };
  I.doctor = (B) => { fig(B, { y: 10, s: 1.25, coat: true, pose: POSES.wave }); B.circ(0, -82, 9, { f: '#DCEFFF', w: 4 }); B.at(-55, 20, 0.3, 0, () => I.stethoscope(B)); };
  I.patient = (B) => { fig(B, { x: 50, y: 15, s: 1.05, coat: true, pose: POSES.point }); fig(B, { x: -50, y: 15, s: 1.05, face: 'sick', pose: POSES.cough }); };
  I.crowd = (B) => { const r = (i) => K.h1(i, 77); for (let i = 0; i < 9; i++) { const x = -80 + (i % 5) * 40 + (i > 4 ? 20 : 0), y = i > 4 ? 45 : -10; B.circ(x, y - 30, 14, { f: SKIN }); B.curve([[x - 20, y + 25], [x, y - 12], [x + 20, y + 25]], { w: 5 }); } };
  I.family = (B) => { fig(B, { x: -55, y: 5, s: 1.0, pose: { ra: [1.0, 0.8] } }); fig(B, { x: 55, y: 5, s: 1.0, pose: { la: [-1.0, -0.8] } }); fig(B, { x: 0, y: 40, s: 0.6, pose: { la: [-1.4, -1.4], ra: [1.4, 1.4] } }); };
  I.baby = (B) => { B.circ(0, -30, 45, { f: SKIN }); B.curve([[-8, -78], [5, -90], [0, -70]], { w: 4 }); B.circ(-15, -35, 4, { f: INK }); B.circ(15, -35, 4, { f: INK }); B.circ(0, -15, 7, { f: PINK }); B.blob([[-50, 20], [50, 20], [55, 90], [-55, 90]], { f: '#BFE3FF' }); };
  I.elder = (B) => { fig(B, { y: 15, s: 1.2, lean: 0.25, pose: { ra: [0.5, 0.2] } }); B.curve([[60, 30], [70, 95]], { w: 6, c: BROWN }); B.curve([[60, 30], [55, 18], [45, 22]], { w: 6, c: BROWN }); };
  I.walk = (B) => fig(B, { y: 10, s: 1.25, pose: POSES.walk });
  I.point = (B) => fig(B, { y: 10, s: 1.25, pose: POSES.point });

  // Thai/English keywords -> icon (first match wins; order = most specific first)
  const WORDS = [
    [/สวัสดี|ทักทาย|โบกมือ|hello/, 'hello'], [/ติดตาม|กดไลก์|กดกระดิ่ง|subscribe/, 'bell'],
    [/หัวใจ|heart|เต้น/, 'heart'], [/ปอด|หายใจ|lung|ออกซิเจน/, 'lungs'], [/สมอง|brain|ความจำ|คิด/, 'brain'], [/กระเพาะ|ท้อง|ย่อย|stomach/, 'stomach'], [/ไต|kidney|ปัสสาวะ/, 'kidney'], [/ตับ|liver/, 'liver'], [/ลำไส้|ขับถ่าย/, 'intestine'],
    [/กระดูก|bone|แคลเซียม/, 'bone'], [/กะโหลก|ตาย|เสียชีวิต|skull|ศพ/, 'skull'], [/ฟัน|tooth/, 'tooth'], [/ดวงตา|มองเห็น|มองไม่เห็น|สายตา|ตาบอด|eye/, 'eye'], [/หู|ได้ยิน|เสียง|ear/, 'ear'], [/จมูก|กลิ่น|nose/, 'nose'], [/ปาก|ลิ้น|mouth/, 'mouth'],
    [/มือถือ|โทรศัพท์/, 'phone'], [/มือ|hand/, 'hand'], [/เท้า|เดิน|foot/, 'foot'], [/กล้าม|แข็งแรง|muscle/, 'muscle'], [/เม็ดเลือดแดง/, 'rbc'], [/เม็ดเลือดขาว|ภูมิคุ้มกัน/, 'wbc'], [/เลือด|blood/, 'blood'], [/แบคทีเรีย|เชื้อโรค|bacteria/, 'bacteria'], [/ไวรัส|virus|โควิด|หวัด/, 'virus'],
    [/ดีเอ็นเอ|dna|พันธุกรรม|ยีน/, 'dna'], [/เซลล์|cell/, 'cell'], [/ฉีด|วัคซีน|เข็ม|syringe/, 'syringe'], [/ยาเม็ด|tablet/, 'tablet'], [/แคปซูล|กินยา|ยา(?![กวมน])|pill/, 'pill'], [/ขวดยา|bottle/, 'bottle'], [/หูฟังหมอ|ตรวจ/, 'stethoscope'], [/ไข้|อุณหภูมิ|ร้อน|thermo/, 'thermometer'],
    [/แผล|พลาสเตอร์/, 'bandage'], [/หน้ากาก|mask/, 'mask'], [/กล้องจุลทรรศน์|จุลินทรีย์/, 'microscope'], [/ทดลอง|สารเคมี|เคมี/, 'flask'], [/หลอดทดลอง|ตัวอย่าง/, 'tube'], [/อะตอม|atom/, 'atom'], [/โมเลกุล|molecule/, 'molecule'], [/โรงพยาบาล|hospital/, 'hospital'],
    [/รถพยาบาล|ฉุกเฉิน/, 'ambulance'], [/ชีพจร|คลื่นหัวใจ/, 'ecg'], [/เอกซเรย์|x-?ray/, 'xray'], [/แอปเปิ้ล|ผลไม้/, 'apple'], [/กล้วย/, 'banana'], [/ข้าว|อาหาร|(?<!เ)กิน/, 'rice'], [/ขนมปัง/, 'bread'], [/ปลา/, 'fish'], [/เนื้อ|ไก่|โปรตีน/, 'meat'], [/ไข่/, 'egg'], [/แครอท|ผัก/, 'carrot'], [/บรอกโคลี/, 'broccoli'],
    [/นม/, 'milk'], [/กาแฟ|คาเฟอีน/, 'coffee'], [/เบอร์เกอร์|ฟาสต์ฟู้ด|ไขมัน/, 'burger'], [/น้ำตาล|หวาน/, 'sugar'], [/เกลือ|เค็ม|โซเดียม/, 'salt'], [/น้ำอัดลม|โซดา/, 'soda'], [/น้ำดื่ม|ดื่มน้ำ|แก้ว/, 'glass'], [/เค้ก|ขนม/, 'cake'],
    [/แดด|ดวงอาทิตย์|sun/, 'sun'], [/กลางคืน|ดวงจันทร์|moon/, 'moon'], [/ดาว|star/, 'star'], [/ฝน|rain/, 'rain'], [/ฟ้าผ่า|ไฟฟ้า|สายฟ้า/, 'bolt'], [/หิมะ|หนาว|เย็น/, 'snow'], [/ควัน|smoke/, 'smoke'], [/ก๊าซ|แก๊ส|co2|คาร์บอน/i, 'gas'], [/เมฆ|อากาศ|cloud/, 'cloud'],
    [/น้ำ|หยด|water/, 'drop'], [/ทะเลสาบ|lake/, 'lake'], [/คลื่น|ทะเล|wave/, 'wave'], [/ภูเขาไฟ|volcano/, 'volcano'], [/ไฟไหม้|เปลวไฟ|ไฟ(?!ฟ้า)|fire|ลาวา/, 'fire'], [/ภูเขา|mountain/, 'mountain'], [/ต้นไม้|ป่า|tree/, 'tree'], [/ใบไม้|พืช|leaf/, 'leaf'], [/ดอกไม้|flower/, 'flower'], [/โลก|earth|ประเทศ/, 'earth'],
    [/บ้าน|หมู่บ้าน|house/, 'house'], [/รถ|car|ขับ/, 'car'], [/เตียง|นอน|bed/, 'bed'], [/เวลา|นาที|ชั่วโมง|นาฬิกา|clock/, 'clock'], [/โทรศัพท์|มือถือ|phone|จอ/, 'phone'], [/เงิน|บาท|ราคา|money/, 'money'], [/เหรียญ|coin/, 'coin'], [/หนังสือ|อ่าน|เรียน|book/, 'book'],
    [/ไอเดีย|ความคิด|รู้|idea/, 'bulb'], [/ค้นหา|สังเกต|ส่อง/, 'magnifier'], [/วัน|ปฏิทิน|เดือน|ปี/, 'calendar'], [/เตือน|กระดิ่ง|bell/, 'bell'], [/ล็อก|ปลอดภัย|ความลับ/, 'lock'], [/พลังงาน|แบต|battery/, 'battery'], [/ขยะ|ทิ้ง|trash/, 'trash'], [/เครื่อง|กลไก|gear/, 'gear'],
    [/คอม|laptop|อินเทอร์เน็ต/, 'laptop'], [/แปรงฟัน/, 'toothbrush'], [/บุหรี่|สูบ/, 'cigarette'], [/เหล้า|เบียร์|แอลกอฮอล์/, 'beer'], [/ออกกำลัง|ยกเวท/, 'dumbbell'], [/รองเท้า|วิ่ง/, 'run'], [/จักรยาน/, 'bike'], [/จรวด|อวกาศ|rocket/, 'rocket'], [/กล้อง|ถ่ายรูป/, 'camera'], [/ชั่ง|น้ำหนัก|หนัก/, 'scale'],
    [/ที่ตั้ง|สถานที่|ตรงนี้/, 'pin'], [/เป้าหมาย|ธง/, 'flag'], [/ชนะ|แชมป์|ที่หนึ่ง/, 'trophy'], [/ของขวัญ|รางวัล/, 'gift'], [/กุญแจ|key/, 'key'], [/แมว|cat/, 'cat'], [/หมา|สุนัข|dog/, 'dog'], [/ยุง|mosquito/, 'mosquito'], [/นก|bird/, 'bird'], [/หนู|mouse/, 'mouse'],
    [/ถูกต้อง|ใช่|ดี/, 'check'], [/ผิด|ไม่ใช่|ห้าม/, 'cross'], [/สงสัย|ทำไม|อะไร/, 'question'], [/อันตราย|ระวัง/, 'exclaim'], [/เพิ่ม|สูงขึ้น/, 'up'], [/ลด|ต่ำลง/, 'down'], [/ง่วง|หลับ/, 'zzz'], [/รัก|ชอบ/, 'love'], [/ว้าว|สุดยอด/, 'sparkle'],
    [/ดีใจ|มีความสุข|ยิ้ม/, 'face-happy'], [/เศร้า|ร้องไห้/, 'face-sad'], [/ป่วย|ไม่สบาย/, 'sick'], [/ตกใจ|ช็อก/, 'face-shock'], [/โกรธ/, 'face-angry'], [/คน|ผู้คน|ประชากร/, 'crowd'], [/ครอบครัว|พ่อแม่/, 'family'], [/เด็ก|ทารก|baby/, 'baby'], [/ผู้สูงอายุ|คนแก่|ตายาย/, 'elder'],
    [/หมอ|แพทย์|doctor/, 'doctor'], [/ผู้ป่วย|คนไข้/, 'patient'], [/ไอ(?!เดีย)|จาม/, 'cough'], [/หลับ|นอนหลับ/, 'sleep'], [/คิด|สงสัย/, 'think'],
  ];
  globalThis.SKETCH_ICONS = { I, WORDS, fig, POSES, heartPts, star, dropPts, cloudPts };
})();
// ---------- templates: whole-board layouts; draw_text gives the words, icons are guessed from them or given as "icon:label" ----------
(function () {
  const K = globalThis.SKETCH_CORE, IC = globalThis.SKETCH_ICONS;
  const { clamp, INK, RED, GREEN, YEL, BLUE, GREY, SKIN, BROWN } = K;
  const { I, WORDS, star, heartPts } = IC;
  const PAPER = '#FFFDF6', SOFTS = ['#DCEBFA', '#FCE3CC', '#F9D6D7', '#D6F0DF', '#ECDDF7', '#FFF1B8'];
  const str = (x) => (x == null ? '' : Array.isArray(x) ? x.join(' ') : String(x)).trim();
  const num = (v) => { const m = String(v ?? '').replace(/[๐-๙]/g, (d) => '๐๑๒๓๔๕๖๗๘๙'.indexOf(d)).replace(/,/g, '').match(/-?\d+(\.\d+)?/); return m ? +m[0] : NaN; };
  const guessIcon = (text) => { const t = String(text || '').toLowerCase(); if (I[t]) return t; const hit = WORDS.find(([re]) => re.test(t)); return hit ? hit[1] : null; };
  // one draw_text entry -> { icon, label }: "lungs:ปอดดี", "lungs", or plain Thai (icon guessed from the words)
  function item(x, guess = true) {
    if (Array.isArray(x)) return { label: str(x[0]), value: x[1], icon: guess ? guessIcon(x[0]) : null };
    const s = str(x), m = s.match(/^([a-z][a-z0-9-]*)\s*[:：]\s*(.*)$/i);
    if (m && I[m[1].toLowerCase()]) return { icon: m[1].toLowerCase(), label: m[2].trim() };
    if (I[s.toLowerCase()]) return { icon: s.toLowerCase(), label: '' };
    return { label: s, icon: guess ? guessIcon(s) : null };
  }
  const list = (d) => (Array.isArray(d) ? d : d == null ? [] : String(d).split(/\s*[|/]\s*/)).filter((x) => x !== '' && x != null);

  // builder add-ons used by every template
  const P = K.Builder.prototype;
  P.icon = function (name, x, y, size = 160, o = {}) { const f = I[name]; if (!f) return this; this.at(x, y, size / 200, o.rot ?? this.rnd(-0.07, 0.07), () => f(this, o.c || this.pal[0])); return this; };
  P.lab = function (text, x, y, maxW = 320, size = 44, o = {}) { return this.text(text, x, y, { maxW, size, ...o }); };
  P.box = function (x, y, w, h, o = {}) { const st = o.kind ?? this.pick(['box', 'box', 'round', 'sticky']); const f = o.f ?? (st === 'sticky' ? '#FFF07A' : this.pick(SOFTS));
    if (st === 'round') this.rect(x, y, w, h, { r: Math.min(h / 2, 40), style: 'loop', f, c: o.c });
    else if (st === 'sticky') { this.rect(x, y, w, h, { r: 4, style: 'cross', f, c: o.c }); this.line(x - w * 0.15, y - h / 2 - 2, x + w * 0.15, y - h / 2 + 3, { w: 18, c: '#E7DFC8', a: 0.8 }); }
    else this.rect(x, y, w, h, { r: 10, f, c: o.c });
    return this; };
  // icon above its label (or label alone, a bit bigger)
  P.it = function (it, x, y, size, maxW, o = {}) {
    if (it.icon) { this.icon(it.icon, x, y - (it.label ? size * 0.3 : 0), size); if (it.label) this.lab(it.label, x, y + size * 0.42, maxW, o.ls ?? 40, o); }
    else this.lab(it.label, x, y, maxW, o.ls ?? 52, o);
    return this;
  };
  P.under = function (x, y, w, c) { const pick = this.pick(['line', 'wave', 'double']); if (pick === 'wave') this.curve(Array.from({ length: 7 }, (_, i) => [x - w / 2 + (i * w) / 6, y + (i % 2 ? -6 : 6)]), { c, w: 6 }); else { this.line(x - w / 2, y, x + w / 2, y + this.rnd(-6, 6), { c, w: 7 }); if (pick === 'double') this.line(x - w / 2 + 20, y + 12, x + w / 2 - 10, y + 14, { c, w: 5 }); } return this; };
  // a few tiny doodles in free corners at the end (stars, sparkles, dots, swirls, motion ticks)
  P.extras = function (spots, n = this.pick([0, 1, 1, 2])) {
    const used = new Set();
    for (let j = 0; j < n && spots.length; j++) {
      const k = Math.floor(this.r() * spots.length); if (used.has(k)) continue; used.add(k);
      const [x, y] = spots[k], kind = this.pick(['star', 'spark', 'dots', 'swirl', 'ticks']), c = this.pick(this.pal);
      if (kind === 'star') this.loop(star(x, y, 20, 9), { c, w: 4, f: '#FFE27A', smooth: false });
      else if (kind === 'spark') { this.line(x - 18, y, x + 18, y, { c, w: 4 }); this.line(x, y - 18, x, y + 18, { c, w: 4 }); }
      else if (kind === 'dots') for (let q = 0; q < 3; q++) this.circ(x + q * 16 - 16, y + (q % 2) * 8, 3, { c, w: 4 });
      else if (kind === 'swirl') this.curve(Array.from({ length: 14 }, (_, i) => { const a = i * 0.7, r = 3 + i * 1.6; return [x + Math.cos(a) * r, y + Math.sin(a) * r]; }), { c, w: 4 });
      else for (let q = 0; q < 3; q++) { const a = -0.9 + q * 0.6; this.line(x + Math.cos(a) * 10, y + Math.sin(a) * 10, x + Math.cos(a) * 28, y + Math.sin(a) * 28, { c, w: 4 }); }
    }
    return this;
  };
  // a hand-written number that counts up after the pen draws it
  P.counter = function (to, x, y, size, o = {}) {
    const dec = Number.isInteger(to) ? 0 : 1, c = o.c || INK, suffix = o.suffix || '';
    const fmt = (v) => v.toLocaleString('en-US', { minimumFractionDigits: dec, maximumFractionDigits: dec }) + suffix;
    const { size: z } = K.fitText(fmt(to), o.maxW ?? 600, size, 30, 1, 700);
    this.custom((ctx, k, a, boil) => {
      const v = to * (1 - Math.pow(1 - clamp(a / 1.0), 3));
      ctx.font = K.hfont(z, 700); ctx.textAlign = 'center'; ctx.fillStyle = c; ctx.globalAlpha = clamp(a / 0.15);
      ctx.save(); ctx.translate(x + K.noise(boil * 0.7, 3) * 0.8, y + z * 0.36); ctx.rotate(-0.03); ctx.fillText(fmt(v), 0, 0); ctx.restore();
    }, { dur: 0.9, x, y, pen: true });
    return this;
  };

  const T = {};
  // ===== single things =====
  T.icon = (B, L) => { const it = item(L[0] ?? ''); const name = it.icon || guessIcon(L[1]) || 'bulb'; const lab = it.label || str(L[1]);
    if (B.r() < 0.5 || !lab) { B.icon(name, 0, lab ? -50 : 0, lab ? 330 : 400); B.lab(lab, 0, 215, 740, 54); B.extras([[-300, -200], [300, -200], [-300, 60], [300, 60]]); }
    else { const s = B.r() < 0.5 ? -1 : 1; B.icon(name, s * -200, 0, 340); B.lab(lab, s * 190, 0, 380, 56, { rows: 3 }); B.under(s * 190, 80, 260, B.pal[1]); } };
  // tier-2 custom drawing (s6): a planner-made vector drawing in normalised coords (0..1), drawn stroke by stroke with
  // the same wobble/pressure/hand. Format: {id, tags, strokes:[{p:[[x,y]..], c, w, closed, curve, fill}], labels:[{t,x,y,s,c}]}
  let CUR_SEG = null;
  const CUSTOM_BOX = { x0: -420, y0: -270, w: 840, h: 520 };
  function customOk(d) {
    if (!d || !Array.isArray(d.strokes)) return false;
    const S = d.strokes.filter((s) => Array.isArray(s.p) && s.p.length >= 2 && s.p.every((q) => Array.isArray(q) && q.length === 2 && q.every((v) => Number.isFinite(v) && v >= -0.05 && v <= 1.05)));
    return S.length >= 6 && S.length <= 80 ? S : false;
  }
  T.custom = (B, L) => {
    const d = T.custom.seg && T.custom.seg.custom, S = customOk(d); if (!S) return false;
    // fit the strokes' own bbox to the board (keep aspect), centred: small or off-centre drawings come out big and in the middle
    let bx0 = 1, by0 = 1, bx1 = 0, by1 = 0; for (const s of S) for (const q of s.p) { bx0 = Math.min(bx0, q[0]); by0 = Math.min(by0, q[1]); bx1 = Math.max(bx1, q[0]); by1 = Math.max(by1, q[1]); }
    const labs = (d.labels || []).length ? 0.16 : 0, availH = CUSTOM_BOX.h * (1 - labs);
    const k = Math.min(CUSTOM_BOX.w * 0.98 / Math.max(0.05, bx1 - bx0), availH / Math.max(0.05, by1 - by0), CUSTOM_BOX.w * 1.6);
    const cx = (bx0 + bx1) / 2, cy = (by0 + by1) / 2, oy = CUSTOM_BOX.y0 + availH / 2;
    const P = (q) => [(q[0] - cx) * k, oy + (q[1] - cy) * k];
    const LP = (l) => { const [x, y] = P([l.x ?? 0.5, Math.min(by1, l.y ?? by1)]); return [clamp(x, -260, 260), Math.max(y + 40, CUSTOM_BOX.y0 + availH + 30)]; };
    const col = (c) => (typeof c === 'number' ? B.pal[c % B.pal.length] : (typeof c === 'string' && /^#[0-9a-f]{6}$/i.test(c) ? c : INK));
    for (const s of S) {
      const n0 = B.ops.length, pts = s.p.map(P), o = { w: clamp(s.w || 6, 2, 11), c: col(s.c) };
      if (s.closed) { if (s.curve) B.blob(pts, { ...o, f: s.fill != null ? col(s.fill) : undefined }); else B.loop(pts, { ...o, f: s.fill != null ? col(s.fill) : undefined }); }
      else if (s.curve) B.curve(pts, o); else B.poly(pts, o);
      if (s.opt) for (let k = n0; k < B.ops.length; k++) B.ops[k].opt = true; // detail strokes the schedule may skip
    }
    // labels all land in one strip under the drawing, so two with close x overprinted each other: sort by x, push apart, fit the board
    const ls = (d.labels || []).slice(0, 4).filter((l) => l && l.t).map((l) => { const [x, y] = LP(l), t = String(l.t).slice(0, 24), s = clamp(l.s || 50, 28, 90); return { l, t, x, y, s, w: Math.min(420, glen(t) * s * 0.62) }; }).sort((a, b) => a.x - b.x);
    spreadLabels(ls, 40, 400);
    for (const q of ls) B.lab(q.t, q.x, q.y, 420, q.s, { c: q.l.c != null ? col(q.l.c) : INK, weight: 700 });
  };
  // in place: no two labels' [x-w/2, x+w/2] overlap (gap apart), all inside [-lim, lim]; shrinks them when the row is too long
  function spreadLabels(ls, gap, lim) {
    const tot = ls.reduce((a, q) => a + q.w, 0) + gap * Math.max(0, ls.length - 1);
    if (tot > lim * 2) { const f = (lim * 2 - gap * (ls.length - 1)) / (tot - gap * (ls.length - 1)); for (const q of ls) { q.s *= f; q.w *= f; } }
    for (let j = 1; j < ls.length; j++) ls[j].x = Math.max(ls[j].x, ls[j - 1].x + (ls[j - 1].w + ls[j].w) / 2 + gap);
    const over = ls.length ? ls[ls.length - 1].x + ls[ls.length - 1].w / 2 - lim : 0;
    if (over > 0) for (const q of ls) q.x -= over;
    for (let j = 0; j < ls.length; j++) ls[j].x = Math.max(ls[j].x, (j ? ls[j - 1].x + (ls[j - 1].w + ls[j].w) / 2 + gap : -lim + ls[j].w / 2));
  }
  T.custom.spread = spreadLabels;
  T.custom.ok = customOk;
  T.word = (B, L) => { const w = str(L[0]) || '?'; B.lab(w, 0, -20, 780, 110, { weight: 700, c: B.pal[0] }); B.under(0, 85, Math.min(700, 100 + w.length * 40), B.pal[1]); const ic = guessIcon(w); if (ic) B.icon(ic, B.pick([-300, 300]), -190, 130); B.extras([[-330, 170], [330, 170], [0, -210]], 2); };
  T.question = (B, L) => { B.curve([[-60, -120], [-50, -200], [20, -225], [80, -180], [60, -110], [0, -70], [0, 5]], { w: 22, c: B.pal[0] }); B.circ(0, 60, 16, { f: B.pal[0], c: B.pal[0] }); for (const [x, y, s] of [[-260, -120, 0.4], [270, -60, 0.5], [-200, 80, 0.3]]) B.icon('question', x, y, 200 * s); B.lab(str(L[0]), 0, 200, 760, 52); };
  T.warning = (B, L) => { B.loop([[0, -230], [200, 110], [-200, 110]], { f: YEL, w: 9, smooth: false }); B.line(0, -130, 0, 10, { w: 24 }); B.circ(0, 60, 15, { f: INK }); B.lab(str(L[0]), 0, 200, 760, 52, { c: RED }); B.extras([[-300, -150], [300, -150]], 2); };
  T.burst = (B, L) => { const P = []; for (let j = 0; j < 22; j++) { const q = (j / 22) * Math.PI * 2, r = j % 2 ? 210 : 280 + B.rnd(-30, 30); P.push([Math.cos(q) * r * 1.3, Math.sin(q) * r * 0.85]); } B.loop(P, { f: YEL, smooth: false, w: 8 }); B.lab(str(L[0]) || 'ตูม!', 0, -10, 440, 80, { weight: 700, c: RED }); if (L[1]) B.lab(str(L[1]), 0, 90, 400, 38); };
  T.spiral = (B, L) => { B.curve(Array.from({ length: 60 }, (_, i) => { const a = i * 0.42, r = 4 + i * 3.4; return [-170 + Math.cos(a) * r, -30 + Math.sin(a) * r * 0.95]; }), { w: 7, c: B.pal[0] }); B.lab(str(L[0]), 235, -30, 320, 54, { rows: 3 }); B.icon('face-shock', 230, 170, 120); };
  const qmark = (B, x, y, s, c) => { for (const dx of [0, 46 * s]) { B.circ(x + dx, y, 13 * s, { f: c, c, w: 5 }); B.curve([[x + dx + 12 * s, y], [x + dx + 8 * s, y + 28 * s], [x + dx - 10 * s, y + 44 * s]], { c, w: 7 }); } };
  T.quote = (B, L) => { qmark(B, -360, -190, 1.3, B.pal[0]); B.lab(str(L[0]), 0, -30, 640, 56, { rows: 3 }); B.at(330, 120, 1, Math.PI, () => qmark(B, 0, 0, 1.3, B.pal[0])); if (L[1]) { B.line(80, 175, 140, 175, { w: 5 }); B.lab(str(L[1]), 150, 175, 360, 36, { align: 'left' }); } };
  // ===== numbers & charts =====
  T.number = (B, L) => { const v = num(L[0]); if (!isFinite(v)) return T.word(B, L); const unit = str(L[1]), lab = str(L[2]); const ic = guessIcon(lab + ' ' + unit);
    const side = ic && B.r() < 0.6;
    if (lab) B.lab(lab, side ? 120 : 0, -200, side ? 520 : 760, 44);
    B.counter(v, side ? 120 : 0, -40, 170, { c: B.pal[0], maxW: side ? 520 : 760 });
    B.under(side ? 120 : 0, 70, side ? 420 : 520, B.pal[1]);
    if (unit) B.lab(unit, side ? 120 : 0, 140, 520, 56);
    if (side) B.icon(ic, -270, -20, 220); else B.extras([[-330, -60], [330, -60], [-300, 160], [300, 160]], 2); };
  T.ratio = (B, L) => { const a = Math.max(1, Math.round(num(L[0]) || 1)), n = clamp(Math.round(num(L[1]) || 10), a + 1, 20); const cols = n > 10 ? 10 : n, rows = Math.ceil(n / cols), sz = Math.min(150, 760 / cols);
    for (let j = 0; j < n; j++) { const x = (j % cols - (cols - 1) / 2) * sz, y = -60 + Math.floor(j / cols) * sz * 1.35 - (rows - 1) * sz * 0.7, on = j < a, c = on ? B.pal[2] : INK;
      B.at(x, y, sz / 85, 0, () => { B.circ(0, -40, 12, { f: on ? B.pal[2] : null, c, w: 5 }); B.line(0, -26, 0, 10, { c, w: 5.5 }); B.line(-17, -14, 17, -12, { c, w: 5 }); B.poly([[-14, 42], [0, 10], [14, 42]], { c, w: 5.5 }); }); }
    B.lab(`${a} ใน ${n}`, 0, 100, 600, 72, { weight: 700, c: B.pal[2] }); B.lab(str(L[2]), 0, 195, 760, 44); };
  T.bars = (B, L) => { const D = L.map((x) => (Array.isArray(x) ? x : String(x).split(/[:=]/))).map(([l, v]) => ({ l: str(l), v: num(v) })).filter((p) => isFinite(p.v)).slice(0, 5); if (D.length < 2) return T.number(B, [L[0], '', '']);
    const n = D.length, w = Math.min(130, 640 / n), gap = (720 - n * w) / (n + 1), max = Math.max(...D.map((p) => p.v)) || 1, base = 160, H = 300;
    B.line(-380, base, 380, base, { w: 7 }); B.line(-370, base, -370, -220, { w: 6 });
    D.forEach((p, j) => { const x = -360 + gap + w / 2 + j * (w + gap), h = Math.max(14, (p.v / max) * H), c = B.pal[j % 4];
      B.stroke([[x - w / 2, base], [x - w / 2, base - h], [x + w / 2, base - h], [x + w / 2, base]], { w: 6, speed: 1100 }); B.fillPts([[x - w / 2, base], [x - w / 2, base - h], [x + w / 2, base - h], [x + w / 2, base]], c);
      B.lab(String(p.v), x, base - h - 28, w + gap, 38, { weight: 700 }); B.lab(p.l, x, base + 48, w + gap - 30, 34, { rows: 2 }); });
    if (D[n - 1].v !== D[0].v) { const up = D[n - 1].v > D[0].v; B.arrow(-280, up ? -235 : -265, 260, up ? -268 : -232, { c: up ? GREEN : RED, w: 6, dash: true, bend: 0.06, head: 20 }); } };
  T.percent = (B, L) => { const p = clamp((num(L[0]) || 50) / 100, 0.02, 1), cx = B.r() < 0.5 ? -170 : 0, R = cx ? 170 : 150; const cy = cx ? 0 : -110;
    B.circ(cx, cy, R, { w: 8 }); const P = [[cx, cy]]; for (let j = 0; j <= 40; j++) { const q = -Math.PI / 2 + p * Math.PI * 2 * (j / 40); P.push([cx + Math.cos(q) * R, cy + Math.sin(q) * R]); }
    B.stroke([[cx, cy - R], [cx, cy], P[P.length - 1]], { w: 6 }); B.fillPts(P, B.pal[0]);
    B.counter(num(L[0]) || 50, cx ? 200 : 0, cx ? -40 : 125, cx ? 120 : 96, { suffix: '%', c: B.pal[0], maxW: 360 }); B.lab(str(L[1]), cx ? 200 : 0, cx ? 90 : 235, cx ? 400 : 760, cx ? 42 : 40, { rows: cx ? 3 : 1 }); };
  T.trend = (B, L) => { const up = !/ลด|down|ต่ำ/i.test(str(L)) ; const pts = []; for (let j = 0; j <= 7; j++) { const x = -330 + j * 90, base = up ? 120 - j * 40 : -150 + j * 38; pts.push([x, base + (j % 2 ? -25 : 20) * (j > 0 && j < 7 ? 1 : 0)]); }
    B.line(-370, 170, 380, 170, { w: 7 }); B.line(-370, 170, -370, -230, { w: 6 }); B.poly(pts, { w: 8, c: up ? GREEN : RED, speed: 900 }); B.arrow(...pts[6], pts[7][0] + 20, pts[7][1] + (up ? -20 : 20), { w: 8, c: up ? GREEN : RED, bend: 0 });
    B.lab(str(L[0]), up ? -120 : 120, up ? -170 : 120, 420, 48, { c: up ? GREEN : RED }); if (L[1]) B.lab(str(L[1]), 0, 230, 760, 40); };
  T.meter = (B, L) => { const p = clamp((num(L[0]) || 70) / 100); const R = 230, cy = 90;
    B.stroke(K.ellPts(0, cy, R, R, Math.PI, Math.PI, 30), { w: 9 }); [[0, 0.33, GREEN], [0.33, 0.66, YEL], [0.66, 1, RED]].forEach(([a, b, c]) => { const P = []; for (let j = 0; j <= 12; j++) { const q = Math.PI + Math.PI * (a + (b - a) * (j / 12)); P.push([Math.cos(q) * R, cy + Math.sin(q) * R]); } for (let j = 12; j >= 0; j--) { const q = Math.PI + Math.PI * (a + (b - a) * (j / 12)); P.push([Math.cos(q) * (R - 60), cy + Math.sin(q) * (R - 60)]); } B.fillPts(P, c); });
    B.custom((ctx, k, a) => { const q = Math.PI + Math.PI * p * (1 - Math.pow(1 - clamp(a / 1.1), 3)) + Math.sin(a * 9) * 0.02 * clamp(a / 1.1); ctx.strokeStyle = INK; ctx.lineCap = 'round'; ctx.lineWidth = 10; ctx.beginPath(); ctx.moveTo(0, cy); ctx.lineTo(Math.cos(q) * (R - 30), cy + Math.sin(q) * (R - 30)); ctx.stroke(); ctx.fillStyle = INK; ctx.beginPath(); ctx.arc(0, cy, 16, 0, 7); ctx.fill(); }, { dur: 1.0, x: 0, y: cy });
    B.lab(str(L[1]) || `${Math.round(p * 100)}%`, 0, 190, 760, 50); };
  T.thermo = (B, L) => { const p = clamp((num(L[0]) || 70) / 100); B.rect(-150, -40, 80, 360, { r: 40, style: 'loop', f: '#FFFFFF' }); B.circ(-150, 170, 62, { f: RED }); B.custom((ctx, k, a) => { const h = 330 * p * (1 - Math.pow(1 - clamp(a / 1.2), 2)); ctx.fillStyle = RED; ctx.globalAlpha = 0.85; ctx.beginPath(); ctx.roundRect(-172, 130 - h, 44, h + 10, 20); ctx.fill(); }, { dur: 1.2, x: -150, y: 100 });
    for (let j = 0; j < 7; j++) B.line(-105, -190 + j * 45, -80, -190 + j * 45, { w: 4 }); B.lab(str(L[1]) || String(L[0] ?? ''), 140, -60, 440, 64, { weight: 700, c: RED, rows: 2 }); if (L[2]) B.lab(str(L[2]), 140, 80, 440, 42, { rows: 3 }); B.icon(p > 0.6 ? 'face-sick' : 'face-happy', 140, 200, 110); };
  // ===== flows & relations =====
  T.arrow = (B, L) => { const a = item(L[0] ?? ''), b = item(L[1] ?? ''), via = str(L[2]); const vert = B.r() < 0.3;
    if (vert) { B.it(a, 0, -170, 150, 600); B.arrow(0, -60, 0, 60, { w: 9, c: B.pal[1], bend: B.rnd(-0.4, 0.4) }); if (via) B.lab(via, 170, 0, 260, 36, { c: B.pal[1] }); B.it(b, 0, 190, 150, 600); }
    else { B.it(a, -250, -20, 220, 300); B.arrow(-110, -40, 110, -40, { w: 9, c: B.pal[1], bend: B.rnd(-0.35, 0.35) }); if (via) B.lab(via, 0, -130, 260, 36, { c: B.pal[1] }); B.it(b, 250, -20, 220, 300); } };
  T.cause = (B, L) => { const it = L.slice(0, 3).map((x) => item(x)), n = it.length || 1; const vert = n === 3 || B.r() < 0.5;
    const anyIc = it.some((q) => q.icon); it.forEach((x, j) => { if (vert) { const y = -190 + j * (n === 3 ? 190 : 260), ic = anyIc; B.box(ic ? 70 : 0, y, ic ? 600 : 700, 120, { f: SOFTS[(B.sd + j) % 6] }); if (x.icon) B.icon(x.icon, -300, y, 110); B.lab(x.label, ic ? 70 : 0, y, ic ? 560 : 660, 44); if (j < n - 1) B.arrow(0, y + 62, 0, y + (n === 3 ? 128 : 198), { w: 7, c: B.pal[0], bend: 0 }); }
      else { const xx = -210 + j * 420; B.box(xx, 0, 330, 260, { f: SOFTS[(B.sd + j) % 6] }); B.it(x, xx, 0, 120, 300, { ls: 40 }); if (j < n - 1) B.arrow(xx + 170, 0, xx + 250, 0, { w: 8, c: B.pal[0] }); } });
  };
  T.steps = (B, L) => { const it = L.slice(0, 4).map((x) => item(x)), n = it.length || 1, mode = B.pick(['row', 'row', 'zig', 'list']);
    it.forEach((x, j) => { let cx, cy;
      if (mode === 'list') { cy = -210 + j * (480 / Math.max(1, n - 1 || 1)) * (n > 1 ? 1 : 0); B.circ(-330, cy, 34, { f: B.pal[j % 4] }); B.lab(String(j + 1), -330, cy, 50, 40, { weight: 700, c: '#FFFFFF' }); if (x.icon) B.icon(x.icon, -225, cy, 90); B.lab(x.label, x.icon ? -160 : -270, cy, 560, 44, { rows: 1, align: 'left' }); return; }
      cx = n === 1 ? 0 : -300 + (600 * j) / (n - 1); cy = mode === 'zig' ? (j % 2 ? 60 : -90) : -40;
      B.circ(cx, cy - 120, 34, { f: B.pal[j % 4] }); B.lab(String(j + 1), cx, cy - 120, 50, 40, { weight: 700, c: '#FFFFFF' });
      B.it(x.icon ? x : { label: x.label, icon: null }, cx, cy + 20, 120, 600 / Math.max(2, n) + 20, { ls: 36 });
      if (j < n - 1) { const nx = -300 + (600 * (j + 1)) / (n - 1), ny = mode === 'zig' ? ((j + 1) % 2 ? 60 : -90) : -40; B.arrow(cx + 45, cy - 120, nx - 45, ny - 120, { w: 6, c: INK, bend: 0.2, head: 20 }); } }); };
  T.cycle = (B, L) => { const it = L.slice(0, 4).map((x) => item(x)), n = Math.max(2, it.length), R = 205;
    it.forEach((x, j) => { const q = -Math.PI / 2 + (j / n) * Math.PI * 2, x0 = Math.cos(q) * R * 1.35, y0 = Math.sin(q) * R; B.box(x0, y0, 250, 96, { kind: B.pick(['round', 'box']), f: SOFTS[(B.sd + j) % 6] }); B.lab(x.label, x0, y0, 230, 36); const q2 = q + (Math.PI * 2) / n; B.arrow(Math.cos(q + 0.42) * R * 1.12, Math.sin(q + 0.42) * R * 0.92, Math.cos(q2 - 0.42) * R * 1.12, Math.sin(q2 - 0.42) * R * 0.92, { w: 6, c: B.pal[1], bend: -0.25, head: 22 }); });
    B.icon('gear', 0, 0, 90); };
  T.compare = (B, L) => { const a = item(L[0] ?? ''), b = item(L[1] ?? ''), na = str(L[2]), nb = str(L[3]); const vs = B.r() < 0.6;
    for (const [x, it, note, j] of [[-210, a, na, 0], [210, b, nb, 1]]) { B.box(x, 0, 380, 500, { kind: B.pick(['box', 'round']), f: SOFTS[(B.sd + j * 3) % 6] }); if (it.icon) B.icon(it.icon, x, -120, 150); B.lab(it.label, x, it.icon ? 20 : -60, 340, 48, { weight: 700 }); if (note) B.lab(note, x, it.icon ? 130 : 80, 330, 34, { rows: 3 }); }
    if (vs) { B.circ(0, 0, 46, { f: YEL }); B.lab('VS', 0, 0, 70, 40, { weight: 700 }); } else B.arrow(-30, 0, 30, 0, { w: 8, bend: 0 }); };
  T.beforeafter = (B, L) => { const a = item(L[0] ?? 'ก่อน'), b = item(L[1] ?? 'หลัง'); B.lab('ก่อน', -230, -230, 200, 40, { c: GREY }); B.lab('หลัง', 230, -230, 200, 40, { c: GREEN });
    B.icon(a.icon || 'face-sad', -230, -50, 230); B.lab(a.label, -230, 140, 340, 42); B.arrow(-80, -50, 80, -50, { w: 10, c: B.pal[1] }); B.icon(b.icon || 'face-happy', 230, -50, 230); B.lab(b.label, 230, 140, 340, 42); B.under(230, 190, 220, GREEN); };
  T.cross = (B, L) => { const a = item(L[0] ?? ''), b = item(L[1] ?? ''); const ya = -130, yb = 130;
    if (a.icon) B.icon(a.icon, -240, ya, 120); B.lab(a.label, a.icon ? 60 : 0, ya, 520, 60, { c: GREY });
    B.line(-300, ya - 50, 300, ya + 40, { w: 13, c: RED, speed: 2600 }); B.line(300, ya - 50, -300, ya + 40, { w: 13, c: RED, speed: 2600 });
    B.poly([[-300, yb], [-270, yb + 32], [-210, yb - 40]], { w: 12, c: GREEN }); if (b.icon) B.icon(b.icon, -110, yb, 120); B.lab(b.label, b.icon ? 140 : 40, yb, 460, 60, { weight: 700 }); B.under(b.icon ? 140 : 40, yb + 55, 360, GREEN); };
  T.balance = (B, L) => { const a = item(L[0] ?? ''), b = item(L[1] ?? ''), tilt = 0.2; B.loop([[0, 60], [-55, 170], [55, 170]], { f: GREY, smooth: false });
    B.at(0, 60, 1, -tilt, () => { B.line(-340, 0, 340, 0, { w: 10 }); for (const [x, it, j] of [[-260, a, 0], [260, b, 1]]) { B.line(x, 0, x, -40, { w: 5 }); B.box(x, -105, 190, 120, { f: SOFTS[(B.sd + j * 2) % 6], kind: 'box' }); if (it.icon) B.icon(it.icon, x, -110, 90); else B.lab(it.label, x, -105, 170, 38); } });
    B.lab(a.label && a.icon ? a.label : '', -270, -90, 260, 36); B.lab(b.label && b.icon ? b.label : '', 240, -200, 260, 36); B.lab(str(L[2]), 0, 240, 700, 44, { c: B.pal[0] }); };
  T.equation = (B, L) => { const it = L.slice(0, 3).map((x) => item(x)); const xs = it.length === 2 ? [-210, 210] : [-300, 0, 300], big = it.length === 2 ? 240 : 180;
    it.forEach((x, j) => { B.it(x, xs[j], -10, big, (it.length === 2 ? 330 : 240) - (j && j === it.length - 1 ? 50 : 0), { ls: 40 }); if (j < it.length - 1) B.lab(j === it.length - 2 ? '=' : '+', (xs[j] + xs[j + 1]) / 2, -40, 60, 90, { weight: 700, c: B.pal[1] }); }); const lx = xs[it.length - 1]; if (it.length > 1) B.ell(lx, -10, big * 0.75, big * 0.95, { c: RED, w: 6 }); };
  T.flow = (B, L) => { const s = str(L[0]), q = str(L[1]), y = item(L[2] ?? 'ใช่'), n = item(L[3] ?? 'ไม่');
    B.box(0, -230, 420, 80, { kind: 'round' }); B.lab(s, 0, -230, 390, 36); B.arrow(0, -188, 0, -140, { w: 6, bend: 0, head: 18 });
    B.loop([[0, -135], [210, -45], [0, 45], [-210, -45]], { f: '#FFF1B8', smooth: false }); B.lab(q, 0, -45, 280, 34);
    B.arrow(-210, -45, -290, 70, { w: 6, c: GREEN, head: 18 }); B.lab('ใช่', -290, -75, 80, 30, { c: GREEN }); B.arrow(210, -45, 290, 70, { w: 6, c: RED, head: 18 }); B.lab('ไม่', 290, -75, 80, 30, { c: RED });
    B.box(-260, 165, 300, 150, { f: '#D6F0DF' }); B.it(y, -260, 165, 70, 270, { ls: 32 }); B.box(260, 165, 300, 150, { f: '#F9D6D7' }); B.it(n, 260, 165, 70, 270, { ls: 32 }); };
  T.mindmap = (B, L) => { const c = item(L[0] ?? ''), it = L.slice(1, 6).map((x) => item(x)), n = it.length || 1;
    B.ell(0, 0, 160, 80, { f: '#FFF1B8', w: 7 }); B.lab(c.label, 0, 0, 270, 42, { weight: 700 });
    it.forEach((x, j) => { const q = -Math.PI / 2 + (j / n) * Math.PI * 2 + B.rnd(-0.15, 0.15), ex = Math.cos(q) * 330, ey = Math.sin(q) * 210; B.curve([[Math.cos(q) * 160, Math.sin(q) * 80], [Math.cos(q) * 230 + B.rnd(-20, 20), Math.sin(q) * 140], [ex - Math.cos(q) * 125, ey - Math.sin(q) * 75]], { w: 6, c: B.pal[j % 4] });
      if (x.icon) B.icon(x.icon, ex, ey - 52, 70); B.lab(x.label, ex, x.icon ? ey + 30 : ey, 220, 38, { c: INK }); }); };
  T.venn = (B, L) => { const a = str(L[0]), b = str(L[1]), mid = str(L[2]); B.circ(-115, -20, 195, { c: B.pal[0], w: 7, f: B.pal[0] }); B.circ(115, -20, 195, { c: B.pal[1], w: 7, f: B.pal[1] });
    B.lab(a, -200, -30, 160, 38); B.lab(b, 200, -30, 160, 38); if (mid) { B.line(0, 140, 0, 220, { w: 5 }); B.lab(mid, 0, 265, 560, 38, { weight: 700 }); } };
  T.pyramid = (B, L) => { const it = L.slice(0, 4).map((x) => item(x, false)), n = Math.max(2, it.length), top = -250, bot = 230, H = (bot - top) / n;
    B.loop([[0, top], [330, bot], [-330, bot]], { w: 8, smooth: false }); it.forEach((x, j) => { const y0 = top + j * H, y1 = y0 + H, w0 = (330 * (y0 - top)) / (bot - top), w1 = (330 * (y1 - top)) / (bot - top); if (j) B.line(-w0, y0, w0, y0, { w: 6 }); B.fillPts([[-w0, y0], [w0, y0], [w1, y1], [-w1, y1]], B.pal[j % 4], { a: 0.4 }); if (j) B.lab(x.label, 0, y0 + H * 0.6, Math.max(120, w1 * 1.5), 38); else { const yy = y0 + H * 0.65; B.line(w1 * 0.55, yy, 150, yy, { w: 5 }); B.lab(x.label, 285, yy, 260, 36, { rows: 2 }); } }); };
  T.funnel = (B, L) => { const it = L.slice(0, 4).map((x) => item(x, false)); B.poly([[-330, -230], [330, -230], [70, 120], [70, 230], [-70, 230], [-70, 120], [-330, -230]], { w: 8 }); B.fillPts([[-330, -230], [330, -230], [70, 120], [-70, 120]], B.pal[0], { a: 0.3 });
    it.slice(0, 3).forEach((x, j) => B.lab(x.label, 0, -180 + j * 95, 520 - j * 150, 38)); if (it[3]) B.lab(it[3].label, 230, 190, 260, 40, { c: B.pal[2], weight: 700 }); };
  T.layers = (B, L) => { const it = L.slice(0, 5).map((x) => item(x, false)), n = Math.max(2, it.length), H = 460 / n; const cols = ['#BFE3FF', '#7FC1F2', '#3E8EDE', '#2A5F9E', '#1F3F6B'];
    it.forEach((x, j) => { const y = -230 + j * H; B.curve(Array.from({ length: 9 }, (_, i) => [-400 + i * 100, y + H + Math.sin(i * 1.3 + j) * 10]), { w: 6 }); B.fillPts([[-400, y + 4], [400, y + 4], [400, y + H], [-400, y + H]], cols[(j + (n < 4 ? 1 : 0)) % 5], { a: 0.55 }); B.lab(x.label, 0, y + H / 2, 600, Math.min(44, H * 0.45), { c: j > 2 ? '#FFFFFF' : INK }); }); };
  T.timeline = (B, L) => { const D = L.slice(0, 4).map((x) => (Array.isArray(x) ? x : String(x).split(/[:=]/))).map(([a, b]) => [str(a), str(b)]); const n = Math.max(1, D.length);
    B.arrow(-390, 0, 400, 0, { w: 8, bend: 0 }); D.forEach(([yr, ev], j) => { const x = n === 1 ? 0 : -310 + (620 * j) / (n - 1), up = j % 2 === 0; B.circ(x, 0, 16, { f: B.pal[j % 4] }); B.lab(yr, x, up ? -60 : 60, 200, 46, { weight: 700, c: B.pal[j % 4] }); const ic = guessIcon(ev); if (ic) B.icon(ic, x, up ? -170 : 170, 90); B.lab(ev, x, up ? (ic ? -250 : -140) : (ic ? 250 : 140), 220, 32, { rows: 2 }); }); };
  // list/checklist (s6): text size from the item count, the whole block centred on the board (short items no longer sit small at the left)
  const glen = (s) => [...String(s || '')].filter((c) => !/[\u0E31\u0E34-\u0E3A\u0E47-\u0E4E]/.test(c)).length;
  const listBlock = (it, lead) => { const n = it.length || 1, size = n <= 3 ? 72 : n === 4 ? 60 : 50, gap = Math.min(170, 500 / n);
    const tw = Math.min(600, Math.max(...it.map((x) => glen(x.label) * size * 0.56), 160)), x0 = -(lead + tw) / 2; return { n, size, gap, x0, tw }; };
  T.checklist = (B, L) => { const it = L.slice(0, 4).map((x) => item(x)), lead = it.some((x) => x.icon) ? 210 : 120, { n, size, gap, x0, tw } = listBlock(it, lead);
    it.forEach((x, j) => { const y = -((n - 1) * gap) / 2 + j * gap, bx = x0 + 30; B.rect(bx, y, 64, 64, { r: 6, style: 'cross' }); B.poly([[bx - 22, y - 4], [bx - 2, y + 20], [bx + 38, y - 32]], { w: 10, c: GREEN }); if (x.icon) B.icon(x.icon, bx + 115, y, 80); B.lab(x.label, x0 + lead, y, 400 - (x0 + lead), size, { align: 'left', rows: 1 }); }); };
  T.list = (B, L) => { const it = L.slice(0, 5).map((x) => item(x)), lead = it.some((x) => x.icon) ? 130 : 70, { n, size, gap, x0, tw } = listBlock(it, lead);
    it.forEach((x, j) => { const y = -((n - 1) * gap) / 2 + j * gap; if (x.icon) B.icon(x.icon, x0 + 45, y, 90); else B.circ(x0 + 20, y, 15, { f: B.pal[j % 4] }); B.lab(x.label, x0 + lead, y, 400 - (x0 + lead), size, { align: 'left', rows: 1 }); }); };
  T.proscons = (B, L, good, bad) => { if (typeof good !== 'string') good = 'ข้อดี'; if (typeof bad !== 'string') bad = 'ข้อเสีย'; const sp = (x) => (Array.isArray(x) ? x : String(x ?? '').split(/\s*[,،、;]\s*/)).filter(Boolean).slice(0, 3);
    const A = sp(L[0]), Bb = sp(L[1]); B.line(0, -240, 0, 250, { w: 6 }); B.lab(good, -210, -220, 300, 50, { weight: 700, c: GREEN }); B.lab(bad, 210, -220, 300, 50, { weight: 700, c: RED }); B.line(-380, -170, 380, -170, { w: 6 });
    A.forEach((x, j) => { const y = -90 + j * 120; B.poly([[-375, y], [-355, y + 20], [-320, y - 25]], { w: 8, c: GREEN }); B.lab(str(x), -180, y, 270, 36, { rows: 2 }); });
    Bb.forEach((x, j) => { const y = -90 + j * 120; B.line(35, y - 20, 70, y + 20, { w: 8, c: RED }); B.line(70, y - 20, 35, y + 20, { w: 8, c: RED }); B.lab(str(x), 235, y, 270, 36, { rows: 2 }); }); };
  T.dodont = (B, L) => { const a = item(L[0] ?? ''), b = item(L[1] ?? ''); for (const [x, it, ok] of [[-210, a, 1], [210, b, 0]]) { B.box(x, 20, 380, 470, { kind: 'box', f: ok ? '#D6F0DF' : '#F9D6D7' }); B.icon(ok ? 'check' : 'cross', x - 125, -160, 64); B.lab(ok ? 'ควรทำ' : 'ไม่ควรทำ', x + 30, -160, 250, 44, { weight: 700, c: ok ? GREEN : RED }); if (it.icon) B.icon(it.icon, x, -10, 150); B.lab(it.label, x, it.icon ? 140 : 20, 330, 40, { rows: 3 }); } };
  T.podium = (B, L) => { const it = L.slice(0, 3).map((x) => item(x)); const pos = [[0, -20, 230, 1], [-250, 40, 170, 2], [250, 80, 130, 3]];
    pos.forEach(([x, y, h, r], j) => { const x0 = x - 120; B.rect(x, 230 - h / 2, 240, h, { r: 4, style: 'cross', f: [YEL, '#D5D8DE', '#E5B07A'][j] }); B.lab(String(r), x, 230 - h / 2, 80, 70, { weight: 700 }); const t = it[j]; if (t) { if (t.icon) B.icon(t.icon, x, 230 - h - 80, 110); B.lab(t.label, x, 230 - h - (t.icon ? 165 : 40), 230, 34); } }); };
  T.target = (B, L) => { for (const [r, c] of [[210, RED], [140, '#FFFFFF'], [70, RED]]) B.circ(-120, 0, r, { f: c, w: 6 }); B.arrow(280, -200, -105, -10, { w: 9, c: BROWN, bend: 0, head: 30 }); B.lab(str(L[0]), 240, 150, 300, 44, { rows: 3 }); };
  T.calendar = (B, L) => { const day = String(num(L[0]) || ''), txt = str(L[1]); B.rect(-150, 0, 380, 420, { r: 12, f: '#FFFFFF', style: 'loop' }); B.fillPts([[-340, -210], [40, -210], [40, -130], [-340, -130]], RED); for (const x of [-260, -40]) B.line(x, -235, x, -185, { w: 9 });
    B.lab(str(L[2]) || 'วันที่', -150, -170, 330, 40, { c: '#FFFFFF', weight: 700 }); B.lab(day || str(L[0]), -150, 30, 340, 150, { weight: 700 }); B.ell(-150, 30, 130, 100, { c: RED, w: 8 }); B.lab(txt, 230, 0, 300, 44, { rows: 3 }); };
  // ===== people & scenes =====
  T.scene = (B, L) => { const it = item(L[0] ?? ''), name = I[it.icon] ? it.icon : guessIcon(L[1]) || 'person', lab = it.label || str(L[1]);
    B.line(-380, 150, 380, 150 + B.rnd(-6, 6), { w: 6, c: GREY }); if (/run|walk|hello|cheer|person/.test(name)) { B.icon('sun', 300, -200, 110); B.icon('cloud', -280, -190, 120); B.icon('tree', -300, 50, 170); }
    if (/sleep|sick/.test(name)) B.icon('moon', 300, -200, 110); if (/doctor|patient/.test(name)) B.icon('hospital', -310, 0, 160);
    B.icon(name, 30, 0, 300, { rot: 0 }); B.lab(lab, 0, 225, 760, 48); };
  T.speech = (B, L) => { const a = str(L[0]), b = str(L[1]); IC.fig(B, { x: -300, y: 200, s: 1.5, pose: IC.POSES.point }); IC.fig(B, { x: 300, y: 200, s: 1.5, pose: IC.POSES.stand, face: b ? 'happy' : 'shock' });
    B.blob([[-400, -265], [60, -270], [65, -140], [-200, -140], [-280, -60], [-250, -140], [-400, -145]], { f: '#FFFFFF' }); B.lab(a, -170, -205, 420, 38, { rows: 2 });
    if (b) { B.blob([[-60, -110], [400, -115], [405, 10], [330, 10], [300, 75], [260, 10], [-60, 12]], { f: '#FFF1B8' }); B.lab(b, 170, -50, 420, 38, { rows: 2 }); } };
  T.thought = (B, L) => { const it = L.slice(0, 3).map((x) => item(x)); IC.fig(B, { x: -300, y: 140, s: 1.2, pose: IC.POSES.think }); B.circ(-220, 10, 12, { w: 5 }); B.circ(-180, -40, 20, { w: 5 });
    B.blob(Array.from({ length: 16 }, (_, i) => { const q = (i / 16) * Math.PI * 2, k = i % 2 ? 1 : 1.1; return [100 + Math.cos(q) * 235 * k, -95 + Math.sin(q) * 115 * k]; }), { f: '#FFFFFF', w: 7 }); it.forEach((x, j) => { const xx = it.length === 1 ? 100 : 10 + j * (200 / Math.max(1, it.length - 1)); if (x.icon) B.icon(x.icon, xx, -165, 70); B.lab(x.label, xx, x.icon ? -50 : -100, 165, 34); }); };
  T.body = (B, L) => { const it = item(L[0] ?? ''), lab = it.label || str(L[1]); const organ = I[it.icon] ? it.icon : guessIcon(L[0]) || 'heart'; const SPOT = { brain: [0, -215, 70], eye: [0, -205, 40], heart: [12, -75, 50], lungs: [0, -80, 90], stomach: [18, 0, 60], liver: [-25, -15, 60], kidney: [28, 30, 45], intestine: [0, 60, 75], bone: [0, 120, 60], blood: [0, -40, 40] };
    const [ox, oy, os] = SPOT[organ] || [0, -60, 60];
    B.blob([[0, -275], [45, -250], [50, -195], [25, -165], [110, -140], [150, -40], [140, 40], [100, -60], [95, 60], [80, 250], [20, 250], [0, 100], [-20, 250], [-80, 250], [-95, 60], [-100, -60], [-140, 40], [-150, -40], [-110, -140], [-25, -165], [-50, -195], [-45, -250]].map(([x, y]) => [x - 140, y + 10]), { f: '#FCE3CC', w: 6.5 });
    B.icon(organ, ox - 140, oy + 10, os * 2.1); B.ell(ox - 140, oy + 10, os * 1.25, os * 1.15, { c: RED, w: 6 }); B.arrow(ox - 140 + os * 1.3, oy + 10, 120, -20, { w: 6, c: RED, bend: -0.2 }); B.lab(lab || organ, 270, -20, 300, 48, { rows: 3, weight: 700 }); };
  T.spread = (B, L) => { const n = clamp(Math.round(num(L[1]) || 4), 2, 6); IC.fig(B, { x: -300, y: 60, s: 1.1, face: 'sick', pose: IC.POSES.cough });
    for (let j = 0; j < n; j++) { const y = -200 + (j * 400) / (n - 1), x = 260; B.arrow(-220, 0, x - 60, y, { w: 5, c: RED, bend: B.rnd(-0.2, 0.2), head: 18, dash: B.r() < 0.5 }); B.circ(x, y - 20, 18, { f: '#CDEBC0' }); B.curve([[x - 22, y + 30], [x, y], [x + 22, y + 30]], { w: 5 }); }
    B.icon('virus', -60, -170, 80); B.lab(str(L[0]), -200, 220, 400, 40, { c: RED }); };
  T.shield = (B, L) => { B.blob([[0, -230], [170, -170], [160, 40], [0, 200], [-160, 40], [-170, -170]], { f: '#BFE3FF', w: 9 }); B.poly([[-70, -10], [-15, 50], [80, -80]], { w: 16, c: GREEN });
    for (const [x, y] of [[-320, -150], [310, -110], [-300, 120], [320, 150]]) { B.icon('virus', x, y, 90); B.arrow(x * 0.8, y * 0.8, x * 0.62, y * 0.62, { w: 5, c: RED, head: 16, bend: 0 }); } B.lab(str(L[0]), 0, 255, 760, 42); };
  T.magnify = (B, L) => { const it = item(L[0] ?? ''), ic = it.icon || 'bacteria'; B.circ(-60, -30, 200, { f: '#EAF4FF', w: 10 }); B.line(80, 110, 230, 250, { w: 28, c: BROWN }); B.icon(ic, -60, -30, 260); B.lab(it.label || str(L[1]), 270, -150, 280, 44, { rows: 3 }); B.extras([[220, 0]], 1); };
  T.zoomin = (B, L) => { const a = item(L[0] ?? ''), b = item(L[1] ?? ''); B.icon(a.icon || 'person', -260, 40, 260); B.circ(-215, -20, 40, { c: RED, w: 6 }); B.line(-185, -50, 70, -230, { w: 4, c: GREY }); B.line(-185, 10, 70, 170, { w: 4, c: GREY });
    B.circ(220, -30, 200, { f: '#FFFFFF', w: 8 }); B.icon(b.icon || 'virus', 220, -40, 230); B.lab(b.label || a.label, 220, 225, 380, 38); if (a.label && b.label) B.lab(a.label, -260, 225, 300, 36); };
  T.path = (B, L) => { const it = L.slice(0, 4).map((x) => item(x)), n = Math.max(2, it.length); const road = Array.from({ length: 9 }, (_, i) => [-360 + i * 88, 190 - i * 48 + Math.sin(i * 1.25) * 45]);
    const P = K.spline(road, false, 10); for (let q = 0; q < P.length - 6; q += 12) B.stroke(P.slice(q, q + 7), { w: 7, c: B.pal[0], gap: 0.01 }); B.icon('trophy', 380, -235, 90, { rot: 0 });
    it.forEach((x, j) => { const p = road[Math.round((j * 7) / (n - 1))]; B.icon('flag', p[0] + 12, p[1] - 50, 75, { rot: 0 }); B.lab(x.label, p[0], p[1] + 45, 200, 34); }); };
  T.notes = (B, L) => { const it = L.slice(0, 3).map((x) => item(x)), n = Math.max(1, it.length); it.forEach((x, j) => { const cx = n === 1 ? 0 : -270 + (540 * j) / (n - 1), cy = (j % 2 ? 40 : -40); B.at(cx, cy, 1, B.rnd(-0.1, 0.1), () => { B.box(0, 0, 250, 250, { kind: 'sticky', f: ['#FFF07A', '#FFC6D9', '#C6F1FF'][j % 3] }); if (x.icon) B.icon(x.icon, 0, -50, 80); B.lab(x.label, 0, x.icon ? 55 : 0, 220, 36, { rows: 3 }); }); }); };
  // icons (2026-10-31d): bigger and centred so 2-3 icons fill the board (the closing board too); 3 icons sit in a shallow arc
  T.icons = (B, L) => { const it = L.slice(0, 4).map((x) => item(x)), n = Math.max(1, it.length); const grid = n === 4 && B.r() < 0.5;
    const size = grid ? 190 : [0, 320, 270, 235, 175][n], span = n === 3 ? 640 : n === 2 ? 440 : 660;
    it.forEach((x, j) => { const cx = grid ? (j % 2 ? 210 : -210) : n === 1 ? 0 : -span / 2 + (span * j) / (n - 1), cy = grid ? (j < 2 ? -135 : 125) : (n === 3 && j === 1 ? -45 : -5);
      const k0 = B.ops.length; B.it(x.icon ? x : { ...x, icon: 'bulb' }, cx, cy, size, grid ? 380 : Math.min(400, 820 / n), { ls: n >= 3 ? 40 : 46, weight: 700 });
      for (let k = k0; k < B.ops.length; k++) if (B.ops[k].type === 'f') B.ops[k].opt = true; }); // colour fills may be skipped when time is short (outlines + labels always drawn)
    if (!grid && n <= 3) B.extras([[-380, -220], [380, -220], [0, 215]], 2); };
  // ===== map =====
  T.map = (B, L) => { const G0 = globalThis.GEO, name = str(L[0]), rings = G0 && G0.world && G0.world[name]; if (!rings) return T.icon(B, ['earth', str(L[1]) || name]);
    const R = rings.map((r) => { const P = []; for (let q = 0; q < r.length; q += 2) P.push([r[q], r[q + 1]]); return P; }); let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
    const big = R.slice().sort((a, b) => b.length - a.length)[0]; for (const [x, y] of big) { x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); }
    const cl = Math.cos((((y0 + y1) / 2) * Math.PI) / 180), w = (x1 - x0) * cl, h = y1 - y0, k = Math.min(560 / w, 420 / h), cx = -90, cy = -10;
    const pr = ([lon, lat]) => [cx + (lon - (x0 + x1) / 2) * cl * k, cy - (lat - (y0 + y1) / 2) * k];
    for (const r of R) { const P = r.map(pr); if (P.every(([x, y]) => Math.abs(x - cx) < 330 && Math.abs(y - cy) < 250) && P.length > 3) B.loop(P, { f: '#BFE3B0', w: 6, over: 0.03 }); }
    const ll = L.find((x) => Array.isArray(x) && x.length === 2 && isFinite(+x[0])); const pin = ll ? pr([+ll[0], +ll[1]]) : [cx + B.rnd(-60, 60), cy + B.rnd(-40, 40)];
    B.icon('pin', pin[0], pin[1] - 45, 90, { rot: 0 }); B.lab(str(L[1]) || name, 270, 150, 280, 44, { rows: 3 }); B.arrow(200, 110, pin[0] + 40, pin[1] - 20, { w: 5, bend: 0.3, head: 18 });
    B.at(300, -200, 0.5, 0, () => { B.line(0, -60, 0, 60, { w: 6 }); B.line(-60, 0, 60, 0, { w: 6 }); B.lab('N', 0, -95, 60, 50, { weight: 700 }); }); };

  // ===== photos (taped, zoomed, circled) =====
  // 2026-11-02: the frame takes the photo's own shape inside a max box so the whole photo shows (fixed 640x440 frames cut off tall photos);
  // only extreme panoramas/strips (beyond 0.6-2.2) are trimmed a little
  const fitBox = (img, W, H) => { const r = clamp(img.width / img.height, 0.6, 2.2); return r > W / H ? [W, W / r] : [H * r, H]; };
  function photoOp(B, img, x, y, w, h, o = {}) {
    const iw = img.width, ih = img.height, s0 = Math.max(w / iw, h / ih), fx = o.fx ?? 0.5, fy = o.fy ?? 0.5, z = o.zoom ?? 1;
    B.custom((ctx, k, a) => {
      const zz = 1 + (z - 1) * (o.kb ? clamp((a - 0.2) / 2.8) * (2 - clamp((a - 0.2) / 2.8)) : 0) + (o.kb ? 0 : a * 0.012);
      const s = s0 * zz, cw = w / s, ch = h / s, sx = clamp(iw * (o.kb ? fx : 0.5) - cw / 2 + (o.kb ? 0 : 0), 0, iw - cw), sy = clamp(ih * (o.kb ? fy : 0.5) - ch / 2, 0, ih - ch);
      const sxx = o.kb ? 0.5 * iw - cw / 2 + (sx - (0.5 * iw - cw / 2)) * clamp((a - 0.2) / 2.8) : sx, syy = o.kb ? 0.5 * ih - ch / 2 + (sy - (0.5 * ih - ch / 2)) * clamp((a - 0.2) / 2.8) : sy;
      ctx.globalAlpha = clamp(a / 0.25); ctx.save(); ctx.beginPath(); ctx.rect(x - w / 2, y - h / 2, w, h); ctx.clip();
      ctx.drawImage(img, clamp(sxx, 0, iw - cw), clamp(syy, 0, ih - ch), cw, ch, x - w / 2, y - h / 2, w, h); ctx.restore();
    }, { dur: 0.3, x, y });
  }
  T.photo = (B, L, img) => { if (!img) return false; const [w, h] = fitBox(img, 680, 460), rot = B.rnd(-0.04, 0.04); B.at(0, -20, 1, rot, () => { B.custom((ctx, k, a) => { ctx.globalAlpha = 0.18 * clamp(a / 0.2); ctx.fillStyle = INK; ctx.fillRect(-w / 2 - 6, -h / 2 + 10, w + 24, h + 22); ctx.globalAlpha = clamp(a / 0.2); ctx.fillStyle = '#FFFFFF'; ctx.fillRect(-w / 2 - 14, -h / 2 - 14, w + 28, h + 28); }, { dur: 0.15 }); photoOp(B, img, 0, 0, w, h); B.rect(0, 0, w + 28, h + 28, { r: 4, style: 'cross', w: 5 });
    for (const sx of [-1, 1]) B.line(sx * (w / 2 - 20), -h / 2 - 18, sx * (w / 2 + 40), -h / 2 + 22, { w: 26, c: '#E9DFC2', a: 0.85 }); });
    const lab = str(L[0]); if (lab) { const sx = B.pick([-1, 1]); B.at(sx * 220, 215, 1, B.rnd(-0.08, 0.08), () => { B.box(0, 0, 370, 100, { kind: 'sticky' }); B.lab(lab, 0, 0, 340, 42); }); } };
  T.zoom = (B, L, img) => { if (!img) return false; const [w, h] = fitBox(img, 700, 480); B.rect(0, -10, w + 18, h + 18, { r: 10, w: 8, style: 'loop' }); const fx = 0.3 + B.r() * 0.4, fy = 0.3 + B.r() * 0.4;
    photoOp(B, img, 0, -10, w, h, { kb: true, zoom: 1.3, fx, fy }); B.custom((ctx, k, a) => { const kk = clamp((a - 1.4) / 0.6); if (kk <= 0) return; ctx.strokeStyle = RED; ctx.lineWidth = 6; ctx.globalAlpha = kk; ctx.beginPath(); ctx.arc(0, -10, 70 + 6 * Math.sin(a * 4), 0, Math.PI * 2 * kk); ctx.stroke(); }, { dur: 0.3 });
    const lab = str(L[0]); if (lab) { B.box(-200, 250, 330, 70, { kind: 'sticky' }); B.lab(lab, -200, 250, 300, 34); } };
  T.circle = (B, L, img) => { if (!img) return false; const [w, h] = fitBox(img, 680, 450); B.at(0, -30, 1, B.rnd(-0.03, 0.03), () => { B.custom((ctx, k, a) => { ctx.globalAlpha = clamp(a / 0.2); ctx.fillStyle = '#FFFFFF'; ctx.fillRect(-w / 2 - 12, -h / 2 - 12, w + 24, h + 24); }, { dur: 0.12 }); photoOp(B, img, 0, 0, w, h); B.rect(0, 0, w + 24, h + 24, { r: 4, w: 5, style: 'cross' }); });
    const fx = isFinite(+L[1]) && L[1] !== '' ? clamp(+L[1], 0.15, 0.85) : 0.3 + B.r() * 0.4, fy = isFinite(+L[2]) && L[2] !== '' ? clamp(+L[2], 0.2, 0.8) : 0.3 + B.r() * 0.4, px = (fx - 0.5) * w, py = (fy - 0.5) * h - 30;
    B.ell(px, py, 95, 70, { c: RED, w: 9, over: 0.18, dbl: true }); const lx = px > 0 ? -170 : 170; B.arrow(lx, 240, px + (px > 0 ? -60 : 60), py + 60, { c: RED, w: 7, bend: 0.25 }); B.lab(str(L[0]), lx, 260, 340, 40, { c: RED, weight: 700 }); };

  globalThis.SKETCH_TEMPLATES = { T, item, guessIcon, list, num, str };
})();
// ---------- entry: one board per line, built once, played back like one pen ----------
(function () {
  const K = globalThis.SKETCH_CORE, IC = globalThis.SKETCH_ICONS, TP = globalThis.SKETCH_TEMPLATES;
  const { T, item, guessIcon, list, num, str } = TP;
  const PHOTO = ['photo', 'zoom', 'circle'];
  const ALIAS = { xray: 'body', organ: 'body', crosssection: 'layers', 'cross-section': 'layers', magnifier: 'magnify', thermometer: 'thermo', gauge: 'meter', chart: 'bars', line: 'trend', linechart: 'trend', pie: 'percent', people: 'ratio', grid: 'icons', sticky: 'notes', idea: 'thought', bubble: 'speech', vs: 'compare', pros: 'proscons', do: 'dodont', infect: 'spread', protect: 'shield', road: 'path' };
  const ids = Object.keys(T).filter((k) => T[k]);
  // no draw given: pick something from the sentence
  function guess(s, img) {
    const text = str(s.text), d = list(s.draw_text);
    if (img) return ['photo', [str(s.word)]];
    const n = text.match(/(\d[\d,.]*)\s*(%|เปอร์เซ็นต์)/); if (n) return ['percent', [n[1], str(s.word)]];
    const m = text.match(/(\d[\d,.]*)\s*([ก-๙a-z]+)?/i); if (m && num(m[1]) > 9) return ['number', [m[1], m[2] || '', str(s.word)]];
    if (/[?？]|ทำไม|อย่างไร|ยังไง|หรือเปล่า|ไหม/.test(text)) return ['question', [str(s.word) || d[0] || '']];
    if (/ห้าม|อันตราย|ระวัง|เตือน|เสี่ยง/.test(text)) return ['warning', [str(s.word) || d[0] || 'ระวัง!']];
    const ic = guessIcon(str(s.word)) || guessIcon(text);
    // never a lone small icon (2026-10-31d): 2-3 different icons found in the line -> a full icons board
    const many = [...new Set([ic, ...IC.WORDS.filter(([re]) => re.test(text.toLowerCase())).map(([, n]) => n)].filter((x) => x && IC.I[x]))].slice(0, 3);
    if (many.length >= 2) return ['icons', many.map((n, j) => (j === 0 && str(s.word) ? `${n}:${str(s.word)}` : n))];
    if (ic) return [/run|sleep|cough|eat|think|sick|walk|cheer|hello|doctor|patient|crowd|family/.test(ic) ? 'scene' : 'icon', [`${ic}:${str(s.word)}`]];
    return ['word', [str(s.word) || text.split(/\s+/)[0]]];
  }
  // subtitle guard: the subtitle box starts ~board y +288 (1 row) / +270 (2 rows); anything drawn lower is shrunk
  // toward the board top so no stroke ever lands in (or right next to) the subtitle band.
  const SAFE_Y = 258, TOP_Y = -280;
  function fitK(ops) {
    let m = -1e9;
    for (const o of ops) {
      if (o.type === 's') { for (const y of o.Y) if (y > m) m = y; }
      else if (o.type === 'f') { for (const p of o.pts) if (p[1] > m) m = p[1]; }
      else if (o.start) { m = Math.max(m, o.start[1] + (o.size || 0) * 0.5, o.end ? o.end[1] + (o.size || 0) * 0.5 : -1e9); }
    }
    return m > SAFE_Y ? (SAFE_Y - TOP_Y) / (m - TOP_Y) : 1;
  }
  const cache = new Map();
  function build(seg, i, img) {
    const key = i + '|' + seg.text + '|' + !!img + '|' + seg.draw + '|' + JSON.stringify(seg.draw_text || []) + '|' + (seg.custom ? JSON.stringify(seg.custom).length + ':' + (seg.custom.id || '') : '') + '|' + (seg.end - seg.t); if (cache.has(key)) return cache.get(key);
    const sd = (K.strHash(String(seg.text) + '#' + i) >>> 0) || 1, pal = K.PALETTES[sd % K.PALETTES.length];
    if (T.custom) T.custom.seg = seg;
    let id = ALIAS[seg.draw] || seg.draw, L = list(seg.draw_text);
    if (id === 'custom') { if (T.custom && T.custom.ok && T.custom.ok(seg.custom)) L = L.length ? L : ['custom']; else { id = seg.fallback || 'word'; } }
    if (!T[id] || (PHOTO.includes(id) && !img)) { if (!T[id] && img) [id, L] = ['photo', L.length ? L : [str(seg.word)]]; else if (!T[id] || !L.length) [id, L] = guess(seg, img); else if (PHOTO.includes(id)) id = 'icons'; }
    if (!L.length && !PHOTO.includes(id)) [id, L] = guess(seg, null);
    let B = new K.Builder(sd, pal);
    try { if (T[id](B, L, img) === false) { B = new K.Builder(sd, pal); const [g, gl] = guess(seg, null); T[g](B, gl, null); id = g; } }
    catch (e) { console.error('sketch ' + id + ': ' + (e && e.stack || e)); B = new K.Builder(sd, pal); T.word(B, [str(seg.word) || '...']); id = 'word'; }
    const dur = (seg.end || seg.t + 3.6) - seg.t, avail = K.clamp(dur - Math.min(0.7, dur * 0.15), 2, 14); // finish a little before the board ends (at most 0.7 s early)
    B.fitK = fitK(B.ops);
    B.done = K.schedule(B.ops, avail); B.id = id; (globalThis.BOARD_LOG = globalThis.BOARD_LOG || {})[i] = { id, done: B.done, avail, skipped: B.ops.skipped, speed: B.ops.speed }; B.rot = PHOTO.includes(id) ? 0 : ((sd % 100) / 100 - 0.5) * 0.03;
    cache.set(key, B); return B;
  }
  // ctx already sits at the board centre; a = seconds into this line, t = film time (for the boil)
  function board(ctx, seg, i, a, img, t, opt = {}) {
    const B = build(seg, i, img), k = B.fitK || 1; ctx.save(); ctx.rotate(B.rot);
    if (k < 1) { ctx.translate(0, TOP_Y); ctx.scale(k, k); ctx.translate(0, -TOP_Y); }
    K.play(ctx, B, a, t, k < 1 ? { ...opt, handK: 1 / k } : opt); ctx.restore(); return B;
  }
  globalThis.SKETCH = { board, build, fitK, SAFE_Y, guess, ids, ALIAS, icons: Object.keys(IC.I), item };
})();
