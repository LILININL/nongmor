// Board fit check for nongmor.py (boardplan): how much a board's drawing must be sped up to finish inside its beat.
// Loads the real sketch.js timing in Node (no browser); reads a JSON file of [[draw, draw_text, dur, text, i], ...]
// (optional 6th item: a custom drawing for draw 'custom') and prints one JSON line: [{id, speed, skipped}, ...] in the same order.
//   node fit.js tries.json
globalThis.document = { createElement: () => ({ getContext: () => ({ set font(f) { this.f = f; }, get font() { return this.f; },
  measureText(t) { const s = +(/(\d+)px/.exec(this.f || '40px') || [0, 40])[1]; return { width: [...String(t)].length * s * 0.5 }; } }) }) };
require('./sketch.js');
const tries = JSON.parse(require('fs').readFileSync(process.argv[2], 'utf8'));
const out = tries.map(([draw, dt, dur, text, i0, custom]) => {
  try {
    const i = i0 ?? 0, s = { text: text || '', draw: draw || '', draw_text: dt || [], word: '', t: 0, end: dur, ...(custom ? { custom } : {}) };
    const B = globalThis.SKETCH.build(s, i, null), L = globalThis.BOARD_LOG[i];
    return { id: B.id, speed: +L.speed.toFixed(3), skipped: L.skipped || 0 };
  } catch (e) { return { id: 'error', speed: 99, error: String(e) }; }
});
console.log(JSON.stringify(out));
