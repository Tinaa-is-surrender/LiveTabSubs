// The service worker can stop at any time, so state is kept in storage.session (memory only).
import { isPageInfo, readPageInfo, type PageInfo } from '@/src/pageinfo';
import { formatLog, LOG_KEY, LOG_MAX, toLog, type LogEntry } from '@/src/log';
import {
  ACTIVE_KEY, HELPER, HELPER_KEY, helperToContent, isMsg, statusNotice, userError, type ContentMsg, type HelperState, type Msg,
} from '@/src/messages';
import {
  DEV_MODE_KEY, LOG_DIR_KEY, LOG_FILE_KEY, MODELS_KEY, parseLogDir, parseModels, parseSettings, RESTART_KEYS, SETTINGS_KEY,
  ASR_CPU_KEY, LANGUAGE_KEY, parseLanguage, parseTarget, TARGET_KEY,
} from '@/src/settings';

const OFFSCREEN_PATH = '/offscreen.html';

export default defineBackground(() => {
  const action = browser.action ?? browser.browserAction;
  let creating: Promise<void> | null = null;
  let helper: Browser.runtime.Port | null = null;
  const contexts = new Map<number, PageInfo>(); // shortcut: worker memory only, the open helper port keeps the worker alive
  let logQueue: Promise<unknown> = Promise.resolve(); // one at a time: overlapping read-then-write loses entries

  function addLog(entry: LogEntry) {
    helper?.postMessage({ type: 'log', line: formatLog(entry) });
    logQueue = logQueue
      .then(async () => {
        const r = await browser.storage.session.get(LOG_KEY);
        const log = [...((r[LOG_KEY] as LogEntry[] | undefined) ?? []), entry].slice(-LOG_MAX);
        await browser.storage.session.set({ [LOG_KEY]: log });
      })
      .catch(() => {});
  }

  const helperState: HelperState = { state: 'off', features: [] };
  function setHelper(change: Partial<HelperState>) {
    void browser.storage.session.set({ [HELPER_KEY]: Object.assign(helperState, change) });
  }

  async function settingsMsg() {
    const r = await browser.storage.local.get([SETTINGS_KEY, LOG_DIR_KEY, LOG_FILE_KEY, MODELS_KEY, DEV_MODE_KEY, LANGUAGE_KEY, TARGET_KEY, ASR_CPU_KEY]);
    return {
      type: 'settings', ...parseSettings(r[SETTINGS_KEY]), logDir: parseLogDir(r[LOG_DIR_KEY]),
      logFile: r[DEV_MODE_KEY] === true && r[LOG_FILE_KEY] === true, // never write a log while its switch is hidden
      models: parseModels(r[MODELS_KEY]),
      language: parseLanguage(r[LANGUAGE_KEY]),
      target: parseTarget(r[TARGET_KEY]),
      asrCpu: r[ASR_CPU_KEY] === true,
    };
  }

  async function connectHelper() {
    if (helper) return helper;
    const settings = await settingsMsg();
    if (helper) return helper; // another tab connected while we waited
    const port = browser.runtime.connectNative(HELPER);
    port.onMessage.addListener((m: unknown) => {
      const o = m as { type?: unknown };
      if (typeof m !== 'object' || m === null || typeof o.type !== 'string') return;
      const fwd = helperToContent(m);
      if (fwd) void toTab(fwd.tabId, fwd.msg);
      const notice = statusNotice(m);
      if ((m as { message?: unknown }).message === 'low vram') setHelper({ error: notice ?? '' });
      if (notice !== null)
        void getActive().then((tabs) => tabs.forEach((t) => toTab(t, { target: 'content', type: 'notice', text: notice })));
      const failed = userError(m);
      if (failed !== null) setHelper({ error: failed });
      const s = m as { message?: unknown; features?: unknown };
      if (o.type === 'status' && s.message === 'features' && Array.isArray(s.features))
        setHelper({ features: s.features.filter((f) => typeof f === 'string') });
      if (o.type === 'status' && s.message === 'asr ready')
        setHelper({ state: 'ready', ...(helperState.error === statusNotice({ type: 'status', message: 'low vram' }) && { error: '' }) });
      const entry = toLog(m, Date.now());
      if (entry) addLog(entry);
    });
    port.onDisconnect.addListener(() => {
      const why = browser.runtime.lastError?.message ?? (port as { error?: Error }).error?.message ?? '';
      if (helper !== port) return; // disconnected on purpose
      helper = null;
      addLog({ t: Date.now(), kind: 'error', text: `Helper disconnected: ${why}`, detail: '' });
      // No automatic restart: the same cause could stop it again.
      void getActive()
        .then(async (tabs) => {
          for (const tabId of tabs) {
            await toCapture({ target: 'capture', type: 'stop', tabId }).catch(() => {});
            await markStopped(tabId);
          }
        })
        .finally(() => setHelper({ state: 'lost', features: [] }));
    });
    port.postMessage({ type: 'hello' });
    port.postMessage(settings);
    setHelper({ state: 'loading', features: [], error: '' });
    helper = port;
    return port;
  }

  async function restartHelper() {
    const old = helper;
    if (!old) return;
    helper = null;
    old.disconnect();
    const tabs = await getActive();
    tabs.forEach((t) => toTab(t, { target: 'content', type: 'notice', text: 'Applying new settings… translation will resume shortly' }));
    const port = await connectHelper();
    for (const t of tabs) {
      const ctx = contexts.get(t);
      if (ctx) port.postMessage({ type: 'context', tabId: t, ...ctx });
    }
    addLog({ t: Date.now(), kind: 'info', text: 'Helper restarted with new settings', detail: '' });
  }

  async function getActive(): Promise<number[]> {
    const r = await browser.storage.session.get(ACTIVE_KEY);
    return (r[ACTIVE_KEY] as number[] | undefined) ?? [];
  }

  let activeQueue: Promise<unknown> = Promise.resolve(); // one at a time: overlapping read-then-write loses tabs
  function changeActive(change: (tabs: number[]) => number[]): Promise<void> {
    const done = activeQueue.then(async () => browser.storage.session.set({ [ACTIVE_KEY]: change(await getActive()) }));
    activeQueue = done.catch(() => {});
    return done;
  }

  async function ensureOffscreen() {
    const contexts = await browser.runtime.getContexts({ contextTypes: ['OFFSCREEN_DOCUMENT'] });
    if (contexts.length > 0) return;
    creating ??= browser.offscreen
      .createDocument({
        url: browser.runtime.getURL(OFFSCREEN_PATH),
        reasons: ['USER_MEDIA'],
        justification: 'Captures tab audio for local speech recognition',
      })
      .finally(() => (creating = null));
    await creating;
  }

  async function markStopped(tabId: number) {
    await changeActive((tabs) => tabs.filter((t) => t !== tabId));
    contexts.delete(tabId);
    await action.setBadgeText({ tabId, text: '' }).catch(() => {});
    helper?.postMessage({ type: 'stop', tabId });
    await toTab(tabId, { target: 'content', type: 'stop' });
    if ((await getActive()).length === 0) {
      if (!import.meta.env.FIREFOX) await browser.offscreen.closeDocument().catch(() => {});
      helper?.disconnect();
      helper = null;
      setHelper({ state: 'off', features: [] });
    }
  }

  function toTab(tabId: number, msg: ContentMsg) {
    return browser.tabs.sendMessage(tabId, msg).catch(() => {});
  }

  function toCapture(msg: Msg): Promise<unknown> {
    return import.meta.env.FIREFOX ? browser.tabs.sendMessage(msg.tabId, msg) : browser.runtime.sendMessage(msg);
  }

  async function sendPageInfo(tabId: number, port: Browser.runtime.Port) {
    const [info] = await browser.scripting.executeScript({ target: { tabId }, func: readPageInfo }).catch(() => []);
    if (!isPageInfo(info?.result) || helper !== port) return;
    contexts.set(tabId, info.result);
    port.postMessage({ type: 'context', tabId, ...info.result });
  }

  // Chromium keeps capturing after a page load, but the overlay and badge are gone.
  async function pageReloaded(tabId: number) {
    if (!(await getActive()).includes(tabId)) return;
    try {
      await browser.scripting.executeScript({ target: { tabId }, files: ['/content-scripts/overlay.js'] });
    } catch {
      // activeTab access ends on another site: do not keep listening without subtitles.
      await toCapture({ target: 'capture', type: 'stop', tabId }).catch(() => {});
      await markStopped(tabId);
      setHelper({ error: 'Translation was turned off because the page changed. Turn it on again to continue' });
      return;
    }
    if (!(await getActive()).includes(tabId)) return void toTab(tabId, { target: 'content', type: 'stop' });
    await action.setBadgeText({ tabId, text: 'ON' }).catch(() => {});
    if (helper) await sendPageInfo(tabId, helper);
  }
  if (!import.meta.env.FIREFOX)
    browser.tabs.onUpdated.addListener((tabId, change) => {
      if (change.status === 'complete') void pageReloaded(tabId);
    });

  async function toggleTab(tabId: number): Promise<string | undefined> {
    if ((await getActive()).includes(tabId)) {
      await toCapture({ target: 'capture', type: 'stop', tabId }).catch(() => {});
      await markStopped(tabId);
      return;
    }

    setHelper({ error: '' });
    try {
      const streamId = import.meta.env.FIREFOX ? '' : await browser.tabCapture.getMediaStreamId({ targetTabId: tabId });
      await browser.scripting.executeScript({ target: { tabId }, files: ['/content-scripts/overlay.js'] });
      if (import.meta.env.FIREFOX)
        await browser.scripting.executeScript({ target: { tabId }, files: ['/content-scripts/capture.js'] });
      const port = await connectHelper();
      await sendPageInfo(tabId, port); // shortcut: read on start and page load only, watch the page if sites change it in place
      if (!import.meta.env.FIREFOX) await ensureOffscreen();
      await changeActive((tabs) => [...tabs, tabId]);
      // The helper may have stopped before this tab was registered.
      if (helper !== port) throw new Error('Could not start the helper. Run install.bat again');
      await action.setBadgeText({ tabId, text: 'ON' });
      const why = await toCapture({ target: 'capture', type: 'start', tabId, streamId });
      if (typeof why === 'string') throw new Error(why);
    } catch (e) {
      console.error('[LiveTabSubs] start failed', e);
      await markStopped(tabId);
      return e instanceof Error ? e.message : String(e);
    }
  }

  browser.runtime.onInstalled.addListener(({ reason }) => {
    if (reason === 'install') void browser.runtime.openOptionsPage();
  });
  browser.storage.local.onChanged.addListener((c) => {
    if (RESTART_KEYS.some((k) => k in c)) void restartHelper();
    else if ([SETTINGS_KEY, LOG_DIR_KEY, LOG_FILE_KEY, DEV_MODE_KEY, TARGET_KEY].some((k) => k in c)) void settingsMsg().then((m) => helper?.postMessage(m));
  });

  browser.runtime.onMessage.addListener((m, sender, reply) => {
    if (sender.id !== browser.runtime.id || !isMsg(m) || m.target !== 'background') return;
    if (m.type === 'toggle') {
      if (!sender.url?.startsWith(browser.runtime.getURL('/popup.html'))) return; // content scripts must not turn capture on
      void toggleTab(m.tabId).then((error) => reply({ error }));
      return true; // the response is asynchronous
    }
    if (sender.tab && sender.tab.id !== m.tabId) return; // content scripts may only speak for their own tab
    if (m.type === 'audio') {
      helper?.postMessage({ type: 'audio', tabId: m.tabId, pcm: m.pcm });
    } else if (m.type === 'stopped') {
      if (m.reason === 'user') return;
      addLog({ t: Date.now(), kind: 'error', text: `Audio capture stopped: ${m.reason}`, detail: '' });
      if (m.reason.startsWith('error')) setHelper({ error: 'Could not capture this tab\'s audio. Try turning it on again' });
      void markStopped(m.tabId);
    }
  });
});
