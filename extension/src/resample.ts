export const TARGET_RATE = 16000;

const HALF_OUT = 16;
const CUTOFF = 7200; // Hz, keeps sound above 8 kHz from folding into the voice band

export class Downsampler {
  private readonly half: number;
  private readonly kernels = new Map<number, Float32Array>();
  private buf: Float32Array;
  private t: number; // in steps of 1/outRate, an integer so errors do not add up
  private readonly inRate: number;
  private readonly outRate: number;

  constructor(inRate: number, outRate = TARGET_RATE) {
    if (!(inRate >= outRate && outRate > 0)) throw new Error(`unsupported rate ${inRate} -> ${outRate}`);
    this.inRate = inRate;
    this.outRate = outRate;
    this.half = Math.ceil((HALF_OUT * inRate) / outRate);
    this.buf = new Float32Array(this.half);
    this.t = this.half * outRate;
  }

  private kernel(frac: number): Float32Array {
    let k = this.kernels.get(frac);
    if (!k) {
      k = new Float32Array(2 * this.half);
      let sum = 0;
      for (let i = 0; i < k.length; i++) {
        const x = i - this.half + 1 - frac / this.outRate;
        const a = (2 * Math.PI * CUTOFF * x) / this.inRate;
        k[i] = (a === 0 ? 1 : Math.sin(a) / a) * (0.5 + 0.5 * Math.cos((Math.PI * x) / this.half));
        sum += k[i]!;
      }
      for (let i = 0; i < k.length; i++) k[i]! /= sum;
      this.kernels.set(frac, k);
    }
    return k;
  }

  push(input: Float32Array): Float32Array {
    const buf = new Float32Array(this.buf.length + input.length);
    buf.set(this.buf);
    buf.set(input, this.buf.length);
    const out: number[] = [];
    let at = Math.floor(this.t / this.outRate);
    while (at + this.half < buf.length) {
      const k = this.kernel(this.t % this.outRate);
      const from = at - this.half + 1;
      let sum = 0;
      for (let i = 0; i < k.length; i++) sum += buf[from + i]! * k[i]!;
      out.push(sum);
      this.t += this.inRate;
      at = Math.floor(this.t / this.outRate);
    }
    const used = Math.min(at - this.half + 1, buf.length);
    this.buf = buf.slice(used);
    this.t -= used * this.outRate;
    return Float32Array.from(out);
  }
}
