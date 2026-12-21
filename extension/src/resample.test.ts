import { test } from 'node:test';
import assert from 'node:assert/strict';
import { Downsampler } from './resample.ts';

function gainDb(rate: number, hz: number) {
  const d = new Downsampler(rate);
  const out: number[] = [];
  for (let i = 0; i < rate; i += 128)
    out.push(...d.push(Float32Array.from({ length: 128 }, (_, j) => Math.sin((2 * Math.PI * hz * (i + j)) / rate))));
  const mid = out.slice(1000, 15000);
  return 10 * Math.log10((2 * mid.reduce((a, v) => a + v * v, 0)) / mid.length);
}

for (const rate of [44100, 48000])
  test(`${rate}Hz: keeps the voice band, blocks above 8kHz`, () => {
    for (const hz of [200, 1000, 4000, 6000]) assert.ok(Math.abs(gainDb(rate, hz)) < 0.5, `${hz}Hz ${gainDb(rate, hz)}dB`);
    for (const hz of [9000, 10000, 12000, 15000]) assert.ok(gainDb(rate, hz) < -40, `${hz}Hz ${gainDb(rate, hz)}dB`);
  });

test('44.1k -> 16k: total length survives chunked input (within the 16-sample filter delay)', () => {
  const d = new Downsampler(44100);
  let total = 0;
  for (let i = 0; i < 100; i++) total += d.push(new Float32Array(441)).length;
  assert.ok(Math.abs(total - 16000) <= 17, `got ${total}`);
});

test('rejects a bad sample rate', () => {
  assert.throws(() => new Downsampler(8000));
});
