import assert from 'node:assert/strict';
import { test } from 'node:test';
import { mediaBlocker } from './media.ts';

test('blocks only videos that capture would mute', () => {
  const page = 'https://www.youtube.com/watch?v=x';
  const m = (src: string, cors = false, drm = false) => mediaBlocker({ src, cors, drm }, page);
  assert.equal(m('blob:https://www.youtube.com/1234'), null);
  assert.equal(m('https://www.youtube.com/a.mp4'), null);
  assert.equal(m(''), null);
  assert.equal(m('https://cdn.example.com/a.mp4', true), null);
  assert.match(m('https://cdn.example.com/a.mp4')!, /another site/);
  assert.match(m('http://www.youtube.com/a.mp4')!, /another site/);
  assert.match(m('blob:https://www.youtube.com/1', false, true)!, /DRM/);
});
