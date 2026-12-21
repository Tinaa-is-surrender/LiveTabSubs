import numpy as np

# AudioSet label numbers from the model's config.json.
SPEECH = [0, 1, 2, 3, 4, 5]
SINGING = [27, 28, 32, 33, 34, 35, 36, 37]
MUSIC = [137, 138]


class SoundClassifier:
    def __init__(self, model_dir, device="cuda"):
        import torch
        from transformers import ASTFeatureExtractor, ASTForAudioClassification

        self.torch, self.device = torch, device
        self.fe = ASTFeatureExtractor.from_pretrained(str(model_dir), local_files_only=True)
        self.model = ASTForAudioClassification.from_pretrained(
            str(model_dir), local_files_only=True, use_safetensors=True
        ).eval()
        self.to(device)

    def to(self, device):
        self.device = device
        t = self.torch
        self.dtype = t.float16 if device == "cuda" else t.bfloat16 if t.cpu._is_avx512_bf16_supported() else t.float32
        self.model.to(device=device, dtype=self.dtype)

    def __call__(self, audio):
        feats = self.fe(audio, sampling_rate=16000, return_tensors="pt")["input_values"]
        with self.torch.inference_mode():
            logits = self.model(feats.to(self.device, self.dtype)).logits[0].float()
        p = self.torch.sigmoid(logits).cpu().numpy()
        return {
            "speech": round(float(p[SPEECH].max()), 3),
            "singing": round(float(p[SINGING].max()), 3),
            "music": round(float(p[MUSIC].max()), 3),
        }
