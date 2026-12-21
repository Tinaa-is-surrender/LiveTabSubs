import { Downsampler, TARGET_RATE } from './resample.ts';

const CHUNK = TARGET_RATE / 4;

export function pcmSink(inRate: number, send: (pcm: string) => void): (input: Float32Array) => void {
  const ds = new Downsampler(inRate);
  let pending: Float32Array[] = [];
  let len = 0;
  return (input) => {
    const pcm = ds.push(input);
    pending.push(pcm);
    len += pcm.length;
    if (len < CHUNK) return;
    const all = new Float32Array(len);
    let off = 0;
    for (const chunk of pending) {
      all.set(chunk, off);
      off += chunk.length;
    }
    pending = [];
    len = 0;
    send(floatToInt16Base64(all));
  };
}

export function floatToInt16Base64(samples: Float32Array): string {
  const bytes = new Uint8Array(samples.length * 2);
  const view = new DataView(bytes.buffer);
  for (let i = 0; i < samples.length; i++) {
    const v = Math.max(-1, Math.min(1, samples[i]!));
    view.setInt16(i * 2, v < 0 ? v * 0x8000 : v * 0x7fff, true);
  }
  let bin = '';
  for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(bin);
}
