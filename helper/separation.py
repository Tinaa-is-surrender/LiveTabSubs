from pathlib import Path

import numpy as np

IN_RATE = 16000
SILENT = 1e-4  # do not use the GPU while the video is paused


class VocalSeparator:
    def __init__(self, model_dir, device="cuda"):
        import julius
        import torch
        import yaml
        from demucs.hf import load_safetensors_model

        model_dir = Path(model_dir)
        with open(model_dir / "htdemucs.yaml", encoding="utf-8") as f:
            sig = yaml.safe_load(f)["models"][0]
        self.model = load_safetensors_model(model_dir / f"{sig}.safetensors").to(device).eval()
        if device == "cuda":  # autocast runs these layers in fp16 anyway: saves 150MB of VRAM
            for m in self.model.modules():
                if isinstance(m, (torch.nn.Conv1d, torch.nn.Conv2d, torch.nn.ConvTranspose1d,
                                  torch.nn.ConvTranspose2d, torch.nn.Linear)):
                    m.half()
        self.torch, self.julius, self.device = torch, julius, device
        self.sr = self.model.samplerate
        self.vocals = self.model.sources.index("vocals")
        self.window = int(self.model.segment * self.sr)
        self.win16 = self.window * IN_RATE // self.sr
        self.hist = {}

    def stop(self, tab):
        self.hist.pop(tab, None)

    def process(self, tab, pcm):
        torch, julius = self.torch, self.julius
        n = len(pcm)
        if n == 0:
            return pcm
        # Feed the latest window of input and use only the newest part of the output.
        h = np.concatenate([self.hist.get(tab, np.zeros(0, np.float32)), pcm])[-self.win16:]
        self.hist[tab] = h
        if np.abs(pcm).max() < SILENT:
            return pcm
        x = np.zeros(self.win16, np.float32)
        x[-len(h):] = h
        with torch.inference_mode():
            t = torch.from_numpy(x).to(self.device)
            t = julius.resample_frac(t, IN_RATE, self.sr)
            t = torch.nn.functional.pad(t, (self.window - t.shape[-1], 0))[-self.window:]
            mean, std = t.mean(), t.std() + 1e-8
            mix = ((t - mean) / std).expand(2, -1)[None]
            with torch.autocast("cuda", dtype=torch.float16):
                out = self.model(mix)
            v = out[0, self.vocals].float().mean(0) * std + mean
            v = julius.resample_frac(v, self.sr, IN_RATE)
            v = v[-n:].cpu().numpy().astype(np.float32)
        # Input longer than the window: keep the original at the front, the length must not change.
        return np.concatenate([pcm[:n - len(v)], v])
