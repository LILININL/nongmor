// THE SOUND for any น้องหมอ clip: every voice line from clip/ at its time, a soft music-box + pad bed ducked under
// the voice, and a paper "fwip" on each new drawing. Also writes voice-env.js (voice loudness per frame) so น้องหมอ
// bounces and flaps his mouth with the words.   node song.js
const fs = require('fs');
const path = require('path');
const { SR, Bus, reverb } = require('./engine/audio/dsp');
const I = require('./engine/audio/instruments');
const MIX = require('./engine/audio/mix');
const sc = require('./score');
const { DURATION, FPS, clock } = sc;

const N = Math.ceil(DURATION * SR);
// per-clip variety (2026-10-31e): music-box pattern and pad brightness come from scene.style (seeded per clip in nongmor.py)
const ST = sc.style || {};
const PATTERNS = [[0, 1, 2, 1], [0, 2, 1, 2], [2, 1, 0, 1], [0, 1, 2, 2]];
const PATTERN = PATTERNS[(Number(ST.pattern) || 0) % PATTERNS.length];
const PAD_CUTOFF = ST.cutoff ? Math.min(1200, Math.max(700, Math.round(Number(ST.cutoff) / 3))) : 900;
const bus = () => new Bus(N);
const voice = bus(), pad = bus(), keys = bus(), fx = bus(), verb = bus();
for (const s of sc.segments) MIX.loadAudio(path.join(__dirname, 'clip', s.voice), { at: s.t, length: DURATION }).mixInto(voice, 1);

for (const c of sc.chords) {
  if (c.t0 >= DURATION) break;
  for (const n of c.notes) { const { L, R } = I.padNote(n, Math.min(c.t1, DURATION) - c.t0, { cutoff: PAD_CUTOFF, attack: 0.6, release: 1.2 }); pad.addStereo(L, R, c.t0, 0.07); }
}
clock.eachStep(0, Math.ceil(DURATION / clock.BAR), 2, (t, b, s) => {
  if (t > DURATION - 1.5) return;
  const c = sc.chordAt(t); if (!c) return;
  const mb = I.musicBox(c.notes[PATTERN[(b * 2 + s) % 4]] + 12); keys.addMono(mb, t, 0.12); verb.addMono(mb, t, 0.12);
});
sc.segments.forEach((s, i) => { if (i) fx.addMono(I.paperFwip(0.9, 5 + i), s.t - 0.05, 0.16, i % 2 ? 0.3 : -0.3); });
fx.addMono(I.boing(), sc.segments[sc.segments.length - 1].t, 0.3);

MIX.duck([pad, keys], voice, { depth: 0.55 });
const stems = { voice, pad, keys, fx, verb: reverb(verb, { room: 0.8, damp: 0.35 }) };
const GAIN = { voice: 1.0, pad: 2.2, keys: 0.8, fx: 0.7, verb: 1 };
const out = path.join(__dirname, 'out');
const mix = MIX.mixdown(stems, GAIN, { stemDir: process.env.STEMS ? out : null });
MIX.highpass(mix, 30);
MIX.fadeOut(mix, DURATION - 1.2, DURATION);
const M = MIX.master(mix, 0.8, undefined, { lufs: parseFloat(process.env.LUFS || '-14') });
MIX.writeWav(path.join(out, 'music.wav'), mix);

// voice loudness per video frame (0..1): RMS over one frame, peak-normalised
const env = [], hop = SR / FPS;
for (let f = 0; f * hop < voice.n; f++) {
  let s = 0; const i0 = Math.floor(f * hop), i1 = Math.min(voice.n, Math.floor((f + 1) * hop));
  for (let i = i0; i < i1; i++) s += voice.L[i] * voice.L[i];
  env.push(Math.sqrt(s / Math.max(1, i1 - i0)));
}
const peak = Math.max(...env) || 1;
fs.writeFileSync(path.join(__dirname, 'voice-env.js'), `globalThis.VOICE_ENV=${JSON.stringify(env.map((v) => +(v / peak).toFixed(3)))};\n`);
console.log(`wrote out/music.wav (${DURATION.toFixed(2)}s, ${M.lufs !== undefined ? M.lufs.toFixed(1) + ' LUFS' : ''}) + voice-env.js (${env.length} frames)`);
