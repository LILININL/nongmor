const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const { createRequire } = require('node:module');
const path = require('node:path');
const scorePath = path.join(__dirname, 'score.js');
const realRequire = createRequire(scorePath);
const segments = [
  { t: 0.6, end: 8, text: 'ชายฝั่งทะเลเดดซีมีหลุมยุบเกิดขึ้น เพราะน้ำใต้ดินละลายชั้นเกลือจนพื้นดินทรุดตัวลงครับ' },
  { t: 8.15, end: 16, text: 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'.repeat(3) },
  { t: 16.15, end: 17, text: 'สั้นครับ' },
];
const context = { module: { exports: {} }, require: (name) => name === './scene' ?
  { title: 'ทดสอบ', duration: 18, segments } : realRequire(name) };
vm.runInNewContext(fs.readFileSync(scorePath, 'utf8'), context);
const { lines } = context.module.exports;
const glyphs = new Intl.Segmenter('th', { granularity: 'grapheme' });
for (const s of segments) {
  const captions = lines.filter((l) => l.t >= s.t && l.end <= s.end);
  assert.equal(captions.map((l) => l.text).join(''), s.text);
  assert.equal(captions[0].t, s.t);
  assert.equal(captions.at(-1).end, s.end);
  for (const l of captions) {
    assert.ok([...glyphs.segment(l.text)].length <= 24);
    assert.ok(l.end > l.t);
  }
}
for (let i = 1; i < lines.length; i++) assert.ok(lines[i].t >= lines[i - 1].end);
console.log('ผ่าน: ซับสั้นครบทุกคำ เวลาไม่ซ้อนกัน ทั้งภาษาไทยและคำยาว');
