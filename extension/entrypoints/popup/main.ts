import { clock, formatLog, LOG_KEY, type LogEntry } from '@/src/log';
import { ACTIVE_KEY, HELPER_KEY, type HelperState, type Msg } from '@/src/messages';
import {
  DEV_MODE_KEY, LOG_DIR_KEY, LOG_FILE_KEY, MODELS_KEY, parseLogDir, parseModels, parseSettings, SETTINGS_KEY, type Settings,
} from '@/src/settings';

const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;
const toggle = $<HTMLButtonElement>('toggle');
const onlyDrops = $<HTMLInputElement>('onlyDrops');
const inputs = [...document.querySelectorAll<HTMLInputElement>('#features input')];

let tabId: number | undefined;
let busy = false;
let active: number[] = [];
let helper: HelperState = { state: 'off', features: [] };
let log: LogEntry[] = [];
let hasAsr = false;
let hasSeparation = false;
let toggleError = '';

const STATE_TEXT: Record<HelperState['state'], string> = {
  off: 'Helper is off',
  loading: 'Loading models…',
  ready: 'Running',
  lost: 'The helper stopped. Try turning it on again',
};

function render() {
  const on = tabId !== undefined && active.includes(tabId);
  toggle.disabled = busy || tabId === undefined || (!hasAsr && !on);
  toggle.textContent = busy ? '…' : on ? 'On' : 'Off';
  toggle.setAttribute('aria-pressed', String(on));
  toggle.setAttribute('aria-label', on ? 'Stop translating this tab' : 'Translate this tab');
  $('state').textContent = !hasAsr && !on
    ? 'In Settings, download and select a speech recognition module, then press Save'
    : on || helper.state === 'lost'
      ? STATE_TEXT[helper.state]
      : active.length > 0
        ? 'Running in another tab'
        : 'Off';
  const error = toggleError || helper.error || '';
  $('error').textContent = error;
  $('error').hidden = !error;
  const sep = inputs.find((i) => i.name === 'separation')!;
  sep.closest('label')!.querySelector<HTMLElement>('.wait')!.hidden =
    !(sep.checked && hasSeparation && helper.state === 'ready' && !helper.features.includes('separation'));
}

const shownLog = () => (onlyDrops.checked ? log.filter((e) => e.kind === 'drop') : log);

function renderLog() {
  const list = $('log');
  list.replaceChildren(
    ...shownLog()
      .toReversed()
      .map((e) => {
        const li = document.createElement('li');
        const time = document.createElement('time');
        time.textContent = clock(e.t);
        const text = document.createElement('span');
        text.className = e.kind;
        text.textContent = ` ${e.kind === 'drop' ? 'Dropped: ' : e.kind === 'mt' ? '→ ' : ''}${e.text}`;
        const detail = document.createElement('div');
        detail.className = 'sub';
        detail.textContent = e.detail;
        li.append(time, text, detail);
        return li;
      }),
  );
  if (!list.childElementCount) list.append(Object.assign(document.createElement('li'), { className: 'info', textContent: 'No log entries' }));
}

toggle.addEventListener('click', async () => {
  if (tabId === undefined) return;
  busy = true;
  toggleError = '';
  render();
  const msg: Msg = { target: 'background', type: 'toggle', tabId };
  const r = (await browser.runtime.sendMessage(msg).catch((e) => ({ error: String(e) }))) as { error?: string } | undefined;
  busy = false;
  if (r?.error) toggleError = `Could not turn on: ${r.error}`;
  render();
});

for (const input of inputs)
  input.addEventListener('change', () => {
    const s = Object.fromEntries(inputs.map((i) => [i.name, i.checked])) as Settings;
    void browser.storage.local.set({ [SETTINGS_KEY]: s });
    render();
  });

const logDir = $<HTMLInputElement>('logDir');
const logFile = $<HTMLInputElement>('logFile');
logFile.addEventListener('change', () => void browser.storage.local.set({ [LOG_FILE_KEY]: logFile.checked }));
logDir.addEventListener('change', () => void browser.storage.local.set({ [LOG_DIR_KEY]: parseLogDir(logDir.value) }));
$('advanced').addEventListener('click', () => void browser.runtime.openOptionsPage());
onlyDrops.addEventListener('change', renderLog);
$('clear').addEventListener('click', () => void browser.storage.session.set({ [LOG_KEY]: [] }));
$('copy').addEventListener('click', async () => {
  await navigator.clipboard.writeText(shownLog().map(formatLog).join('\n'));
  $('copy').textContent = 'Copied';
  setTimeout(() => ($('copy').textContent = 'Copy'), 1500);
});

function read(r: Record<string, unknown>) {
  if (ACTIVE_KEY in r) active = (r[ACTIVE_KEY] as number[] | undefined) ?? [];
  if (HELPER_KEY in r) helper = (r[HELPER_KEY] as HelperState | undefined) ?? { state: 'off', features: [] };
  if (LOG_KEY in r) log = (r[LOG_KEY] as LogEntry[] | undefined) ?? [];
}

browser.storage.session.onChanged.addListener((c) => {
  read(Object.fromEntries(Object.entries(c).map(([k, v]) => [k, v.newValue])));
  render();
  if (LOG_KEY in c) renderLog();
});

const [tabs, session, local] = await Promise.all([
  browser.tabs.query({ active: true, currentWindow: true }),
  browser.storage.session.get([ACTIVE_KEY, HELPER_KEY, LOG_KEY]),
  browser.storage.local.get([SETTINGS_KEY, LOG_DIR_KEY, LOG_FILE_KEY, MODELS_KEY, DEV_MODE_KEY]),
]);
tabId = tabs[0]?.id;
read(session);
const settings = parseSettings(local[SETTINGS_KEY]);
logDir.value = parseLogDir(local[LOG_DIR_KEY]);
logFile.checked = local[LOG_FILE_KEY] === true;
const chosen = parseModels(local[MODELS_KEY]);
hasAsr = chosen.asr !== '';
hasSeparation = chosen.separation !== '';
$('logs').hidden = local[DEV_MODE_KEY] !== true;
for (const i of inputs) i.checked = settings[i.name as keyof Settings];
render();
renderLog();
