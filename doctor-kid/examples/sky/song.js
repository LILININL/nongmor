// THE SOUND: น้องหมอ's voiceover on top, a soft music-box + pad bed ducked under it, and a few
// cartoon hits on the drawing beats. Also writes voice-env.js (voice loudness per frame) so the
// character bounces with the words.   node song.js
const fs = require('fs');
const path = require('path');
const { SR, Bus, reverb } = require('./engine/audio/dsp');
const I = require('./engine/audio/instruments');
const MIX = require('./engine/audio/mix');
const sc = require('./score');
const { DURATION, BEAT, ev, clock, FPS } = sc;

const N = Math.ceil(DURATION * SR);
const bus = () => new Bus(N);
const pad = bus(), keys = bus(), fx = bus(), verb = bus();
const voice = MIX.loadAudio(path.join(__dirname, sc.VO), { at: sc.VO_AT, length: DURATION });

for (const c of sc.chords) {
  if (c.t0 >= DURATION) break;
  for (const n of c.notes) { const { L, R } = I.padNote(n, Math.min(c.t1, DURATION) - c.t0, { cutoff: 900, attack: 0.6, release: 1.2 }); pad.addStereo(L, R, c.t0, 0.07); }
}
// a music box arpeggio on every beat: root, fifth, octave, fifth
clock.eachStep(0, 8, 2, (t, b, s) => {
  if (t > DURATION - 1.5) return;
  const c = sc.chordAt(t); if (!c) return;
  const n = c.notes[[0, 1, 2, 1][(b * 2 + s) % 4]] + 12;
  const mb = I.musicBox(n); keys.addMono(mb, t, 0.12); verb.addMono(mb, t, 0.12);
});

fx.addMono(I.pop(), ev.sun, 0.5);
const chime = I.musicBox(sc.m('E6'));
fx.addMono(chime, ev.split, 0.35); verb.addMono(chime, ev.split, 0.2);
fx.addMono(I.scribble(1.2, 3), ev.question + 0.1, 0.12);
fx.addMono(I.paperFwip(0.9, 5), ev.fill, 0.25);
fx.addMono(I.boing(), ev.wow, 0.35);

MIX.duck([pad, keys], voice, { depth: 0.55 });
const stems = { voice, pad, keys, fx, verb: reverb(verb, { room: 0.8, damp: 0.35 }) };
const GAIN = { voice: 1.0, pad: 2.2, keys: 0.8, fx: 0.7, verb: 1 };
const out = path.join(__dirname, 'out');
const mix = MIX.mixdown(stems, GAIN, { stemDir: process.env.STEMS ? out : null });
MIX.highpass(mix, 30);
MIX.fadeOut(mix, DURATION - 1.2, DURATION);
const M = MIX.master(mix, 0.8, undefined, { lufs: parseFloat(process.env.LUFS || '-14') });
MIX.writeWav(path.join(out, 'music.wav'), mix);

// voice loudness per video frame (0..1) for the bounce: RMS over one frame, peak-normalised
const env = [];
const hop = SR / FPS;
for (let f = 0; f * hop < voice.n; f++) {
  let s = 0; const i0 = Math.floor(f * hop), i1 = Math.min(voice.n, Math.floor((f + 1) * hop));
  for (let i = i0; i < i1; i++) s += voice.L[i] * voice.L[i];
  env.push(Math.sqrt(s / Math.max(1, i1 - i0)));
}
const peak = Math.max(...env) || 1;
fs.writeFileSync(path.join(__dirname, 'voice-env.js'), `globalThis.VOICE_ENV=${JSON.stringify(env.map((v) => +(v / peak).toFixed(3)))};\n`);
console.log(`wrote out/music.wav (${DURATION.toFixed(2)}s, ${M.lufs !== undefined ? M.lufs.toFixed(1) + ' LUFS' : ''}) + voice-env.js (${env.length} frames)`);
