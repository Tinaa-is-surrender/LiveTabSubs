export const SETTING_KEYS = ['mt', 'separation', 'classifier', 'partial'] as const; // keep in sync with SETTINGS in helper/host.py
export type Settings = Record<(typeof SETTING_KEYS)[number], boolean>;

export const SETTINGS_KEY = 'settings';
export const LOG_DIR_KEY = 'logDir';
export const parseLogDir = (v: unknown) => (typeof v === 'string' ? v.trim().slice(0, 260) : '');

export function parseSettings(v: unknown): Settings {
  const o = (typeof v === 'object' && v !== null ? v : {}) as Record<string, unknown>;
  return Object.fromEntries(SETTING_KEYS.map((k) => [k, o[k] !== false])) as Settings;
}
export const LOG_FILE_KEY = 'logFile';
export const DEV_MODE_KEY = 'devMode';

export const MODEL_KINDS = ['asr', 'mt', 'separation', 'classifier'] as const; // keep in sync with KINDS in helper/models.py
export type ModelKind = (typeof MODEL_KINDS)[number];
export const MODELS_KEY = 'models';

// Keep both language lists in sync with ASR_LANGS and TARGET_LANGS in helper/models.py.
export const LANGUAGE_KEY = 'language';
export const ASR_LANGS: Record<string, string> = {
  en: 'English', ko: 'Korean', ja: 'Japanese', zh: 'Chinese', de: 'German', fr: 'French',
  es: 'Spanish', it: 'Italian', nl: 'Dutch', pl: 'Polish', ar: 'Arabic', vi: 'Vietnamese',
};
export const parseLanguage = (v: unknown) => (typeof v === 'string' && Object.hasOwn(ASR_LANGS, v) ? v : '');

export const TARGET_KEY = 'target';
export const TARGET_LANGS: Record<string, string> = { en: 'English', ko: 'Korean', ja: 'Japanese', 'zh-hans': 'Chinese (Simplified)' };
export const parseTarget = (v: unknown) => (typeof v === 'string' && Object.hasOwn(TARGET_LANGS, v) ? v : 'ko');

export const ASR_CPU_KEY = 'asrCpu';

export const RESTART_KEYS: readonly string[] = [MODELS_KEY, LANGUAGE_KEY, ASR_CPU_KEY]; // the helper reads these only at startup
export function parseModels(v: unknown): Record<ModelKind, string> {
  const o = (typeof v === 'object' && v !== null ? v : {}) as Record<string, unknown>;
  return Object.fromEntries(MODEL_KINDS.map((k) => [k, typeof o[k] === 'string' ? (o[k] as string).slice(0, 100) : ''])) as Record<ModelKind, string>;
}
