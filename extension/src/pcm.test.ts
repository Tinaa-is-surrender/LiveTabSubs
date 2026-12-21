import { test } from 'node:test';
import assert from 'node:assert/strict';
import { floatToInt16Base64 } from './pcm.ts';

test('int16 little-endian conversion and clipping', () => {
  const b = Buffer.from(floatToInt16Base64(Float32Array.from([0, 1, -1, 2, 0.5])), 'base64');
  const got = [0, 1, 2, 3, 4].map((i) => b.readInt16LE(i * 2));
  assert.deepEqual(got, [0, 32767, -32768, 32767, 16383]);
});
