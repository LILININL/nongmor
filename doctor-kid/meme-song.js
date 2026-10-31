// Sound for a cat meme compilation: a bouncy chiptune bed + a cartoon sound effect on every cut and gag.
//   node meme-song.js meme.json out.wav
// meme.json: { "duration": 30, "hits": [{ "t": 2.5, "sfx": "boing" }, ...], "music": false }  (music: false = sound effects only)  (all sounds are synthesized: no licences)
const fs = require('fs');
const { SR, Bus, reverb } = require('./engine/audio/dsp');
const I = require('./engine/audio/instruments');
const MIX = require('./engine/audio/mix');
const MU = require('./engine/music');
const Genre = require('./engine/audio/genres');

const [, , specFile, outFile] = process.argv;
const spec = JSON.parse(fs.readFileSync(specFile, 'utf8'));
const DURATION = spec.duration;
const N = Math.ceil(DURATION * SR);
const bus = () => new Bus(N);
const drums = bus(), bass = bus(), pad = bus(), keys = bus(), fx = bus(), verb = bus();

const clock = MU.makeClock({ bpm: 140, offset: 0 });
const bars = Math.ceil(DURATION / clock.BAR);
const names = ['C', 'G', 'Am', 'F'];
const { chordAt } = MU.makeChords(clock, {
  C: { notes: ['C4', 'E4', 'G4'], bass: 'C3' }, G: { notes: ['B3', 'D4', 'G4'], bass: 'G2' },
  Am: { notes: ['C4', 'E4', 'A4'], bass: 'A2' }, F: { notes: ['C4', 'F4', 'A4'], bass: 'F2' },
}, Array.from({ length: bars }, (_, b) => [b, 0, 4, names[b % 4]]));
if (spec.music !== false) Genre.play('chiptune', { clock, from: 0, to: bars, chordAt, buses: { drums, bass, pad, keys }, gain: 0.8 });

const SFX = {
  boing: () => I.boing(), pop: () => I.pop(), thud: () => I.thud(), bwomp: () => I.bwomp(), whistle: () => I.whistle(),
  scratch: () => I.scratch(), click: () => I.tvClick(), tick: () => I.woodTick(), glass: () => I.glass(3),
  whoosh: () => I.noiseSweep(0.35, 400, 6000, { q: 1, pink: true }), drop: () => I.noiseSweep(0.5, 3000, 300, { q: 1, pink: true }),
};
const GAIN = { boing: 0.45, pop: 0.5, thud: 0.7, bwomp: 0.5, whistle: 0.35, scratch: 0.5, click: 0.4, tick: 0.5, glass: 0.3, whoosh: 0.35, drop: 0.35 };
for (const h of spec.hits) {
  const make = SFX[h.sfx];
  if (!make) throw new Error(`unknown sfx "${h.sfx}" (${Object.keys(SFX).join(', ')})`);
  const s = make();
  fx.addMono(s, h.t, GAIN[h.sfx]);
  verb.addMono(s, h.t, 0.08);
  if (h.sfx === 'scratch') for (const b of [drums, bass, pad, keys]) MIX.gate(b, h.t, h.t + 0.6); // record-scratch stop: the music cuts out
}

const stems = { drums, bass, pad, keys, fx, verb: reverb(verb, { room: 0.6, damp: 0.4 }) };
const mix = MIX.mixdown(stems, { drums: 0.5, bass: 0.6, pad: 1.2, keys: 0.8, fx: 1.2, verb: 1 });
MIX.highpass(mix, 30);
MIX.fadeOut(mix, DURATION - 1.0, DURATION);
MIX.master(mix, 0.8, undefined, { lufs: -14 });
MIX.writeWav(outFile, mix);
console.log(`wrote ${outFile} (${DURATION.toFixed(1)}s, ${spec.hits.length} sfx)`);
