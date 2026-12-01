// เสียงทั้งหมดของ "โมจิ ตอน แดดอุ่นๆ" สร้างจาก score.js -> out/music.wav (ไม่มีบทพูด: กล่องดนตรี เปียโนนุ่ม เสียงร้องเหมียวสังเคราะห์)
//   node song.js            (STEMS=1 เขียน out/stem-*.wav ไว้วัดระดับเสียง, LUFS=-14 ตั้งความดังแบบ YouTube)
const path = require('path');
const { SR, Bus, reverb, pingpong } = require('./engine/audio/dsp');
const I = require('./engine/audio/instruments');
const MIX = require('./engine/audio/mix');
const sc = require('./score');
const { T, BEAT, DURATION, m, ev } = sc;

const N = Math.ceil(DURATION * SR);
const bus = () => new Bus(N);
const pad = bus(), bass = bus(), keys = bus(), hops = bus(), voice = bus(), fx = bus(), verb = bus(), dly = bus();

// เสียงร้อง "เหมียว" สังเคราะห์: ไซน์ + ฮาร์มอนิก ไล่ระดับเสียงขึ้นแล้วลง (เหมียว?) หรือลงอย่างเดียว (เหมียวเศร้า)
function mew(f0, f1, f2, len, { vib = 0.02 } = {}) {
  const out = new Float32Array(Math.ceil(len * SR));
  let ph = 0;
  for (let i = 0; i < out.length; i++) {
    const t = i / SR, u = t / len;
    const f = (u < 0.35 ? f0 + (f1 - f0) * (u / 0.35) : f1 + (f2 - f1) * ((u - 0.35) / 0.65)) * (1 + vib * Math.sin(2 * Math.PI * 7 * t));
    ph += (2 * Math.PI * f) / SR;
    const env = Math.min(1, t / 0.03) * Math.pow(Math.max(0, 1 - u), 1.4);
    const bright = 0.5 + 0.5 * Math.sin(Math.PI * Math.min(1, u * 1.4)); // "ม-เหี-ยว" เปิดปากกลางคำ
    out[i] = env * (Math.sin(ph) * 0.6 + Math.sin(2 * ph) * 0.28 * bright + Math.sin(3 * ph) * 0.12 * bright);
  }
  return out;
}

// ---------- แพดนุ่มๆ ตามคอร์ด (ห้อง 8 ตอนแดดหนีขึ้นหน้าต่าง เบาลง) ----------
for (const c of sc.chords) {
  for (const n of c.notes) { const { L, R } = I.padNote(n, c.t1 - c.t0, { cutoff: 900, attack: 0.6, release: 1.6 }); pad.addStereo(L, R, c.t0, c.t0 >= T(8) && c.t0 < T(9) ? 0.05 : 0.08); }
  bass.addMono(I.pizz(c.bass + 12), c.t0, 0.5); // เบสดีดเบาๆ ต้นห้อง
  bass.addMono(I.pizz(c.bass + 19), c.t0 + BEAT * 2, 0.3);
}

// ---------- กล่องดนตรีกล่อมนอน ----------
for (const n of sc.lullaby) { const mb = I.musicBox(n.midi); keys.addMono(mb, n.t, n.t >= T(11) ? 0.1 : 0.2); // ตอนจบโน้ตสูง ดังเกินช่วงอื่น ~6 dB
  verb.addMono(mb, n.t, 0.22); dly.addMono(mb, n.t, 0.08); }

// ---------- ทุกครั้งที่โมจิกระดึ๊บ = หนึ่งโน้ตไล่ขึ้น + เสียงป๊อปเบาๆ ตอนแตะพื้น ----------
for (const n of sc.hopNotes) {
  const x = I.marimba(n.midi, { thock: 0.25 });
  hops.addMono(x, n.t, 0.5); verb.addMono(x, n.t, 0.15);
  hops.addMono(I.pop(1400 + (n.midi - 60) * 40, Math.round(n.t * 10)), n.t + BEAT * 0.8, 0.25);
}

// ---------- เหมียว ----------
voice.addMono(mew(620, 900, 760, 0.42), ev.mew1, 0.45); // เหมียว? (หนาว)
voice.addMono(mew(640, 960, 780, 0.38), ev.mew2, 0.45);
voice.addMono(mew(700, 1150, 1100, 0.3, { vib: 0 }), ev.gasp, 0.4); // เหมียว! (ตกใจ)
voice.addMono(mew(820, 760, 480, 0.9, { vib: 0.04 }), ev.cry[0], 0.42); // เหมียวว... (ร้องไห้)
voice.addMono(mew(760, 700, 450, 0.8, { vib: 0.05 }), ev.cry[0] + BEAT * 2, 0.36);
voice.addMono(mew(560, 640, 600, 0.5, { vib: 0.01 }), ev.cozy + BEAT, 0.3); // เหมียวพอใจ

// ---------- เสียงประกอบ (ผูกกับเหตุการณ์ใน score ทั้งหมด) ----------
for (const [a, b] of [ev.slide1, ev.slide2]) fx.addMono(I.noiseSweep(b - a, 900, 2600, { q: 1.4, pink: true }), a, 0.12); // แดดเลื่อน ฟื้ดเบาๆ
fx.addMono(I.noiseSweep(ev.slide3[1] - ev.slide3[0], 700, 4000, { q: 1.2, pink: true }), ev.slide3[0], 0.14); // แดดไต่ขึ้น
fx.addMono(I.noiseSweep(ev.jump[1] - ev.jump[0], 500, 2400, { q: 1, pink: true, shape: (x) => Math.sin(Math.PI * x) }), ev.jump[0], 0.2); // กระโดด
fx.addMono(I.boing(), ev.jump[1] - 0.01, 0.45); // บุ๋ง!
fx.addMono(I.thud(85, 0.08), ev.jump[1], 0.5);
const hz = (midi) => 440 * Math.pow(2, (midi - 69) / 12);
for (let k = 0; k < 5; k++) { const b = I.bell(hz(m('C6') + [0, 4, 7, 12, 16][k]), 0.4); fx.addMono(b, ev.idea + k * 0.06, 0.12); verb.addMono(b, ev.idea + k * 0.06, 0.1); } // คิดออก ติ๊ง
for (let k = 0; k < 4; k++) fx.addMono(I.paperFwip(0.8 + k * 0.1, 40 + k), ev.wrap[0] + k * BEAT * 0.5, 0.18); // ผ้าพันคอคลาย ฟึ่บๆ

// ---------- มิกซ์ ----------
const stems = {
  pad, bass, keys, hops, voice, fx,
  verb: reverb(verb, { room: 0.86, damp: 0.35 }),
  dly: pingpong(dly, BEAT * 0.75, 0.32, 3200),
};
const GAIN = { pad: 2.4, bass: 0.6, keys: 1.0, hops: 0.9, voice: 1.9, fx: 0.9, verb: 1, dly: 0.8 };
const out = path.join(__dirname, 'out');
const mix = MIX.mixdown(stems, GAIN, { stemDir: process.env.STEMS ? out : null });
MIX.highpass(mix, 30);
MIX.fadeOut(mix, DURATION - 1.8, DURATION);
const M = MIX.master(mix, parseFloat(process.env.DRIVE || '0.7'), undefined, { lufs: process.env.LUFS ? parseFloat(process.env.LUFS) : null });
MIX.writeWav(path.join(out, 'music.wav'), mix);
console.log(`wrote out/music.wav (${DURATION.toFixed(2)}s${M.lufs !== undefined ? `, ${M.lufs.toFixed(1)} LUFS at drive ${M.drive.toFixed(2)}` : ''})`);
