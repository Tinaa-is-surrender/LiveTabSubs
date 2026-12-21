export type Msg =
  | { target: 'capture'; type: 'start'; tabId: number; streamId: string }
  | { target: 'capture'; type: 'stop'; tabId: number }
  | { target: 'background'; type: 'toggle'; tabId: number }
  | { target: 'background'; type: 'stopped'; tabId: number; reason: string }
  // pcm: 16 kHz mono int16 little-endian, base64
  | { target: 'background'; type: 'audio'; tabId: number; pcm: string };

export const HELPER = 'com.livetabsubs.helper'; // keep in sync with $Name in helper/install.ps1

export const ACTIVE_KEY = 'activeTabs';
export const HELPER_KEY = 'helper';
export interface HelperState {
  state: 'off' | 'loading' | 'ready' | 'lost';
  features: string[];
  error?: string;
}

export const MAX_PCM_B64 = 256 * 1024; // keep in sync with helper/host.py

export function isMsg(m: unknown): m is Msg {
  if (typeof m !== 'object' || m === null) return false;
  const o = m as Record<string, unknown>;
  if (typeof o.tabId !== 'number') return false;
  if (o.target === 'capture' && o.type === 'start') return typeof o.streamId === 'string';
  if (o.target === 'capture' && o.type === 'stop') return true;
  if (o.target === 'background' && o.type === 'toggle') return true;
  if (o.target === 'background' && o.type === 'stopped') return typeof o.reason === 'string';
  if (o.target === 'background' && o.type === 'audio')
    return typeof o.pcm === 'string' && o.pcm.length <= MAX_PCM_B64;
  return false;
}

export type ContentMsg =
  | { target: 'content'; type: 'partial'; stable: string; text: string }
  | { target: 'content'; type: 'final'; id: number; text: string; kind: Kind; mt: boolean } // mt: a translation will follow
  | { target: 'content'; type: 'translation'; id: number; text: string }
  | { target: 'content'; type: 'notice'; text: string }
  | { target: 'content'; type: 'stop' };

export type Kind = 'speech' | 'singing';
const isKind = (v: unknown): v is Kind => v === 'speech' || v === 'singing';

const MAX_TEXT = 2000;
const isText = (v: unknown): v is string => typeof v === 'string' && v.length <= MAX_TEXT;

export function isContentMsg(m: unknown): m is ContentMsg {
  if (typeof m !== 'object' || m === null) return false;
  const o = m as Record<string, unknown>;
  if (o.target !== 'content') return false;
  if (o.type === 'partial') return isText(o.stable) && isText(o.text);
  if (o.type === 'final')
    return typeof o.id === 'number' && isText(o.text) && isKind(o.kind) && typeof o.mt === 'boolean';
  if (o.type === 'translation') return typeof o.id === 'number' && isText(o.text);
  if (o.type === 'notice') return isText(o.text);
  return o.type === 'stop';
}

export function helperToContent(m: unknown): { tabId: number; msg: ContentMsg } | null {
  if (typeof m !== 'object' || m === null) return null;
  const o = m as Record<string, unknown>;
  if (typeof o.tabId !== 'number') return null;
  if (o.type === 'partial' && isText(o.stable) && isText(o.text))
    return { tabId: o.tabId, msg: { target: 'content', type: 'partial', stable: o.stable, text: o.text } };
  if (typeof o.id !== 'number') return null;
  const id = o.id as number;
  if (o.type === 'final' && isText(o.text)) {
    const kind = isKind(o.kind) ? o.kind : 'speech';
    return { tabId: o.tabId, msg: { target: 'content', type: 'final', id, text: o.text, kind, mt: o.mt !== false } };
  }
  if (o.type === 'translation' && isText(o.text))
    return { tabId: o.tabId, msg: { target: 'content', type: 'translation', id, text: o.text } };
  return null;
}

export function userError(m: unknown): string | null {
  if (typeof m !== 'object' || m === null) return null;
  const o = m as Record<string, unknown>;
  return o.type === 'error' && o.user === true && isText(o.message) ? o.message : null;
}

export function statusNotice(m: unknown): string | null {
  if (typeof m !== 'object' || m === null) return null;
  const o = m as Record<string, unknown>;
  if (o.type === 'status' && o.message === 'low vram') return 'Waiting for GPU memory (VRAM): close other programs to start translating';
  if (o.type !== 'status' || o.message !== 'features' || !Array.isArray(o.features)) return null;
  const off = Array.isArray(o.wanted) && !o.wanted.includes('mt');
  return off || o.features.includes('mt') ? '' : 'Translation paused: another program needs the GPU memory';
}
