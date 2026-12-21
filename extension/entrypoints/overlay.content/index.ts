import { isContentMsg, type ContentMsg } from '@/src/messages';

const HIDE_AFTER_MS = 6000;

export default defineContentScript({
  matches: [],
  registration: 'runtime',
  main(ctx) {
    const w = window as unknown as { __livetabsubsOverlay?: boolean };
    if (w.__livetabsubsOverlay) return;
    w.__livetabsubsOverlay = true;

    const host = document.createElement('div');
    const root = host.attachShadow({ mode: 'closed' });
    const css = new CSSStyleSheet(); // in Firefox the page CSP blocks <style> tags
    css.replaceSync(`
      :host { all: initial; position: fixed; left: 50%; bottom: 8%; transform: translateX(-50%);
        z-index: 2147483647; pointer-events: none; width: min(90vw, 1100px); }
      .box { font: 600 clamp(14px, 2.6vw, 24px)/1.45 system-ui, 'Microsoft YaHei', sans-serif; overflow-wrap: anywhere; color: #fff; text-align: center;
        text-shadow: 0 0 4px #000, 0 0 2px #000; }
      .line { background: rgba(0,0,0,.55); border-radius: 6px; padding: 2px 10px; margin-top: 4px;
        display: inline-block; max-width: 100%; }
      .src { font-size: .67em; font-weight: 500; opacity: .85; display: block; }
      .dst { display: block; }
      .only .src { font-size: inherit; font-weight: inherit; opacity: 1; }
      .prev { opacity: .75; }
      .unstable { opacity: .6; }
      .pending { opacity: .5; }
      .singing { font-style: italic; color: #ffe8a3; }
      .singing .dst::before { content: '♪ '; }
      .notice { font-size: 13px; font-weight: 500; color: #ffd27a; }
      .hidden { display: none; }
    `);
    root.adoptedStyleSheets = [css];
    root.innerHTML = `
    <div class="box" role="status" aria-live="polite">
      <div><span class="line notice hidden" id="notice"></span></div>
      <div><span class="line prev hidden" id="prev"></span></div>
      <div><span class="line hidden" id="final"><span class="src"><span id="src"></span></span><span class="dst" id="dst"></span></span></div>
      <div><span class="line hidden" id="partial"><span id="stable"></span><span class="unstable" id="rest"></span></span></div>
    </div>`;
    const $ = (id: string) => root.getElementById(id)!;
    const noticeEl = $('notice');
    const prevEl = $('prev');
    const finalEl = $('final');
    const srcEl = $('src');
    const dstEl = $('dst');
    const partialEl = $('partial');
    const stableEl = $('stable');
    const restEl = $('rest');
    for (const e of [srcEl, dstEl, prevEl, partialEl]) e.dir = 'auto';
    let currentId = -1;
    let prevId = -1;
    let hideTimer = 0;

    // Only the top layer is drawn over a fullscreen <video> or <iframe>. Show it again when fullscreen starts later.
    host.popover = 'manual';
    const place = () => {
      if (!host.isConnected) document.documentElement.appendChild(host);
      if (host.matches(':popover-open')) host.hidePopover();
      host.showPopover();
    };
    place();
    document.addEventListener('fullscreenchange', place);

    const show = (el: HTMLElement, on: boolean) => el.classList.toggle('hidden', !on);
    const hideLater = () => {
      clearTimeout(hideTimer);
      hideTimer = window.setTimeout(() => {
        show(finalEl, false);
        show(prevEl, false);
      }, HIDE_AFTER_MS);
    };

    const handle = (m: ContentMsg) => {
      switch (m.type) {
        case 'partial':
          stableEl.textContent = m.stable;
          restEl.textContent = m.text.slice(m.stable.length);
          show(partialEl, m.text.length > 0);
          break;
        case 'final':
          if (finalEl.classList.contains('hidden')) show(prevEl, false);
          else if (!dstEl.classList.contains('pending')) {
            prevEl.textContent = (finalEl.classList.contains('only') ? srcEl : dstEl).textContent;
            show(prevEl, true);
          }
          prevId = currentId;
          currentId = m.id;
          srcEl.textContent = m.text;
          dstEl.textContent = '…';
          dstEl.classList.toggle('pending', m.mt);
          show(dstEl, m.mt);
          finalEl.classList.toggle('only', !m.mt);
          finalEl.classList.toggle('singing', m.kind === 'singing');
          show(finalEl, true);
          show(partialEl, false);
          hideLater();
          break;
        case 'translation':
          if (m.id === currentId) {
            dstEl.textContent = m.text;
            dstEl.classList.remove('pending');
            show(finalEl, true);
          } else if (m.id === prevId) {
            prevEl.textContent = m.text;
            show(prevEl, true);
          } else return;
          hideLater();
          break;
        case 'notice':
          noticeEl.textContent = m.text;
          show(noticeEl, m.text.length > 0);
          break;
        case 'stop':
          remove();
      }
    };
    const remove = () => {
      clearTimeout(hideTimer);
      document.removeEventListener('fullscreenchange', place);
      try {
        browser.runtime.onMessage.removeListener(onMessage);
      } catch {} // the API throws once the extension is gone
      host.remove();
      w.__livetabsubsOverlay = false;
    };
    const onMessage = (m: unknown, sender: Browser.runtime.MessageSender) => {
      if (sender.id === browser.runtime.id && isContentMsg(m)) handle(m);
    };
    browser.runtime.onMessage.addListener(onMessage);
    // After an extension reload no stop message can arrive. WXT notices only when asked, so ask every second.
    ctx.onInvalidated(remove);
    ctx.setInterval(() => void ctx.isInvalid, 1000);
  },
});
