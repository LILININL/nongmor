// น้องหมอ: the channel's mascot. A chibi science kid in an oversized lab coat, big anime eyes,
// soft bob hair with an ahoge, a head mirror and a stethoscope. Origin at the feet, local units
// (about 680 tall at s = 1), drawn back to front with G.* so it boils with the rest of the film.
(function () {
  const G = globalThis.G, Ch = globalThis.Ch;

  Ch.DOC_STYLE = {
    skin: '#F9DFCD', hair: '#C9CCDA', hairHi: '#F4F5FA', iris: '#4FA3E0', irisDark: '#1F5C99',
    coat: '#FBFAF5', shirt: '#9ED9CC', tie: '#E0703E', shorts: '#3A3F66', shoe: '#F4F1EA', sole: '#2B9C96',
    hairStyle: 'fluffy', glasses: true, glassesColor: '#5A5F86',
  };

  // arm poses: [elbow, hand, handKind]; side -1 = screen left, 1 = screen right
  const ARMS = {
    none: (sd) => [[sd * 80, -290], [sd * 84, -222], 'fist'],
    pointUp: (sd) => [[sd * 120, -330], [sd * 132, -425], 'point'],
    explain: (sd) => [[sd * 118, -300], [sd * 172, -336], 'open'],
    wave: (sd) => [[sd * 128, -340], [sd * 150, -440], 'open'],
    think: (sd) => [[sd * 74, -300], [sd * 28, -372], 'fist'],
    flask: (sd) => [[sd * 104, -278], [sd * 128, -318], 'flask'],
  };

  Ch.doctorKid = (ctx, o) => {
    const {
      x, y, s = 1, sx = 1, sy = 1, rot = 0, eyes = 'normal', mouth = 'smile', brows = 'neutral',
      look = 0, blink = 0, blush = 0.7, armL = 'none', armR = 'none', headRot = 0, seed = 700, shadow = true,
    } = o;
    const st = { ...Ch.DOC_STYLE, ...(o.style || {}) };
    const INK = G.C.ink;
    ctx.save();
    ctx.translate(x, y);
    if (shadow) { ctx.fillStyle = 'rgba(0,0,0,0.16)'; ctx.beginPath(); ctx.ellipse(0, 4, 120 * s, 16 * s, 0, 0, Math.PI * 2); ctx.fill(); }
    ctx.scale(s * sx, s * sy);
    ctx.rotate(rot);

    // legs, shoes
    for (const sd of [-1, 1]) {
      G.limb(ctx, [[sd * 30, -160], [sd * 33, -90], [sd * 34, -26]], { color: st.skin, lw: 28, seed: seed + 1 + sd });
      G.rrect(ctx, sd * 40 - 30, -34, 60, 32, 15, { fill: st.shoe, lw: 4, seed: seed + 3 + sd });
      G.line(ctx, [[sd * 40 - 26, -8], [sd * 40 + 26, -8]], { lw: 6, color: st.sole, seed: seed + 5 + sd });
    }
    // shorts
    G.poly(ctx, [[-64, -250], [64, -250], [72, -152], [8, -152], [0, -176], [-8, -152], [-72, -152]], { fill: st.shorts, lw: 4.5, seed: seed + 10 });

    // neck, then the oversized lab coat with the shirt and bow tie in its V
    G.rrect(ctx, -17, -392, 34, 36, 8, { fill: G.tint(st.skin, -0.08), lw: 3.5, seed: seed + 12 });
    G.poly(ctx, [[-62, -368], [62, -368], [84, -230], [92, -142], [-92, -142], [-84, -230]], { fill: st.coat, lw: 4.5, seed: seed + 20, hatch: { color: 'rgba(60,80,130,0.09)', gap: 10 } });
    G.poly(ctx, [[-28, -368], [28, -368], [14, -262], [0, -238], [-14, -262]], { fill: st.shirt, lw: 3.5, seed: seed + 21 });
    for (const sd of [-1, 1]) {
      G.line(ctx, [[sd * 28, -368], [sd * 50, -334], [sd * 24, -306], [sd * 3, -240]], { lw: 4, seed: seed + 22 + sd });
      G.line(ctx, [[sd * 3, -240], [sd * 7, -144]], { lw: 3.5, seed: seed + 24 + sd });
    }
    G.rrect(ctx, 30, -240, 40, 44, 6, { fill: st.coat, lw: 3.5, seed: seed + 26 }); // pocket
    G.line(ctx, [[42, -246], [42, -270]], { lw: 6, color: st.tie, seed: seed + 27 }); // pen in the pocket
    G.line(ctx, [[54, -244], [56, -262]], { lw: 6, color: st.sole, seed: seed + 28 });
    // bow tie
    G.poly(ctx, [[0, -362], [-28, -378], [-28, -346]], { fill: st.tie, lw: 3.5, seed: seed + 30, step: 10 });
    G.poly(ctx, [[0, -362], [28, -378], [28, -346]], { fill: st.tie, lw: 3.5, seed: seed + 31, step: 10 });
    G.ellipse(ctx, 0, -362, 8, 8, { fill: G.tint(st.tie, -0.15), lw: 3, seed: seed + 32 });
    // stethoscope round the neck
    G.line(ctx, [[-36, -370], [-44, -330], [-38, -290], [-24, -276]], { lw: 7, color: '#4A4F78', seed: seed + 34 });
    G.line(ctx, [[36, -370], [46, -330], [40, -296]], { lw: 7, color: '#4A4F78', seed: seed + 35 });
    G.ellipse(ctx, -18, -268, 13, 13, { fill: '#C9CED8', lw: 3.5, seed: seed + 36 });

    // head (tilts around the neck)
    ctx.save();
    ctx.translate(0, -380); ctx.rotate(headRot); ctx.translate(0, 380);
    drawHead(ctx, st, { eyes, mouth, brows, look, blink, blush, seed, INK });
    ctx.restore();

    // arms last, so a hand at the chin sits in front of the face
    for (const [sd, pose] of [[-1, armL], [1, armR]]) {
      const [elbow, hand, kind] = (ARMS[pose] || ARMS.none)(sd);
      G.limb(ctx, [[sd * 58, -352], elbow, hand], { color: st.coat, lw: 32, seed: seed + 40 + sd });
      drawHand(ctx, hand, kind, sd, st, seed + 44 + sd);
    }
    ctx.restore();
  };

  function drawHand(ctx, [hx, hy], kind, sd, st, seed) {
    if (kind === 'flask') {
      // a little round-bottom flask with bubbling teal liquid
      G.ellipse(ctx, hx + sd * 10, hy - 26, 30, 30, { fill: 'rgba(225,245,250,0.9)', lw: 3.5, seed });
      ctx.save(); ctx.beginPath(); ctx.ellipse(hx + sd * 10, hy - 26, 27, 27, 0, 0, Math.PI * 2); ctx.clip();
      ctx.fillStyle = '#5FD1B8'; ctx.fillRect(hx + sd * 10 - 30, hy - 26, 60, 32); ctx.restore();
      G.rrect(ctx, hx + sd * 10 - 9, hy - 86, 18, 34, 4, { fill: 'rgba(225,245,250,0.9)', lw: 3.5, seed: seed + 1 });
      for (let k = 0; k < 3; k++) G.ellipse(ctx, hx + sd * 10 + (k - 1) * 9, hy - 100 - k * 16, 5 - k, 5 - k, { fill: '#BFF0E4', lw: 2, seed: seed + 2 + k });
    }
    G.ellipse(ctx, hx, hy, 16, 16, { fill: st.skin, lw: 3.5, seed: seed + 6 });
    if (kind === 'point') G.limb(ctx, [[hx + sd * 2, hy - 10], [hx + sd * 4, hy - 42]], { color: st.skin, lw: 9, outline: 3, seed: seed + 7 });
    if (kind === 'open') for (let k = -1; k <= 1; k++) G.limb(ctx, [[hx + k * 7, hy - 8], [hx + k * 11, hy - 30]], { color: st.skin, lw: 7, outline: 2.5, seed: seed + 8 + k });
  }

  function drawHead(ctx, st, { eyes, mouth, brows, look, blink, blush, seed, INK }) {
    const lx = look * 10;
    const fluffy = st.hairStyle === 'fluffy';
    if (fluffy) {
      // back hair: a rounder, fuller cloud that flares out at the jaw
      // a few big tufts round the crown give a soft scalloped edge; the body is filled over their
      // inner arcs, so only the outer bumps keep an outline
      for (let k = 0; k <= 6; k++) {
        const a = Math.PI * (1.0 + (k / 6));
        G.ellipse(ctx, Math.cos(a) * 104, -516 + Math.sin(a) * 104, 42, 40, { fill: st.hair, lw: 4.5, seed: seed + 140 + k, amp: 0.8 });
      }
      G.poly(ctx, [[-136, -480], [-134, -570], [-100, -626], [-40, -650], [40, -650], [100, -626], [134, -570], [136, -480], [132, -410], [142, -366], [110, -378], [92, -420], [-92, -420], [-110, -378], [-142, -366], [-132, -410]], { fill: st.hair, lw: 0, amp: 0, seed: seed + 50, step: 16 });
      for (const sd of [-1, 1]) G.line(ctx, [[sd * 144, -506], [sd * 136, -460], [sd * 132, -410], [sd * 142, -366], [sd * 110, -378], [sd * 92, -420]], { lw: 4.5, seed: seed + 148 + sd, step: 14 });
    } else {
      // back hair: a soft bob that frames the face down to the jaw
      G.poly(ctx, [[-130, -470], [-126, -566], [-92, -618], [0, -638], [92, -618], [126, -566], [130, -470], [122, -404], [100, -374], [84, -430], [-84, -430], [-100, -374], [-122, -404]], { fill: st.hair, lw: 4.5, seed: seed + 50, step: 16 });
    }
    // face: round cheeks, small pointed chin
    G.poly(ctx, [[-102, -500], [-100, -440], [-80, -398], [-44, -370], [0, -360], [44, -370], [80, -398], [100, -440], [102, -500], [80, -556], [0, -574], [-80, -556]], { fill: st.skin, lw: 4, seed: seed + 51, step: 14 });
    // bangs with a zigzag fringe, and side locks over the cheeks
    if (fluffy) {
      // side-swept fringe: long tapered strands all leaning the same way
      G.poly(ctx, [[-120, -470], [-118, -570], [-76, -622], [0, -636], [76, -622], [118, -570], [122, -470], [104, -520], [84, -476], [64, -532], [36, -482], [14, -538], [-14, -490], [-36, -542], [-62, -498], [-84, -540], [-106, -476]], { fill: st.hair, lw: 4.5, seed: seed + 52, step: 12 });
      for (const sd of [-1, 1]) G.poly(ctx, [[sd * 118, -510], [sd * 122, -420], [sd * 114, -368], [sd * 98, -348], [sd * 102, -380], [sd * 92, -444], [sd * 98, -496]], { fill: st.hair, lw: 4, seed: seed + 53 + sd, step: 12 });
      for (let k = 0; k < 4; k++) G.line(ctx, [[-60 + k * 34, -600], [-50 + k * 34, -570], [-62 + k * 34, -540]], { lw: 3, color: st.hairHi, seed: seed + 56 + k, step: 10 });
      G.line(ctx, [[-84, -606], [-40, -622], [10, -626]], { lw: 6, color: st.hairHi, seed: seed + 59, alpha: 0.8 }); // shine band
    } else {
      G.poly(ctx, [[-116, -470], [-112, -566], [-72, -612], [0, -626], [72, -612], [112, -566], [116, -470], [100, -492], [84, -466], [64, -514], [34, -486], [12, -522], [-14, -490], [-42, -518], [-66, -478], [-88, -512], [-102, -468]], { fill: st.hair, lw: 4.5, seed: seed + 52, step: 14 });
      for (const sd of [-1, 1]) G.poly(ctx, [[sd * 116, -500], [sd * 112, -400], [sd * 96, -372], [sd * 88, -440], [sd * 96, -490]], { fill: st.hair, lw: 4, seed: seed + 53 + sd, step: 12 });
      for (let k = 0; k < 3; k++) G.line(ctx, [[-70 + k * 24, -596 + (k % 2) * 6], [-54 + k * 24, -604 + (k % 2) * 6]], { lw: 4, color: st.hairHi, seed: seed + 56 + k });
    }
    // ahoge: the one strand that never stays down
    G.line(ctx, [[8, -624], [24, -668], [54, -676], [62, -656]], { lw: 7, color: st.hair, seed: seed + 60, step: 10 });
    // head mirror on a band: says "doctor" at a glance
    G.line(ctx, [[-114, -536], [-60, -592], [0, -606], [60, -592], [114, -536]], { lw: 8, color: '#5A5F86', seed: seed + 61 });
    G.ellipse(ctx, -66, -598, 30, 30, { fill: '#D9DEE8', lw: 4, seed: seed + 62 });
    G.ellipse(ctx, -66, -598, 9, 9, { fill: '#5A5F86', lw: 2.5, seed: seed + 63 });
    G.line(ctx, [[-82, -612], [-72, -620]], { lw: 4, color: '#FFFFFF', seed: seed + 64 });

    // brows (drawn over the fringe, anime-style)
    const by = { neutral: [0, 0], worried: [10, -4], up: [-10, -10], determined: [-6, 8] }[brows] || [0, 0];
    // soft arched brows, inner end raised a touch so the resting face reads gentle, not cross
    for (const sd of [-1, 1]) G.line(ctx, [[sd * 24 + lx, -518 - by[0]], [sd * 42 + lx, -524 - (by[0] + by[1]) / 2], [sd * 60 + lx, -514 - by[1]]], { lw: 4, color: st.hair, seed: seed + 66 + sd, step: 8 });

    // eyes: big, with a dark lash line, a two-tone iris and two highlights
    for (const sd of [-1, 1]) {
      const cx = sd * 44 + lx, cy = -452;
      if (eyes === 'happy') { G.line(ctx, [[cx - 22, cy + 8], [cx, cy - 14], [cx + 22, cy + 8]], { lw: 7, seed: seed + 70 + sd }); continue; }
      if (eyes === 'closed') { G.line(ctx, [[cx - 22, cy], [cx, cy + 10], [cx + 22, cy]], { lw: 6, seed: seed + 72 + sd }); continue; }
      const wide = eyes === 'wide', k = 1 - blink * 0.94;
      const rx = wide ? 30 : 28, ry = (wide ? 39 : 36) * k;
      if (ry > 4) {
        G.ellipse(ctx, cx, cy, rx, ry, { fill: '#FFFFFF', lw: 2.5, seed: seed + 74 + sd, amp: 0.6 });
        ctx.save();
        ctx.beginPath(); ctx.ellipse(cx, cy, rx - 1, ry - 1, 0, 0, Math.PI * 2); ctx.clip();
        const ix = cx + look * 6, iy = cy + 4 * k, irx = rx * (wide ? 0.68 : 0.8), iry = ry * 0.86;
        const g = ctx.createLinearGradient(0, iy - iry, 0, iy + iry);
        g.addColorStop(0, st.irisDark); g.addColorStop(1, st.iris);
        ctx.fillStyle = g; ctx.beginPath(); ctx.ellipse(ix, iy, irx, iry, 0, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = G.tint(st.irisDark, -0.5); ctx.beginPath(); ctx.ellipse(ix, iy, irx * (wide ? 0.35 : 0.48), iry * 0.5, 0, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = '#FFFFFF';
        ctx.beginPath(); ctx.ellipse(ix - irx * 0.35, iy - iry * 0.4, 9, 12 * k, -0.4, 0, Math.PI * 2); ctx.fill();
        ctx.beginPath(); ctx.arc(ix + irx * 0.35, iy + iry * 0.45, 4.5, 0, Math.PI * 2); ctx.fill();
        // a soft lighter glow in the lower iris: the "sparkly" anime look
        ctx.globalAlpha = 0.45; ctx.fillStyle = G.tint(st.iris, 0.5);
        ctx.beginPath(); ctx.ellipse(ix, iy + iry * 0.55, irx * 0.6, iry * 0.25, 0, 0, Math.PI * 2); ctx.fill();
        ctx.restore();
        // a short lower lash line so the eye feels framed and doll-like
        G.line(ctx, [[cx - rx * 0.4, cy + ry * 0.96], [cx + rx * 0.4, cy + ry * 0.96]], { lw: 2.5, color: G.tint(INK, 0.3), seed: seed + 76 + sd, step: 6 });
      }
      // upper lash, highest at the inner side and drooping to a small outward flick (cute, not sharp)
      const top = cy - ry * 0.95;
      G.line(ctx, [[cx - sd * (rx - 2), cy - ry * 0.55], [cx - sd * rx * 0.3, top], [cx + sd * rx * 0.5, cy - ry * 0.85], [cx + sd * (rx + 3), cy - ry * 0.3], [cx + sd * (rx + 10), cy - ry * 0.15]], { lw: 7, color: INK, seed: seed + 78 + sd, step: 8 });
      if (ry > 12) for (let j = 0; j < 2; j++) G.line(ctx, [[cx + sd * (rx - 2 - j * 8), cy - ry * (0.5 + j * 0.25)], [cx + sd * (rx + 8 - j * 6), cy - ry * (0.7 + j * 0.3)]], { lw: 3.5, color: INK, seed: seed + 80 + sd * 3 + j });
    }
    if (st.glasses) {
      // big thin round frames: the clever-kid look without hiding the eyes
      const fc = st.glassesColor || '#B07A3A';
      for (const sd of [-1, 1]) {
        G.ellipse(ctx, sd * 46 + lx, -450, 44, 42, { fill: 'rgba(255,255,255,0.10)', lw: 4, stroke: fc, seed: seed + 82 + sd, second: false, amp: 0.6 });
        G.line(ctx, [[sd * 46 + lx - 20, -474], [sd * 46 + lx - 8, -484]], { lw: 3, color: 'rgba(255,255,255,0.8)', seed: seed + 90 + sd });
        G.line(ctx, [[sd * 90 + lx, -456], [sd * 104, -462]], { lw: 4, color: fc, seed: seed + 92 + sd });
      }
      G.line(ctx, [[-4 + lx, -458], [0 + lx, -464], [4 + lx, -458]], { lw: 4, color: fc, seed: seed + 94 });
    }

    // nose: a tiny tick
    G.line(ctx, [[2 + lx * 0.6, -420], [6 + lx * 0.6, -412]], { lw: 3, color: G.tint(st.skin, -0.3), seed: seed + 85 });
    // mouth
    const mx = lx * 0.6, my = -394;
    if (mouth === 'smile') G.line(ctx, [[mx - 14, my - 3], [mx, my + 5], [mx + 14, my - 3]], { lw: 4, seed: seed + 86, step: 6 });
    else if (mouth === 'cat') G.line(ctx, [[mx - 16, my - 4], [mx - 8, my + 4], [mx, my - 2], [mx + 8, my + 4], [mx + 16, my - 4]], { lw: 4, seed: seed + 86, step: 5 });
    else if (mouth === 'o') G.ellipse(ctx, mx, my, 8, 10, { fill: '#7A2E3A', lw: 3.5, seed: seed + 86 });
    else if (mouth === 'flat') G.line(ctx, [[mx - 12, my], [mx + 12, my]], { lw: 4, seed: seed + 86 });
    else { // open / grin: a D-shaped mouth with a tongue
      const big = mouth === 'grin' ? 1.25 : 1;
      G.poly(ctx, [[mx - 18 * big, my - 8], [mx + 18 * big, my - 8], [mx + 12 * big, my + 8 * big], [mx, my + 14 * big], [mx - 12 * big, my + 8 * big]], { fill: '#7A2E3A', lw: 3.5, seed: seed + 86, step: 6 });
      G.ellipse(ctx, mx, my + 7 * big, 8 * big, 5, { fill: '#E8718D', lw: 0, seed: seed + 87, amp: 0.3 });
    }
    // blush
    if (blush > 0) {
      ctx.save(); ctx.globalAlpha *= blush * 0.75; ctx.fillStyle = '#F29AAE';
      for (const sd of [-1, 1]) { ctx.beginPath(); ctx.ellipse(sd * 66 + lx * 0.5, -412, 20, 10, 0, 0, Math.PI * 2); ctx.fill(); }
      ctx.restore();
      for (const sd of [-1, 1]) for (let k = 0; k < 3; k++) G.line(ctx, [[sd * 58 + k * 8 + lx * 0.5, -406], [sd * 62 + k * 8 + lx * 0.5, -418]], { lw: 2, color: '#D9607A', seed: seed + 88 + k + sd * 5 });
    }
  }
})();
