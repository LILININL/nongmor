// THE SCORE for any น้องหมอ clip: nongmor.py writes scene.js (lines, poses, photos, voice files and their times);
// both song.js and film.js read these same times, so a pose change, a drawing and its voice line stay together.
// The hand-made sky clip that started this is in examples/sky/.
(function () {
  const node = typeof require !== 'undefined';
  const U = node ? require('./engine/util') : globalThis.U;
  const MU = node ? require('./engine/music') : globalThis.MUSIC;
  const SCENE = node ? require('./scene') : globalThis.SCENE;
  const { m, makeClock, makeChords } = MU;

  const FPS = 30;
  const FORMAT = U.pickFormat('9:16');
  const [W, H] = U.formatSize(FORMAT);
  const SAFE = U.safeArea(W, H);
  const WIDE = W / H > 1.2;
  // per-clip variety (2026-10-31e): nongmor.py picks the chords/tempo per clip and avoids the last few clips' picks
  const ST = SCENE.style || {};
  const BPM = Math.min(104, Math.max(80, Number(ST.bpm) || 90));
  const clock = makeClock({ bpm: BPM, offset: 0 });
  const { T, BEAT } = clock;
  const DURATION = SCENE.duration;
  const segments = SCENE.segments;
  // Thai word boundaries keep each caption short without removing any narration.
  const words = new Intl.Segmenter('th', { granularity: 'word' });
  const glyphs = new Intl.Segmenter('th', { granularity: 'grapheme' });
  const lines = segments.flatMap((s) => {
    const parts = [];
    let text = '', count = 0;
    for (const { segment } of words.segment(s.text)) {
      const chars = [...glyphs.segment(segment)].map((g) => g.segment);
      if (count && count + chars.length > 24) { parts.push(text); text = ''; count = 0; }
      for (const char of chars) {
        if (count === 24) { parts.push(text); text = ''; count = 0; }
        text += char; count++;
      }
    }
    if (text) parts.push(text);
    let offset = 0;
    return parts.map((text) => {
      const t = s.t + (s.end - s.t) * offset / s.text.length;
      offset += text.length;
      return { t, end: s.t + (s.end - s.t) * offset / s.text.length, text };
    });
  });

  // a gentle 4-chord loop as long as the clip needs (C-Am-F-G unless the clip picked another progression)
  const PROGS = { 'c-am-f-g': ['C', 'Am', 'F', 'G'], 'f-g-em-am': ['F', 'G', 'Em', 'Am'], 'am-f-c-g': ['Am', 'F', 'C', 'G'],
    'c-g-am-f': ['C', 'G', 'Am', 'F'], 'd-bm-g-a': ['D', 'Bm', 'G', 'A'] };
  const names = PROGS[ST.music] || PROGS['c-am-f-g'];
  const bars = Math.ceil(DURATION / clock.BAR) + 1;
  const { chords, chordAt } = makeChords(clock, {
    C: { notes: ['E4', 'G4', 'C5'], bass: 'C3' },
    Am: { notes: ['E4', 'A4', 'C5'], bass: 'A2' },
    F: { notes: ['F4', 'A4', 'C5'], bass: 'F2' },
    G: { notes: ['D4', 'G4', 'B4'], bass: 'G2' },
    Em: { notes: ['E4', 'G4', 'B4'], bass: 'E2' },
    D: { notes: ['D4', 'F#4', 'A4'], bass: 'D3' },
    Bm: { notes: ['D4', 'F#4', 'B4'], bass: 'B2' },
    A: { notes: ['C#4', 'E4', 'A4'], bass: 'A2' },
  }, Array.from({ length: bars }, (_, b) => [b, 0, 4, names[b % 4]]));

  const markers = Object.fromEntries(segments.map((s, i) => [`s${i + 1}`, s.t]));

  const SCORE = { FPS, FORMAT, W, H, SAFE, WIDE, DURATION, clock, T, BEAT, m, chords, chordAt, title: SCENE.title, hook: SCENE.hook || '', style: ST, segments, lines, markers, subtitles: lines };
  if (node) module.exports = SCORE; else globalThis.SCORE = SCORE;
})();
