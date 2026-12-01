// Mochi ตอน 2 "Mochi and the Box" (~3 นาที ไม่มีบทพูด สำหรับทุกวัย ตลาดต่างประเทศ ผู้ใช้สั่ง 2026-12-01)
// มุก "แมวรักกล่อง": กล่องพัสดุมา -> ลงกล่องรอบแรก ตัวกลมเกินติดครึ่งตัว -> ยืดตัวแบนเป็นแป้งโมจิ ไถลเข้าได้แต่กล่องแตก
// -> เศร้า แต่เจอแผ่นกันกระแทก บีบป๊อปตามจังหวะ -> หักมุม: ของในกล่องคือเบาะแมวกลมพอดีตัว หลับในแดด
// THE SCORE: แหล่งเวลาเดียวของเสียงและภาพ
(function () {
  const node = typeof require !== 'undefined';
  const U = node ? require('./engine/util') : globalThis.U;
  const MU = node ? require('./engine/music') : globalThis.MUSIC;
  const { m, makeClock, placeBar, makeChords } = MU;

  const FPS = 30;
  const FORMAT = U.pickFormat('16:9');
  const [W, H] = U.formatSize(FORMAT);
  const SAFE = U.safeArea(W, H);
  const WIDE = W / H > 1.2;
  const STYLE = 'paper';
  const clock = makeClock({ bpm: 84, offset: 0.4 }); // 1 จังหวะ ≈ 0.714 วิ, 1 ห้อง ≈ 2.86 วิ
  const { T, BEAT } = clock;
  const DURATION = T(66);

  // ---------- ช่วงของเรื่อง (ห้อง) ----------
  const ev = {
    title: [T(0, 1), T(3, 2)],
    yawn: T(4, 0), stretch: [T(5, 0), T(6, 0)], pout: T(6, 2),
    boxIn: [T(8, 0), T(8, 3)], boxLand: T(8, 3), notice: T(9, 0),
    walk: [T(10, 0), T(13, 0)], // เดินไปหากล่อง ก้าวละจังหวะ
    sniffs: [T(13, 0), T(13, 2), T(14, 0), T(14, 2)],
    poke: T(15, 0), flaps: T(16, 0), delight: T(17, 0),
    // ครั้งที่ 1: กระโดดลงกล่อง ติดครึ่งตัว
    crouch1: T(18, 0), jump1: [T(18, 2), T(19, 0)], stuck: T(19, 0),
    wiggles: [20, 21, 22, 23].flatMap((b) => [T(b, 0), T(b, 2)]),
    popOut: [T(24, 0), T(25, 0)], dizzy: [T(25, 0), T(27, 0)],
    // ครั้งที่ 2: ยืดตัวแบนเป็นแป้งโมจิ
    idea: T(28, 0), squish: [T(29, 0), T(30, 2)], slideIn: [T(31, 0), T(32, 2)], peek: T(33, 0),
    bulge: [T(33, 2), T(35, 2)], burst: T(36, 0), sad: [T(36, 2), T(38, 2)],
    // แผ่นกันกระแทก
    wrapOut: [T(38, 2), T(39, 2)], firstPop: T(40, 0),
    pops: [], // เติมด้านล่าง: ป๊อปทุกจังหวะ ห้อง 41-47
    tired: T(48, 0), yawn2: T(49, 0),
    // หักมุม: เบาะแมว
    bedReveal: [T(50, 0), T(51, 0)], wow: T(51, 0), delight2: T(52, 0),
    push: [T(53, 0), T(56, 0)], hopIn: [T(57, 0), T(57, 3)], fit: T(57, 3), cozy: T(58, 2), sleep: T(59, 2),
    end: T(61, 0),
  };
  for (let b = 41; b < 48; b++) for (let k = 0; k < 4; k++) ev.pops.push(T(b, k));

  const X = { mochi0: 1380, box: 720, sun: 1380 }; // ตำแหน่งบนเวที 1920 กว้าง

  const { chords, chordAt } = makeChords(clock, {
    F: { notes: ['F3', 'A3', 'C4'], bass: 'F1' }, C: { notes: ['E3', 'G3', 'C4'], bass: 'C2' },
    Dm: { notes: ['D3', 'F3', 'A3'], bass: 'D2' }, Bb: { notes: ['D3', 'F3', 'Bb3'], bass: 'Bb1' },
    Gm: { notes: ['D3', 'G3', 'Bb3'], bass: 'G1' }, Am: { notes: ['E3', 'A3', 'C4'], bass: 'A1' },
  }, (() => {
    const loop = ['F', 'C', 'Dm', 'Bb'], sad = ['Dm', 'Am', 'Bb', 'C'], out = [];
    for (let b = 0; b < 66; b++) out.push([b, 0, 4, (b >= 36 && b < 40) || (b >= 25 && b < 28) ? sad[b % 4] : loop[b % 4]]);
    return out;
  })());

  // ทำนองกล่องดนตรี (ต้นเรื่องกับท้ายเรื่อง)
  const MB = {
    a: [['A5', 0, 2], ['C6', 2, 2], ['A5', 4, 2], ['F5', 6, 2]],
    b: [['G5', 0, 2], ['E5', 2, 2], ['C5', 4, 4]],
    c: [['F5', 0, 2], ['A5', 2, 2], ['D6', 4, 3]],
    d: [['Bb5', 0, 3], ['A5', 3, 1], ['F5', 4, 4]],
  };
  const musicbox = [0, 1, 2, 3, 4, 5, 6, 7, 58, 59, 60, 61, 62, 63, 64].flatMap((b) => placeBar(clock, MB['abcd'[b % 4]], b));
  // ป๊อปแผ่นกันกระแทก = ทำนอง (เพนทาโทนิก ไล่ขึ้นลง) ภาพป๊อปหนึ่งเม็ด = หนึ่งโน้ต
  const PENTA = ['F5', 'G5', 'A5', 'C6', 'D6', 'C6', 'A5', 'G5'];
  const popNotes = [ev.firstPop, ...ev.pops].map((t, i) => ({ t, midi: m(PENTA[i % PENTA.length]) + (Math.floor(i / 8) % 2 ? 2 : 0) }));
  const stepNotes = []; // ก้าวเดินไปหากล่อง: ก้าวละโน้ตพิซซิคาโต
  for (let t = ev.walk[0], i = 0; t < ev.walk[1] - 1e-6; t += BEAT, i++) stepNotes.push({ t, midi: m(['C5', 'D5', 'E5', 'F5'][i % 4]) });

  // ช่วงดนตรี: กลอง lofi เข้าเฉพาะช่วงสนุก
  const groove = [[10, 25], [28, 36], [40, 48], [52, 58]];

  const markers = {
    boxLand: { t: ev.boxLand, sync: 'av' }, flaps: { t: ev.flaps, sync: 'av' }, stuck: { t: ev.stuck, sync: 'av' },
    popOut: ev.popOut[0], burst: { t: ev.burst, sync: 'av' }, firstPop: { t: ev.firstPop, sync: 'av' },
    fit: { t: ev.fit, sync: 'av' }, end: ev.end,
  };

  const SCORE = { FPS, FORMAT, W, H, SAFE, WIDE, STYLE, DURATION, clock, T, BEAT, m, chords, chordAt, ev, X, musicbox, popNotes, stepNotes, groove, markers };
  if (node) module.exports = SCORE; else globalThis.SCORE = SCORE;
})();
