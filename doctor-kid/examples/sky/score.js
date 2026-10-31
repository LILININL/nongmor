// THE SCORE: "ทำไมท้องฟ้าถึงเป็นสีฟ้า" explained by น้องหมอ (ElevenLabs v4 voiceover).
// Line times come from silencedetect on assets/voice/น้องหมอ-v4.mp3, shifted by VO_AT.
// Every drawing beat in film.js and every sound in song.js reads these same times.
(function () {
  const node = typeof require !== 'undefined';
  const U = node ? require('./engine/util') : globalThis.U;
  const MU = node ? require('./engine/music') : globalThis.MUSIC;
  const { m, makeClock, makeChords } = MU;

  const FPS = 30;
  const FORMAT = U.pickFormat('9:16');
  const [W, H] = U.formatSize(FORMAT);
  const SAFE = U.safeArea(W, H);
  const WIDE = W / H > 1.2;
  const clock = makeClock({ bpm: 90, offset: 0 }); // gentle bed: 1 bar = 2.667s
  const { T, BEAT } = clock;

  const VO = 'assets/voice/น้องหมอ-v4.mp3';
  const VO_AT = 0.6;
  const at = (t) => VO_AT + t;
  // spoken phrases [start, end] in file time, and their on-screen subtitle
  const lines = [
    { t: at(0.03), end: at(2.29), text: 'ทำไมท้องฟ้าถึงเป็นสีฟ้ากันนะ?' },
    { t: at(2.8), end: at(5.86), text: 'คำตอบคือ แสงแดดมีหลายสีผสมกันอยู่' },
    { t: at(6.15), end: at(6.91), text: 'พอเจออากาศ' },
    { t: at(7.15), end: at(9.93), text: 'แสงสีฟ้าจะกระเด็นไปทั่วท้องฟ้าเยอะที่สุด' },
    { t: at(10.32), end: at(12.46), text: 'เราเลยเห็นท้องฟ้าเป็นสีฟ้ายังไงล่ะครับ' },
    { t: at(12.87), end: at(14.1), text: 'เจ๋งไปเลยใช่ไหมล่ะ!' },
  ];
  const DURATION = at(14.16) + 1.6;

  // drawing beats, each tied to the word that names it
  const ev = {
    question: lines[0].t, // title + box + question marks
    sun: lines[1].t + 0.9, // "แสงแดด"
    split: lines[1].t + 2.0, // "หลายสี": the beam fans into a rainbow
    air: lines[2].t, // "อากาศ": air dots
    scatter: lines[3].t + 0.3, // blue bounces everywhere
    fill: lines[4].t + 0.5, // the sky washes blue
    wow: lines[5].t, // "เจ๋ง": hop + sparkles
    end: at(14.16),
  };

  const { chords, chordAt } = makeChords(clock, {
    C: { notes: ['E4', 'G4', 'C5'], bass: 'C3' },
    Am: { notes: ['E4', 'A4', 'C5'], bass: 'A2' },
    F: { notes: ['F4', 'A4', 'C5'], bass: 'F2' },
    G: { notes: ['D4', 'G4', 'B4'], bass: 'G2' },
  }, [[0, 0, 4, 'C'], [1, 0, 4, 'Am'], [2, 0, 4, 'F'], [3, 0, 4, 'G'], [4, 0, 4, 'C'], [5, 0, 4, 'Am'], [6, 0, 4, 'F'], [7, 0, 4, 'C']]);

  const markers = {
    // the sun and the rainbow draw themselves in over ~0.4s, so only their sound is a sharp hit
    sun: { t: ev.sun, sync: 'a' },
    split: { t: ev.split, sync: 'a' },
    wow: { t: ev.wow, sync: 'av' }, // a boing as he hops
    fill: ev.fill,
  };

  const SCORE = { FPS, FORMAT, W, H, SAFE, WIDE, DURATION, clock, T, BEAT, m, chords, chordAt, VO, VO_AT, lines, ev, markers, subtitles: lines };
  if (node) module.exports = SCORE; else globalThis.SCORE = SCORE;
})();
