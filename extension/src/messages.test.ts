import { test } from 'node:test';
import assert from 'node:assert/strict';
import { helperToContent, isContentMsg, isMsg, statusNotice, userError } from './messages.ts';

test('helper output: converts valid messages, rejects bad ones', () => {
  assert.deepEqual(helperToContent({ type: 'final', id: 1, tabId: 3, text: 'こんにちは', asrMs: 200 }), {
    tabId: 3,
    msg: { target: 'content', type: 'final', id: 1, text: 'こんにちは', kind: 'speech', mt: true },
  });
  assert.equal(helperToContent({ type: 'final', id: 2, tabId: 3, text: '♪', kind: 'singing' })?.msg.type, 'final');
  assert.deepEqual(helperToContent({ type: 'final', id: 3, tabId: 3, text: 'x', kind: '<img>' })?.msg, {
    target: 'content', type: 'final', id: 3, text: 'x', kind: 'speech', mt: true,
  });
  assert.deepEqual(helperToContent({ type: 'translation', id: 3, tabId: 3, text: '안녕' })?.msg, {
    target: 'content', type: 'translation', id: 3, text: '안녕',
  });
  assert.equal(helperToContent({ type: 'translation', tabId: 3, text: '안녕' }), null);
  assert.equal(helperToContent({ type: 'final', id: 1, tabId: '3', text: 'x' }), null);
  assert.equal(helperToContent({ type: 'partial', tabId: 3, text: 'x' }), null);
  assert.equal(helperToContent({ type: 'final', id: 1, tabId: 3, text: 'x'.repeat(5000) }), null);
  assert.equal(helperToContent({ type: 'stats', tabId: 3 }), null);
});

test('message validation', () => {
  assert.ok(isContentMsg({ target: 'content', type: 'stop' }));
  assert.ok(!isContentMsg({ target: 'content', type: 'final', text: 1 }));
  assert.ok(!isMsg({ target: 'background', type: 'audio', tabId: 1, pcm: 'x'.repeat(300 * 1024) }));
});

test('picks only the errors meant for the user', () => {
  assert.equal(userError({ type: 'error', message: 'No model', user: true }), 'No model');
  assert.equal(userError({ type: 'error', message: 'translate: ValueError' }), null);
  assert.equal(userError({ type: 'error', message: 1, user: true }), null);
});

test('low VRAM notice', () => {
  assert.equal(statusNotice({ type: 'status', message: 'features', features: ['mt'] }), '');
  assert.match(statusNotice({ type: 'status', message: 'features', features: [] }) ?? '', /paused/);
  assert.equal(statusNotice({ type: 'status', message: 'features', features: [], wanted: ['separation'] }), '');
  assert.equal(statusNotice({ type: 'status', message: 'asr ready' }), null);
  assert.match(statusNotice({ type: 'status', message: 'low vram' }) ?? '', /Waiting/);
});
