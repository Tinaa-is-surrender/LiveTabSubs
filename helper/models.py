from pathlib import Path

MODELS_DIR = Path(__file__).parent / "models"

ASR_MODELS = {
    "cohere-transcribe-2.0": {
        "kind": "asr", "title": "Cohere Transcribe 2.0", "size_gb": 4.1, "vram_gb": 2.4, "license": "Apache-2.0", "needs": ["pyannote-seg-3.0"],
        "repo": "CohereLabs/cohere-transcribe-2.0",
        "revision": "e317dfd3fbb332e2478a9d8f6672a5a73731ce6b",
        "files": {
            "alignment_tokenizer/tokenizer.json": "f8cc0473d6eddf38289a2084c3a12bbf211911ff95819fe5f3ee43c113bb1587",
            "alignment_tokenizer/tokenizer_config.json": "0c661b8af99274bf302673793b8e85ae90050d330a8be42cf121f61c64c75f68",
            "chat_template.jinja": "54a355aeca36937a3152140f93316847497717c68bdcbd534ec0db154812746c",
            "config.json": "ef82fbeab78cb16d616784ca68a0b718c1fefde75bb22de1703fb7a9fa006a68",
            "generation_config.json": "66f1c7bee7c16a0ec29b660a9c178693aa3aebc527b5b49491eae5485f947bf4",
            "model.safetensors": "fa297096a0ca09110b7d21c89a8987ed5e8bfbd377809221dd45f0da11319e30",
            "processor_config.json": "c6b8badb39b4621af0348edf9c2fca088ff178d8b6e664933c5023ced493b773",
            "special_tokens_map.json": "d385b32b139031cd70ae6d5010b6ad47803e4e5e672418a8e2a10353eddb09bf",
            "tokenizer.json": "e1d0e811976d86979b8d4320d26b52c626b45588b1d9bb39846613bdb054fee5",
            "tokenizer_config.json": "9acb489676f6933e83f121cb0974d1f055b283dca5b7bf7c99cc647c7942abc3",
        },
    },
}

SEPARATION_MODELS = {
    "htdemucs": {
        "kind": "separation", "title": "HTDemucs", "size_gb": 0.1, "vram_gb": 0.75, "license": "MIT", "needs": [],
        "repo": "adefossez/HTDemucs",
        "revision": "cbc8a9b1a87023b7fd74e7b3412e6321c0eab003",
        "files": {
            "htdemucs.yaml": "239c445d0b14454d541ad8bd9bb271c9e536d267e8a4625208744cbb2e7bb66c",
            "955717e8.safetensors": "d9fa14133cfcc034a6758923bb3a8ca9f8dfd0b582134643bbf83f72c17576dd",
        },
    },
}

# pytorch_model.bin is a pickle: never add it.
CLASSIFIER_MODELS = {
    "ast-audioset": {
        "kind": "classifier", "title": "AST (AudioSet)", "size_gb": 0.3, "vram_gb": 0.4, "license": "BSD-3-Clause", "needs": [],
        "repo": "MIT/ast-finetuned-audioset-10-10-0.4593",
        "revision": "f826b80d28226b62986cc218e5cec390b1096902",
        "files": {
            "config.json": "a93d525511d77e8ecc933d09674b85099815bbbb417c228a4edd655e252fb9ff",
            "preprocessor_config.json": "8d04ba5a9c6fca5d39d0de2b1fd05ecf79deb589fbba279728bbebac39934231",
            "model.safetensors": "ae0c1e2ad4e1381d851fa9bf298ba13ebc9c5a914cdee2dbe427a6583869924d",
        },
    },
}

# A model with another licence also needs a notice in extension/entrypoints/options/index.html.
MT_MODELS = {
    "plamo-3-translate-2b": {
        "kind": "mt", "title": "PLaMo 3 Translate 2B", "size_gb": 1.7, "vram_gb": 1.9, "license": "PLaMo Community License (free for personal, non-commercial use)", "needs": ["llama.cpp-b12651"],
        "repo": "pfnet/plamo-3-translate-2b-GGUF",
        "revision": "784723518cc5a92bdca184a79b4b9934c9543b2d",
        "files": {
            "plamo-3-translate-2b-Q4_K_M.gguf": "1ffd9073afcc70e35ccc942428aa2b73d7aa2b9ea779bf504b775369e0276c13",
            "LICENSE/en": "0a91796807d0f1641a0543f2ace9a973190d3acd71a6336251988af410d6c2f7",
        },
    },
    "plamo-3-translate-2b-q3": {
        "kind": "mt", "title": "PLaMo 3 Translate 2B Light (Q3_K_M)", "size_gb": 1.5, "vram_gb": 1.6, "license": "PLaMo Community License (free for personal, non-commercial use)", "needs": ["llama.cpp-b12651"],
        "repo": "pfnet/plamo-3-translate-2b-GGUF",
        "revision": "784723518cc5a92bdca184a79b4b9934c9543b2d",
        "files": {
            "plamo-3-translate-2b-Q3_K_M.gguf": "fd79d48441cbb6eed8377084b43077ed006c9575ca55e47c002a8ee2f7e9faff",
            "LICENSE/en": "0a91796807d0f1641a0543f2ace9a973190d3acd71a6336251988af410d6c2f7",
        },
    },
    "plamo-3-translate-8b": {
        "kind": "mt", "title": "PLaMo 3 Translate 8B (12GB+ VRAM)", "size_gb": 5.0, "vram_gb": 5.3, "license": "PLaMo Community License (free for personal, non-commercial use)", "needs": ["llama.cpp-b12651"],
        "repo": "pfnet/plamo-3-translate-8b-GGUF",
        "revision": "ac627e5679d01c716bddea731fa310a1b57f1d43",
        "files": {
            "plamo-3-translate-8b-Q4_K_M.gguf": "94e5d3f91b421f7c8900ddaac27b11a19f7441426c954bbb25a2fd60a1640187",
            "LICENSE/en": "0a91796807d0f1641a0543f2ace9a973190d3acd71a6336251988af410d6c2f7",
        },
    },
}

VAD_MODELS = {
    "pyannote-seg-3.0": {
        "kind": "vad", "title": "pyannote segmentation 3.0", "size_gb": 0.01, "vram_gb": 0, "license": "MIT", "needs": [],
        "repo": "csukuangfj/sherpa-onnx-pyannote-segmentation-3-0",
        "revision": "9403a6902bb58e3d5ae8c7e77c3422de279db2e0",
        "files": {
            "model.onnx": "220ad67ca923bef2fa91f2390c786097bf305bceb5e261d4af67b38e938e1079",
            "LICENSE": "14d7016ad68e7394d6e6b78d96cc2ae431c905287b89674cfdf021e79e62b8ba",
        },
    },
}

ALL_MODELS = {**ASR_MODELS, **SEPARATION_MODELS, **CLASSIFIER_MODELS, **MT_MODELS, **VAD_MODELS}
KINDS = ("asr", "mt", "separation", "classifier")  # keep in sync with extension/src/settings.ts
TARGET_LANGS = ("en", "ko", "ja", "zh-hans")  # PLaMo codes, keep in sync with extension/src/settings.ts
# Cohere's languages except el and pt, which PLaMo cannot translate. Keep in sync with extension/src/settings.ts.
ASR_LANGS = ("en", "ja", "ko", "zh", "de", "fr", "es", "it", "nl", "pl", "ar", "vi")


# Must be built from the llama.cpp commit that vendor/llama_cpp_py expects.
RUNTIMES = {
    "llama.cpp-b12651": {
        "url": "https://github.com/ggml-org/llama.cpp/releases/download/b12651/llama-b12651-bin-win-cuda-12.4-x64.zip",
        "sha256": "1a6c090f76fab41260b5b7597c6fb1add1fad2efaac692ae2673a22366220a29",
        "dir": Path(__file__).parent / "vendor" / "llama.cpp-b12651",
        "check": "llama.dll",
        "size_gb": 0.8,
    },
}


def model_path(model_id):
    if model_id not in ALL_MODELS:  # known IDs only: blocks path traversal
        raise ValueError(f"unknown model: {model_id}")
    return MODELS_DIR / model_id


def installed(model_id):
    spec = ALL_MODELS.get(model_id)
    return bool(spec) and all((model_path(model_id) / n).exists() for n in spec["files"]) and all(
        installed(d) if d in ALL_MODELS else (RUNTIMES[d]["dir"] / RUNTIMES[d]["check"]).exists() for d in spec["needs"])


def catalog():
    def size(i):
        m = ALL_MODELS[i]
        return m["size_gb"] + sum(size(d) if d in ALL_MODELS else RUNTIMES[d]["size_gb"] for d in m["needs"])
    return [{"id": i, "kind": m["kind"], "title": m["title"], "size_gb": round(size(i), 1), "vram_gb": m["vram_gb"],
             "installed": installed(i)} for i, m in ALL_MODELS.items() if m["kind"] in KINDS]
