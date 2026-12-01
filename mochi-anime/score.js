// โมจิ ตอน "แดดอุ่นๆ" — ตอนตัวอย่าง (ผู้ใช้ 2026-12-01: อยากทำการ์ตูนตัวละครกลมๆ ไม่มีบทพูด แนวเดียวกับ Molang แต่ตัวละครของเราเอง)
// เรื่อง: โมจินอนในแดด แดดเลื่อนไป โมจิกระดึ๊บตาม (3 รอบ ใหญ่ขึ้นเรื่อยๆ) แดดขึ้นไปบนขอบหน้าต่าง กระโดดไม่ถึง ร้องไห้
// แล้วคิดได้ เอาผ้าพันคอมาห่ม อุ่นเอง แดดเลยเลื่อนกลับลงมาหา จบ
// THE SCORE: แหล่งเวลาเดียวของทั้งเสียงและภาพ เปลี่ยนเวลาตรงนี้ ทั้งสองฝั่งขยับตามกัน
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
  const clock = makeClock({ bpm: 90, offset: 0.4 }); // 1 จังหวะ = 0.667 วิ, 1 ห้อง = 2.67 วิ
  const { T, BEAT } = clock;
  const DURATION = T(14, 2); // ชื่อตอนตอนจบค้างไว้ราว 4 วิ ก่อนจอค่อยๆ มืด

  const ev = {
    title: [T(0, 1), T(1, 3)],
    slide1: [T(2, 0), T(3, 0)], // แดดเลื่อนรอบแรก
    wake1: T(2, 2), mew1: T(2, 3),
    hops1: [T(3, 0), T(3, 1), T(3, 2)], // กระดึ๊บตาม 3 ที
    slide2: [T(4, 2), T(5, 2)],
    wake2: T(5, 0), mew2: T(5, 1),
    hops2: [T(5, 2), T(5, 3), T(6, 0), T(6, 1)], // 4 ที ไกลขึ้น
    slide3: [T(7, 0), T(8, 0)], // แดดไต่ขึ้นผนังไปขอบหน้าต่าง
    gasp: T(8, 0),
    jump: [T(8, 2), T(9, 0)], // กระโดด... ไม่ถึง
    cry: [T(9, 1), T(10, 0)],
    idea: T(10, 0),
    wrap: [T(10, 1), T(10, 3)], // คลายผ้าพันคอมาห่ม
    cozy: T(11, 0),
    slide4: [T(11, 0), T(12, 0)], // แดดเลื่อนกลับลงมาหาเอง
    end: T(12, 0),
  };

  // ตำแหน่งบนเวที 1920x1080 (คูณสเกลใน film.js)
  const SPOT = { a: 560, b: 900, c: 1330 };

  const { chords, chordAt } = makeChords(clock, {
    C: { notes: ['E3', 'G3', 'C4'], bass: 'C2' },
    Am: { notes: ['E3', 'A3', 'C4'], bass: 'A1' },
    F: { notes: ['F3', 'A3', 'C4'], bass: 'F1' },
    G: { notes: ['D3', 'G3', 'B3'], bass: 'G1' },
    Dm: { notes: ['D3', 'F3', 'A3'], bass: 'D2' },
    Cmaj7: { notes: ['E3', 'G3', 'B3', 'C4'], bass: 'C2' },
  }, [
    [0, 0, 4, 'C'], [1, 0, 4, 'F'], [2, 0, 4, 'C'], [3, 0, 4, 'G'],
    [4, 0, 4, 'C'], [5, 0, 4, 'F'], [6, 0, 4, 'C'], [7, 0, 4, 'G'],
    [8, 0, 4, 'Am'], [9, 0, 4, 'Dm'], [10, 0, 4, 'F'], [11, 0, 4, 'G'],
    [12, 0, 10, 'Cmaj7'],
  ]);

  // ทำนองกล่องดนตรี (กล่อมนอน)
  const LULL = {
    a: [['E5', 0, 2], ['G5', 2, 2], ['E5', 4, 2], ['C5', 6, 2]],
    b: [['F5', 0, 2], ['A5', 2, 2], ['G5', 4, 3]],
    sad: [['A5', 0, 3], ['G5', 3, 1], ['E5', 4, 4]],
    sad2: [['F5', 0, 3], ['E5', 3, 1], ['D5', 4, 4]],
    end: [['E5', 0, 2], ['G5', 2, 2], ['C6', 4, 4]],
  };
  const lullaby = [
    ...placeBar(clock, LULL.a, 0), ...placeBar(clock, LULL.b, 1),
    ...placeBar(clock, LULL.a, 4), ...placeBar(clock, LULL.b, 7),
    // ห้อง 8 (แดดขึ้นหน้าต่าง/กระโดด) เงียบกล่องดนตรีไว้ ให้เสียงตกใจกับบุ๋งเด่น
    ...placeBar(clock, LULL.sad, 9),
    ...placeBar(clock, LULL.a, 11), ...placeBar(clock, LULL.end, 12),
    ...placeBar(clock, LULL.a, 11), ...placeBar(clock, LULL.end, 12),
  ];
  // โน้ตตอนกระโดด: ไล่ขึ้นทีละโน้ต (ภาพกระโดด = เสียงไล่โน้ต)
  const hopNotes = [...ev.hops1.map((t, i) => ({ t, midi: m(['C5', 'E5', 'G5'][i]) })), ...ev.hops2.map((t, i) => ({ t, midi: m(['D5', 'F5', 'A5', 'C6'][i]) }))];

  const markers = {
    hop1: { t: ev.hops1[0], sync: 'a' }, // ภาพกระโดดค่อยๆ ลอย ไม่มีจุดตัดชัด วัดแค่เสียง
    hop2: { t: ev.hops2[0], sync: 'a' },
    gasp: ev.gasp,
    land: { t: ev.jump[1], sync: 'av' }, // ตกลงพื้น บุ๋ง
    idea: ev.idea,
    end: ev.end,
  };

  const SCORE = { FPS, FORMAT, W, H, SAFE, WIDE, STYLE, DURATION, clock, T, BEAT, m, chords, chordAt, ev, SPOT, lullaby, hopNotes, markers };
  if (node) module.exports = SCORE; else globalThis.SCORE = SCORE;
})();
