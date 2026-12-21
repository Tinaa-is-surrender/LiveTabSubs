import { isMsg, type Msg } from '@/src/messages';
import { pcmSink } from '@/src/pcm';

interface Session {
  stream: MediaStream;
  ctx: AudioContext;
}

const sessions = new Map<number, Session>();

function notify(msg: Msg) {
  void browser.runtime.sendMessage(msg).catch(() => {});
}

async function start(tabId: number, streamId: string) {
  if (sessions.has(tabId)) return;
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { mandatory: { chromeMediaSource: 'tab', chromeMediaSourceId: streamId } },
  } as unknown as MediaStreamConstraints);
  const ctx = new AudioContext();
  const s: Session = { stream, ctx };
  sessions.set(tabId, s);
  try {
    await ctx.audioWorklet.addModule(browser.runtime.getURL('/pcm-processor.js'));
    const src = ctx.createMediaStreamSource(stream);
    src.connect(ctx.destination); // tabCapture mutes the tab, so play the sound back
    const node = new AudioWorkletNode(ctx, 'pcm-processor');
    src.connect(node);
    node.connect(ctx.destination); // process() runs only when connected, the output is silent
    const push = pcmSink(ctx.sampleRate, (pcm) => notify({ target: 'background', type: 'audio', tabId, pcm }));
    node.port.onmessage = (e: MessageEvent<Float32Array>) => push(e.data);
    stream.getAudioTracks()[0]?.addEventListener('ended', () => stop(tabId, 'track-ended'));
    console.info(`[LiveTabSubs] tab ${tabId}: capture started (${ctx.sampleRate}Hz)`);
  } catch (e) {
    stop(tabId, `error: ${e}`);
  }
}

function stop(tabId: number, reason: string) {
  const s = sessions.get(tabId);
  if (!s) return;
  sessions.delete(tabId);
  s.stream.getTracks().forEach((t) => t.stop());
  void s.ctx.close();
  notify({ target: 'background', type: 'stopped', tabId, reason });
}

browser.runtime.onMessage.addListener((m, sender) => {
  if (sender.id !== browser.runtime.id || !isMsg(m) || m.target !== 'capture') return;
  if (m.type === 'start') {
    start(m.tabId, m.streamId).catch((e) => {
      sessions.delete(m.tabId);
      notify({ target: 'background', type: 'stopped', tabId: m.tabId, reason: `error: ${e}` });
    });
  } else {
    stop(m.tabId, 'user');
  }
});
