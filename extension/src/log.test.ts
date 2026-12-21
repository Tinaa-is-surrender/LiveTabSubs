import { test } from 'node:test';
import assert from 'node:assert/strict';
import { toLog } from './log.ts';
import { parseSettings } from './settings.ts';

test('log lines: drop reason, scores, bad input', () => {
  const d = toLog({ type: 'dropped', raw: '', reason: 'nonvocal', audioSec: 1.2, scores: { speech: 0.03, music: 0.5 } }, 1);
  assert.deepEqual(d, { t: 1, kind: 'drop', text: '(not recognized)', detail: 'not a voice · length 1.2s · speech 0.03 · music 0.5' });
  assert.equal(toLog({ type: 'final', text: 'x'.repeat(9999), scores: 'bad' }, 1)?.text.length, 500);
  assert.match(toLog({ type: 'status', message: 'features', features: ['mt', 1] }, 1)?.text ?? '', /translation/);
  assert.equal(toLog({ type: 'partial', text: 'x' }, 1), null);
  assert.equal(toLog(null, 1), null);
});

test('settings: everything is on unless turned off', () => {
  assert.deepEqual(parseSettings(undefined), { mt: true, separation: true, classifier: true, partial: true });
  assert.deepEqual(parseSettings({ separation: false, mt: 'no', extra: 1 }), {
    mt: true, separation: false, classifier: true, partial: true,
  });
});
