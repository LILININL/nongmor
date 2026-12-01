// เสียงทั้งหมดของ "Mochi and the Box" จาก score.js -> out/music.wav (เพลง lofi อุ่นๆ + กล่องดนตรี + เสียงประกอบผูกกับเหตุการณ์)
//   node song.js   (STEMS=1 เขียน stem ไว้วัด, LUFS=-14 ตั้งความดังแบบ YouTube)
const path = require('path');
const { SR, Bus, reverb, pingpong } = require('./engine/audio/dsp');
const I = require('./engine/audio/instruments');
const MIX = require('./engine/audio/mix');
const Genre = require('./engine/audio/genres');
const sc = require('./score');
const { T, BEAT, DURATION, m, ev, clock } = sc;

const N = Math.ceil(DURATION * SR);
const bus = () => new Bus(N);
const drums = bus(), bass = bus(), pad = bus(), keys = bus(), mbox = bus(), voice = bus(), fx = bus(), pops = bus(), verb = bus(), dly = bus();
const hz = (midi) => 440 * Math.pow(2, (midi - 69) / 12);

// เสียงร้องเหมียวสังเคราะห์ (ไซน์ + ฮาร์มอนิก ไล่ระดับเสียง f0 -> f1 -> f2)
function mew(f0, f1, f2, len, { vib = 0.02 } = {}) {
  const out = new Float32Array(Math.ceil(len * SR));
  let ph = 0;
  for (let i = 0; i < out.length; i++) {
    const t = i / SR, u = t / len;
    const f = (u < 0.35 ? f0 + (f1 - f0) * (u / 0.35) : f1 + (f2 - f1) * ((u - 0.35) / 0.65)) * (1 + vib * Math.sin(2 * Math.PI * 7 * t));
    ph += (2 * Math.PI * f) / SR;
    const env = Math.min(1, t / 0.03) * Math.pow(Math.max(0, 1 - u), 1.4);
    const bright = 0.5 + 0.5 * Math.sin(Math.PI * Math.min(1, u * 1.4));
    out[i] = env * (Math.sin(ph) * 0.6 + Math.sin(2 * ph) * 0.28 * bright + Math.sin(3 * ph) * 0.12 * bright);
  }
  return out;
}

// ---------- พื้นเพลง: แพดทั้งเรื่อง + lofi (กลองเฉพาะช่วงสนุก) ----------
for (const c of sc.chords) for (const n of c.notes) { const { L, R } = I.padNote(n, c.t1 - c.t0, { cutoff: 900, attack: 0.6, release: 1.4 }); pad.addStereo(L, R, c.t0, 0.06); }
const kicks = [];
for (const [a, b] of sc.groove) { const r = Genre.play('lofi', { clock, from: a, to: b, chordAt: sc.chordAt, buses: { drums, bass, keys } }); kicks.push(...(r.kicks || [])); }
// ช่วงไม่มีกลอง: เปียโนนุ่มๆ ต้นห้อง ให้เพลงไม่ขาด
const grooveOn = (bar) => sc.groove.some(([a, b]) => bar >= a && bar < b);
for (const c of sc.chords) { const bar = Math.round((c.t0 - T(0)) / (BEAT * 4)); if (!grooveOn(bar)) for (const n of c.notes) keys.addMono(I.epiano(n + 12, BEAT * 3, { index: 0.7 }), c.t0, 0.06); }

// ---------- กล่องดนตรี ต้นเรื่อง/ท้ายเรื่อง ----------
for (const n of sc.musicbox) { const x = I.musicBox(n.midi); mbox.addMono(x, n.t, 0.16); verb.addMono(x, n.t, 0.2); dly.addMono(x, n.t, 0.06); }

// ---------- ก้าวเดิน = โน้ตดีด, ป๊อปแผ่นกันกระแทก = ทำนอง ----------
for (const n of sc.stepNotes) fx.addMono(I.pizz(n.midi), n.t, 0.35);
for (const n of sc.popNotes) { pops.addMono(I.pop(1800, Math.round(n.t * 13)), n.t, 0.5); const x = I.marimba(n.midi, { thock: 0.2 }); pops.addMono(x, n.t, 0.35); verb.addMono(x, n.t, 0.12); }

// ---------- เหมียว ----------
voice.addMono(mew(420, 520, 300, 1.1, { vib: 0.03 }), ev.yawn, 0.4); // หาวว
voice.addMono(mew(560, 520, 480, 0.4, { vib: 0 }), ev.pout, 0.35); // หึ
voice.addMono(mew(700, 1150, 1050, 0.3, { vib: 0 }), ev.notice, 0.4); // เหมียว!? (กล่องมา)
voice.addMono(mew(800, 1250, 1200, 0.35, { vib: 0 }), ev.delight, 0.4);
for (const t of ev.wiggles) voice.addMono(mew(900, 1000, 820, 0.18, { vib: 0 }), t, 0.22); // ฮึบๆ ตอนติด
voice.addMono(mew(1000, 1300, 700, 0.5), ev.popOut[0], 0.4); // หลุด!
voice.addMono(mew(620, 900, 760, 0.42), ev.idea, 0.35);
voice.addMono(mew(780, 1100, 1000, 0.3), ev.peek, 0.38); // เข้าได้แล้ว!
voice.addMono(mew(820, 760, 480, 0.9, { vib: 0.04 }), ev.sad[0], 0.4); // ร้องไห้
voice.addMono(mew(760, 700, 450, 0.8, { vib: 0.05 }), ev.sad[0] + BEAT * 2, 0.34);
voice.addMono(mew(800, 1250, 1200, 0.35, { vib: 0 }), ev.firstPop + BEAT * 0.5, 0.35);
voice.addMono(mew(420, 520, 300, 1.0, { vib: 0.03 }), ev.yawn2, 0.35);
voice.addMono(mew(800, 1250, 1200, 0.4, { vib: 0 }), ev.wow, 0.4);
voice.addMono(mew(560, 640, 600, 0.6, { vib: 0.01 }), ev.cozy, 0.32); // พอใจ

// ---------- เสียงประกอบ (ผูกกับเหตุการณ์ใน score ทั้งหมด) ----------
fx.addMono(I.noiseSweep(ev.boxIn[1] - ev.boxIn[0], 1800, 500, { q: 1, pink: true }), ev.boxIn[0], 0.25); // กล่องไถลมา
fx.addMono(I.thud(70, 0.1), ev.boxLand, 0.7);
for (const t of ev.sniffs) fx.addMono(I.noiseSweep(0.16, 3000, 5000, { q: 3, pink: true }), t, 0.22); // ฟุดฟิด
fx.addMono(I.woodTick(1.4), ev.poke, 0.4);
fx.addMono(I.boing(), ev.flaps - 0.01, 0.4); fx.addMono(I.paperFwip(0.7, 3), ev.flaps, 0.3);
fx.addMono(I.noiseSweep(ev.jump1[1] - ev.jump1[0], 600, 2600, { q: 1, pink: true }), ev.jump1[0], 0.2);
fx.addMono(I.thud(90, 0.07), ev.stuck, 0.55);
for (const t of ev.wiggles) fx.addMono(I.paperFwip(1.1, Math.round(t * 5)), t, 0.18); // กล่องเสียดสี
fx.addMono(I.pop(900, 7), ev.popOut[0], 0.6); fx.addMono(I.boing(), ev.popOut[1] - 0.01, 0.45); fx.addMono(I.thud(85, 0.08), ev.popOut[1], 0.5);
for (let k = 0; k < 6; k++) fx.addMono(I.bell(hz(m('C6') + [0, 4, 7, 12, 7, 4][k]), 0.25), ev.dizzy[0] + 0.3 + k * 0.16, 0.06); // ดาวหมุนรอบหัว
for (let k = 0; k < 5; k++) { const b = I.bell(hz(m('C6') + [0, 4, 7, 12, 16][k]), 0.4); fx.addMono(b, ev.idea + k * 0.06, 0.1); verb.addMono(b, ev.idea + k * 0.06, 0.08); } // คิดออก
for (let k = 0; k < 8; k++) fx.addMono(mew(200 + k * 25, 260 + k * 30, 240 + k * 28, 0.25, { vib: 0 }), ev.squish[0] + k * BEAT * 0.45, 0.12); // ยืดตัว ยืดดด
fx.addMono(I.noiseSweep(ev.slideIn[1] - ev.slideIn[0], 400, 1200, { q: 1.5, pink: true }), ev.slideIn[0], 0.2);
fx.addMono(I.noiseSweep(ev.bulge[1] - ev.bulge[0], 150, 900, { q: 2, shape: (x) => x * x, pink: true }), ev.bulge[0], 0.25); // กล่องป่อง
fx.addMono(I.subBoom(1.2), ev.burst, 0.5); fx.addMono(I.thwack ? I.thwack() : I.thud(60, 0.12), ev.burst, 0.5);
for (let k = 0; k < 4; k++) fx.addMono(I.paperFwip(0.6 + k * 0.15, 20 + k), ev.burst + 0.05 + k * 0.12, 0.3);
fx.addMono(I.paperFwip(0.9, 30), ev.wrapOut[0], 0.25);
fx.addMono(I.noiseSweep(ev.bedReveal[1] - ev.bedReveal[0], 600, 1600, { q: 1, pink: true }), ev.bedReveal[0], 0.15);
for (let k = 0; k < 5; k++) { const b = I.bell(hz(m('F6') + [0, 4, 7, 12, 16][k]), 0.5); fx.addMono(b, ev.wow + k * 0.07, 0.1); verb.addMono(b, ev.wow + k * 0.07, 0.1); }
for (let t = ev.push[0]; t < ev.push[1] - 1e-6; t += BEAT) fx.addMono(I.paperFwip(0.5, Math.round(t * 3)), t, 0.12); // ดันเบาะ
fx.addMono(I.noiseSweep(ev.hopIn[1] - ev.hopIn[0], 600, 2400, { q: 1, pink: true }), ev.hopIn[0], 0.18);
fx.addMono(I.thud(110, 0.12), ev.fit, 0.4); fx.addMono(I.pop(1200, 9), ev.fit, 0.3);

// ---------- มิกซ์ ----------
MIX.sidechain([pad, bass], kicks);
const stems = { drums, bass, pad, keys, mbox, voice, fx, pops, verb: reverb(verb, { room: 0.86, damp: 0.35 }), dly: pingpong(dly, BEAT * 0.75, 0.3, 3200) };
const GAIN = { drums: 0.5, bass: 0.5, pad: 2.2, keys: 1.0, mbox: 1.0, voice: 1.8, fx: 0.9, pops: 0.8, verb: 1, dly: 0.8 };
const out = path.join(__dirname, 'out');
const mix = MIX.mixdown(stems, GAIN, { stemDir: process.env.STEMS ? out : null });
Genre.fx('lofi', mix, { kicks, buses: [pad, keys] });
MIX.highpass(mix, 30);
MIX.fadeOut(mix, DURATION - 2.5, DURATION);
const M = MIX.master(mix, parseFloat(process.env.DRIVE || '0.7'), undefined, { lufs: process.env.LUFS ? parseFloat(process.env.LUFS) : null });
MIX.writeWav(path.join(out, 'music.wav'), mix);
console.log(`wrote out/music.wav (${DURATION.toFixed(2)}s${M.lufs !== undefined ? `, ${M.lufs.toFixed(1)} LUFS at drive ${M.drive.toFixed(2)}` : ''})`);
