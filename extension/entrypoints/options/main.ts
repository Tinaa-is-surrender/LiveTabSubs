import { HELPER, HELPER_KEY, type HelperState } from '@/src/messages';
import { ASR_CPU_KEY, ASR_LANGS, DEV_MODE_KEY, LANGUAGE_KEY, MODEL_KINDS, MODELS_KEY, parseLanguage, parseModels, parseTarget, RESTART_KEYS, TARGET_KEY, TARGET_LANGS, type ModelKind } from '@/src/settings';

const $ = (id: string) => document.getElementById(id)!;
const save = $('save') as HTMLButtonElement;

const KIND_TEXT: Record<ModelKind, [string, string]> = {
  asr: ['Speech recognition (required)', 'Turns speech into text. Download and select one before you can start.'],
  mt: ['Translation', 'Translates the text into your subtitle language. Without it, only original subtitles are shown.'],
  separation: ['Vocal separation', 'Reduces music and sound effects so voices are easier to recognize.'],
  classifier: ['Sound detection', 'Tells speech, singing and music apart.'],
};

interface Model { id: string; kind: ModelKind; title: string; size_gb: number; vram_gb: number; installed: boolean }
const str = (v: unknown) => typeof v === 'string' && v.length <= 500;
function isModel(m: unknown): m is Model {
  const o = m as Record<string, unknown>;
  return typeof m === 'object' && m !== null && str(o.id) && MODEL_KINDS.includes(o.kind as ModelKind) && str(o.title)
    && typeof o.size_gb === 'number' && typeof o.vram_gb === 'number' && typeof o.installed === 'boolean';
}

let port: Browser.runtime.Port | null = null;
let models: Model[] = [];
let saved = parseModels(undefined);
let picked = saved;
let savedDev = false;
let pickedDev = false;
let savedLang = '';
let pickedLang = '';
let savedTarget = '';
let pickedTarget = '';
let savedCpu = false;
let pickedCpu = false;
let downloading: string | null = null;
let justSaved = false;
interface Progress { text: string; done?: number; total?: number }
const progress: Record<string, Progress> = {};

function showModelStatus(text: string) {
  $('modelStatus').textContent = text;
}

const progressText = (p?: Progress) => p?.total
  ? `${Math.floor((100 * (p.done ?? 0)) / p.total)}% · ${gb(p.done ?? 0)} / ${gb(p.total)}GB · ${p.text}`
  : p?.text ?? '';

function connect() {
  $('reconnect').hidden = true;
  showModelStatus('Getting the model list from the helper…');
  const p = browser.runtime.connectNative(HELPER);
  p.onMessage.addListener((m: unknown) => {
    const o = (typeof m === 'object' && m !== null ? m : {}) as Record<string, unknown>;
    if (o.type === 'models' && Array.isArray(o.list)) {
      models = o.list.filter(isModel);
      downloading = str(o.downloading) ? (o.downloading as string) : null;
      showModelStatus('');
    } else if (o.type === 'download' && str(o.id) && str(o.text)) {
      const id = o.id as string;
      const num = (v: unknown) => (typeof v === 'number' && v >= 0 ? v : 0);
      progress[id] = o.state === 'error'
        ? { text: `Download failed: ${o.text}` }
        : { text: o.text as string, done: num(o.done), total: num(o.total) };
      if (o.state === 'progress') {
        const bar = document.getElementById('bar') as HTMLProgressElement | null;
        if (downloading === id && bar) { // a full redraw would drop the pressed Cancel button and the focus
          bar.max = progress[id].total || 1;
          bar.value = progress[id].done ?? 0;
          $('barText').textContent = progressText(progress[id]);
          return;
        }
        downloading = id;
      } else {
        downloading = null;
        if (o.state === 'cancelled') delete progress[id];
        if (o.state === 'done') {
          delete progress[id];
          const kind = models.find((x) => x.id === id)?.kind;
          if (kind && !picked[kind]) picked = { ...picked, [kind]: id };
        }
        if (o.state !== 'error') p.postMessage({ type: 'models' });
      }
    } else if (o.type === 'deleted' && str(o.id) && str(o.text)) {
      const id = o.id as string;
      if (o.ok === true) {
        delete progress[id];
        const kind = models.find((x) => x.id === id)?.kind;
        if (kind && picked[kind] === id) picked = { ...picked, [kind]: '' };
        if (kind && saved[kind] === id) {
          saved = { ...saved, [kind]: '' };
          void browser.storage.local.set({ [MODELS_KEY]: saved });
        }
        p.postMessage({ type: 'models' });
      } else progress[id] = { text: o.text as string };
    } else if (o.type === 'error' && str(o.message)) showModelStatus(`Helper error: ${o.message}`);
    renderModels();
  });
  p.onDisconnect.addListener(() => {
    port = null;
    if (downloading) progress[downloading] = { text: 'Download interrupted' };
    downloading = null;
    showModelStatus('Could not connect to the helper. Run install.bat in the LiveTabSubs folder, then press Reconnect. If you moved the folder, run install.bat again.');
    $('reconnect').hidden = false;
    renderModels();
  });
  p.postMessage({ type: 'models' });
  port = p;
}

function el<K extends keyof HTMLElementTagNameMap>(tag: K, props: object = {}, ...kids: Node[]): HTMLElementTagNameMap[K] {
  const e = Object.assign(document.createElement(tag), props);
  e.append(...kids);
  return e;
}

const gb = (b: number) => (b / 2 ** 30).toFixed(b < 2 ** 30 ? 2 : 1);

const HOLD_MS = 1600; // keep in sync with .del.hold in index.html
let holding = false; // redrawing would interrupt the hold, so it waits
let renderLater = false;
function holdToRun(btn: HTMLButtonElement, run: () => void) {
  let timer = 0;
  const stop = () => {
    clearTimeout(timer);
    timer = 0;
    btn.classList.remove('hold');
    holding = false;
    if (renderLater) renderModels();
  };
  const start = () => {
    if (btn.disabled || timer) return;
    holding = true;
    btn.classList.add('hold');
    timer = window.setTimeout(() => {
      stop();
      run();
    }, HOLD_MS);
  };
  btn.addEventListener('pointerdown', start);
  for (const ev of ['pointerup', 'pointerleave', 'pointercancel', 'blur'] as const) btn.addEventListener(ev, stop);
  btn.addEventListener('keydown', (e) => (e.key === ' ' || e.key === 'Enter') && !e.repeat && (e.preventDefault(), start()));
  btn.addEventListener('keyup', (e) => (e.key === ' ' || e.key === 'Enter') && stop());
}

function modelCard(m: Model) {
  const on = picked[m.kind] === m.id;
  const input = el('input', { type: 'radio', name: m.kind, checked: on, disabled: !m.installed });
  input.addEventListener('change', () => {
    picked = { ...picked, [m.kind]: m.id };
    renderModels();
  });
  input.addEventListener('keydown', (e) => {
    if (e.key !== ' ' || !on) return;
    e.preventDefault();
    picked = { ...picked, [m.kind]: '' };
    renderModels();
  });
  const p = progress[m.id];
  const busy = downloading === m.id;
  const get = el('button', { type: 'button', textContent: 'Download', hidden: m.installed || busy, disabled: !port || downloading !== null });
  get.addEventListener('click', () => {
    downloading = m.id;
    progress[m.id] = { text: 'Starting…' };
    port?.postMessage({ type: 'download', id: m.id });
    renderModels();
  });
  const cancel = el('button', { type: 'button', textContent: 'Cancel', hidden: !busy });
  cancel.addEventListener('click', () => {
    progress[m.id] = { text: 'Cancelling…' };
    port?.postMessage({ type: 'cancel' });
    renderModels();
  });
  const inUse = saved[m.kind] === m.id && translating; // the helper has these files open
  const del = el('button', {
    type: 'button', className: 'del', hidden: !m.installed, disabled: !port || inUse,
    title: inUse ? 'In use. Turn translation off to delete it' : 'Press and hold to delete',
  }, el('span', { textContent: 'Delete' }));
  holdToRun(del, () => port?.postMessage({ type: 'delete', id: m.id }));
  for (const [k, e] of Object.entries({ pick: input, get, cancel, del })) e.dataset.key = `${m.id}|${k}`;
  const bar = busy
    ? [el('progress', { id: 'bar', max: p?.total || 1, value: p?.done ?? 0 }),
      el('p', { id: 'barText', className: 'sub', textContent: progressText(p) }),
      el('p', { className: 'sub', textContent: 'Closing or reloading this tab stops the download.' })]
    : [];
  const c = el('div', { className: m.installed ? 'model pick' : 'model' },
    el('div', { className: 'top' },
      el('label', {}, input, el('strong', { textContent: m.title })),
      el('div', { className: 'right' },
        el('span', { className: 'sub', textContent: `${m.size_gb}GB · about ${m.vram_gb}GB VRAM` }),
        el('span', { className: 'state', textContent: busy ? '' : p?.text ?? '' }), get, cancel, del)),
    ...bar);
  c.addEventListener('click', (e) => {
    if ((e.target as Element).closest('button') || !m.installed) return;
    e.preventDefault();
    // A radio button can only be turned on by default.
    picked = { ...picked, [m.kind]: on ? '' : m.id };
    renderModels();
  });
  return c;
}

function renderModels() {
  renderLater = holding;
  if (holding) return;
  const focused = (document.activeElement as HTMLElement | null)?.dataset.key;
  $('kinds').replaceChildren(...(models.length ? MODEL_KINDS : []).map((kind) => {
    const [title, desc] = KIND_TEXT[kind];
    return el('section', {},
      el('h3', { textContent: title }),
      el('p', { className: 'sub', textContent: desc }),
      el('div', { className: 'list' }, ...models.filter((m) => m.kind === kind).map(modelCard)));
  }));
  if (focused) {
    const same = [...document.querySelectorAll<HTMLButtonElement | HTMLInputElement>('[data-key]')]
      .filter((e) => e.dataset.key!.split('|')[0] === focused.split('|')[0] && !e.hidden && !e.disabled);
    (same.find((e) => e.dataset.key === focused) ?? same.at(-1))?.focus({ preventScroll: true });
  }
  const changed = changedKeys();
  if (changed.length) justSaved = false;
  const noAsr = changed.includes(MODELS_KEY) && !picked.asr;
  save.disabled = !changed.length || noAsr;
  $('saveNote').textContent = noAsr
    ? 'Select a speech recognition module to save'
    : translating && changed.some((k) => RESTART_KEYS.includes(k)) ? 'Saving restarts the translator' : justSaved ? 'Saved' : '';
}

$('reconnect').addEventListener('click', connect);
window.addEventListener('beforeunload', (e) => {
  if (downloading !== null) e.preventDefault(); // closing the tab ends the helper and the download
});

function changedKeys() {
  return [
    ...(MODEL_KINDS.some((k) => picked[k] !== saved[k]) ? [MODELS_KEY] : []),
    ...(pickedDev !== savedDev ? [DEV_MODE_KEY] : []),
    ...(pickedLang !== savedLang ? [LANGUAGE_KEY] : []),
    ...(pickedTarget !== savedTarget ? [TARGET_KEY] : []),
    ...(pickedCpu !== savedCpu ? [ASR_CPU_KEY] : []),
  ];
}

save.addEventListener('click', async () => {
  save.disabled = true;
  const values: Record<string, unknown> = { [MODELS_KEY]: picked, [DEV_MODE_KEY]: pickedDev, [LANGUAGE_KEY]: pickedLang, [TARGET_KEY]: pickedTarget, [ASR_CPU_KEY]: pickedCpu };
  // Changed keys only: writing a RESTART_KEYS key restarts the helper.
  await browser.storage.local.set(Object.fromEntries(changedKeys().map((k) => [k, values[k]])));
  saved = picked;
  savedDev = pickedDev;
  savedLang = pickedLang;
  savedTarget = pickedTarget;
  savedCpu = pickedCpu;
  justSaved = true;
  renderModels();
});

let translating = false;
const readHelper = (v: unknown) => (translating = ['loading', 'ready'].includes((v as HelperState | undefined)?.state ?? 'off'));
browser.storage.session.onChanged.addListener((c) => {
  if (HELPER_KEY in c) {
    readHelper(c[HELPER_KEY].newValue);
    renderModels();
  }
});
readHelper((await browser.storage.session.get(HELPER_KEY))[HELPER_KEY]);
const dev = $('devMode') as HTMLInputElement;
dev.addEventListener('change', () => {
  pickedDev = dev.checked;
  renderModels();
});
dev.checked = savedDev = pickedDev = (await browser.storage.local.get(DEV_MODE_KEY))[DEV_MODE_KEY] === true;
const device = $('asrDevice') as HTMLSelectElement;
device.addEventListener('change', () => {
  pickedCpu = device.value === 'cpu';
  renderModels();
});
savedCpu = pickedCpu = (await browser.storage.local.get(ASR_CPU_KEY))[ASR_CPU_KEY] === true;
device.value = pickedCpu ? 'cpu' : 'gpu';
const target = $('target') as HTMLSelectElement;
target.append(...Object.entries(TARGET_LANGS).map(([value, textContent]) => el('option', { value, textContent })));
target.addEventListener('change', () => {
  pickedTarget = target.value;
  renderModels();
});
target.value = savedTarget = pickedTarget = parseTarget((await browser.storage.local.get(TARGET_KEY))[TARGET_KEY]);
const lang = $('language') as HTMLSelectElement;
lang.append(...Object.entries(ASR_LANGS).map(([value, textContent]) => el('option', { value, textContent })));
lang.addEventListener('change', () => {
  pickedLang = lang.value;
  renderModels();
});
lang.value = savedLang = pickedLang = parseLanguage((await browser.storage.local.get(LANGUAGE_KEY))[LANGUAGE_KEY]);
saved = picked = parseModels((await browser.storage.local.get(MODELS_KEY))[MODELS_KEY]);
connect();
