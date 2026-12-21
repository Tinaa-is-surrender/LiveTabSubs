// Firefox has no tabCapture, so sound is taken from the page's media elements.
// createMediaElementSource cannot be undone: closing ctx would mute the video, so it stays open after a stop.
// mozCaptureStream ignores volume and mute, so it is not used.
// shortcut: top frame only, players in other-origin iframes need permission for their site
import { mediaBlocker } from '@/src/media';
import { isMsg, type Msg } from '@/src/messages';
import { pcmSink } from '@/src/pcm';

export default defineContentScript({
  matches: [],
  registration: 'runtime',
  include: ['firefox'],
  main() {
    const w = window as unknown as { __livetabsubsCapture?: boolean };
    if (w.__livetabsubsCapture) return;
    w.__livetabsubsCapture = true;

    const captured = new WeakSet<HTMLMediaElement>();
    let any = false;
    let ctx: AudioContext | null = null;
    let bus: GainNode | null = null;
    let session: { tabId: number; tap: ScriptProcessorNode } | null = null;

    const notify = (msg: Msg) => void browser.runtime.sendMessage(msg).catch(() => {});

    async function attach(el: HTMLMediaElement): Promise<string | null> {
      if (captured.has(el)) return null;
      const why = mediaBlocker({ src: el.currentSrc, cors: el.crossOrigin !== null, drm: el.mediaKeys !== null }, location.href);
      if (why) return why;
      if (!ctx || !bus) {
        ctx = new AudioContext();
        bus = ctx.createGain();
        bus.connect(ctx.destination);
      }
      if (ctx.state !== 'running')
        await Promise.race([ctx.resume().catch(() => {}), new Promise((r) => setTimeout(r, 1000))]);
      // Connecting to a suspended ctx would freeze the video.
      if (ctx.state !== 'running') return 'The browser is blocking audio. Click the page once, then turn it on again';
      if (captured.has(el)) return null; // another event took it while we waited
      try {
        ctx.createMediaElementSource(el).connect(bus);
      } catch {
        return 'The page is already using this video\'s audio. Reload it and turn it on again';
      }
      captured.add(el);
      any = true;
      return null;
    }

    async function start(tabId: number): Promise<string | undefined> {
      if (session) return;
      const playing = [...document.querySelectorAll<HTMLMediaElement>('video, audio')].filter((el) => !el.paused);
      const errors: string[] = [];
      for (const el of playing) {
        const why = await attach(el);
        if (why) errors.push(why);
      }
      if (errors.length > 0 && errors.length === playing.length) return errors[0];
      if (!ctx || !bus) {
        ctx = new AudioContext();
        bus = ctx.createGain();
        bus.connect(ctx.destination);
      }
      // shortcut: AudioWorklet is blocked by page CSP, switch when Firefox supports tabCapture
      const tap = ctx.createScriptProcessor(4096, 1, 1);
      const push = pcmSink(ctx.sampleRate, (pcm) => notify({ target: 'background', type: 'audio', tabId, pcm }));
      tap.onaudioprocess = (e) => {
        const buf = new Float32Array(e.inputBuffer.length);
        e.inputBuffer.copyFromChannel(buf, 0); // the page's array is not readable directly
        push(buf);
      };
      bus.connect(tap);
      tap.connect(ctx.destination); // events need this connection, the output is silent
      document.addEventListener('playing', onPlaying, true);
      session = { tabId, tap };
    }

    function onPlaying(e: Event) {
      if (!(e.target instanceof HTMLMediaElement)) return;
      void attach(e.target).then((why) => {
        if (why && !any) stop(why);
      });
    }

    function stop(reason: string) {
      if (!session) return;
      const { tabId, tap } = session;
      session = null;
      document.removeEventListener('playing', onPlaying, true);
      tap.onaudioprocess = null;
      bus?.disconnect(tap);
      tap.disconnect();
      notify({ target: 'background', type: 'stopped', tabId, reason });
    }

    window.addEventListener('pagehide', () => stop('page-left'));
    browser.runtime.onMessage.addListener((m, sender, reply) => {
      if (sender.id !== browser.runtime.id || !isMsg(m) || m.target !== 'capture') return;
      if (m.type === 'stop') return void stop('user');
      start(m.tabId).then(reply, (e) => reply(String(e)));
      return true;
    });
  },
});
