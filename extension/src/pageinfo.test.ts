import assert from 'node:assert/strict';
import { test } from 'node:test';
import { isPageInfo } from './pageinfo.ts';

test('isPageInfo accepts bounded fields only', () => {
  const ok = { title: 't', channel: 'c', game: '' };
  assert.equal(isPageInfo(ok), true);
  assert.equal(isPageInfo({ ...ok, title: 'x'.repeat(201) }), false);
  assert.equal(isPageInfo({ ...ok, game: 1 }), false);
  assert.equal(isPageInfo(null), false);
});
