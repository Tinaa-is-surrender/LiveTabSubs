export const LOG_KEY = 'log';
export const LOG_MAX = 200;

export type LogKind = 'final' | 'mt' | 'drop' | 'info' | 'error';
export interface LogEntry {
  t: number;
  kind: LogKind;
  text: string;
  detail: string;
}

const REASONS: Record<string, string> = {
  nonvocal: 'not a voice',
  phrase: 'short phrase, likely noise',
  empty: 'speech heard but nothing recognized',
  logprob: 'low-confidence noise',
};
const FEATURES: Record<string, string> = { mt: 'translation', separation: 'vocal separation', classifier_gpu: 'sound detection (GPU)' };

const str = (v: unknown) => (typeof v === 'string' ? v.slice(0, 500) : '');
const num = (label: string, v: unknown, unit = '') => (typeof v === 'number' ? `${label} ${v}${unit}` : '');
const join = (...parts: string[]) => parts.filter(Boolean).join(' · ');

export function toLog(m: unknown, t: number): LogEntry | null {
  if (typeof m !== 'object' || m === null) return null;
  const o = m as Record<string, unknown>;
  const s = (typeof o.scores === 'object' && o.scores !== null ? o.scores : {}) as Record<string, unknown>;
  const scores = join(num('speech', s.speech), num('singing', s.singing), num('music', s.music));
  switch (o.type) {
    case 'final':
      return { t, kind: 'final', text: str(o.text), detail: join(num('confidence', o.logprob), num('length', o.audioSec, 's'), scores) };
    case 'translation':
      return { t, kind: 'mt', text: str(o.text), detail: num('translation', o.mtMs, 'ms') };
    case 'dropped': {
      const reason = str(o.reason);
      return {
        t,
        kind: 'drop',
        text: str(o.raw) || '(not recognized)',
        detail: join(REASONS[reason] ?? reason, num('confidence', o.logprob), num('length', o.audioSec, 's'), scores),
      };
    }
    case 'error':
      return { t, kind: 'error', text: str(o.message), detail: '' };
    case 'status':
      if (o.message === 'features' && Array.isArray(o.features))
        return {
          t,
          kind: 'info',
          text: `Active: ${o.features.map((f) => FEATURES[str(f)] ?? str(f)).join(', ') || 'speech recognition only'}`,
          detail: join(str(o.why), num('free VRAM', o.freeMB, 'MB')),
        };
      if (o.message === 'low vram')
        return { t, kind: 'info', text: 'Waiting for VRAM', detail: join(num('free VRAM', o.freeMB, 'MB'), num('needed', o.needMB, 'MB')) };
      return { t, kind: 'info', text: str(o.message), detail: num('load', o.loadMs, 'ms') };
    default:
      return null;
  }
}

export const clock = (t: number) => new Date(t).toTimeString().slice(0, 8);
export const formatLog = (e: LogEntry) =>
  `${clock(e.t)} [${e.kind}] ${e.text}${e.detail ? ` (${e.detail})` : ''}`;
