"""PLaMo 3 Translate on llama.cpp. The DLLs and the binding in vendor/ must be from the same llama.cpp commit."""
import functools
import os
import re
import sys
import time
from pathlib import Path

MAX_SRC = 500
HISTORY = 2
STOP = ["<|plamo:tag|>", "<|plamo:bos|>"]


# Page text and speech are tokenized as plain text, so '<
# plamo:tag
# >' in them never acts as a control token.
def build_segments(text, target_lang, history=(), context=None):
    out_tag = f"<|plamo:tag|>output<|plamo:key|>lang<|plamo:val|>{target_lang}<|plamo:msg|>"
    segs = [("<|plamo:tag|>dataset<|plamo:msg|>translation", True)]
    if context:
        segs += [("<|plamo:tag|>context<|plamo:msg|>", True), (context, False)]
    for src, dst in history:
        segs += [("<|plamo:tag|>input<|plamo:msg|>", True), (src, False), (out_tag, True), (dst, False)]
    segs += [("<|plamo:tag|>input<|plamo:msg|>", True), (text, False), (out_tag, True)]
    return segs


# Many languages share Latin and Han letters, so those count only when the spoken language is set.
def already_in(text, target, spoken=""):
    letters = re.findall(r"[^\W\d_]", text)
    hangul = sum("가" <= c <= "힣" for c in letters)
    kana = sum("ぁ" <= c <= "ヿ" for c in letters)
    if target == "ko":
        return hangul * 2 > len(letters)
    if target == "ja":
        return not hangul and (kana > 0 or spoken == "ja" and any("一" <= c <= "鿿" for c in letters))
    if target == "en":
        return spoken == "en" and bool(letters) and all(c < "ɐ" for c in letters)  # includes accented letters (Pokémon)
    return spoken == "zh" and any("一" <= c <= "鿿" for c in letters) and not (kana or hangul)


def clean_output(out, src):
    lines = [l.strip() for l in out.strip().splitlines() if l.strip()]
    if not lines:
        return ""
    return lines[0][:5 * len(src) + 40]  # Chinese to English grows about 4x in characters


@functools.cache  # every call makes PATH longer, and its length is limited
def load_llama_cpp():
    import cuda_env

    here = Path(__file__).parent
    lib = here / "vendor" / "llama.cpp-b12651"
    # ggml-cuda.dll finds cudart64_12 by name through PATH.
    os.environ["PATH"] = str(Path(sys.prefix) / "Lib/site-packages/torch/lib") + os.pathsep + os.environ["PATH"]
    cuda_env.register_nvidia_dlls()
    os.environ["LLAMA_CPP_LIB_PATH"] = str(lib)
    if str(here / "vendor" / "llama_cpp_py") not in sys.path:
        sys.path.insert(0, str(here / "vendor" / "llama_cpp_py"))
    import ctypes
    import llama_cpp

    ggml = ctypes.CDLL(str(lib / "ggml.dll"))
    ggml.ggml_backend_load_all_from_path.argtypes = [ctypes.c_char_p]
    ggml.ggml_backend_load_all_from_path(str(lib).encode())
    if not llama_cpp.llama_supports_gpu_offload():
        raise RuntimeError("llama.cpp CUDA backend not loaded")
    return llama_cpp


class Translator:
    def __init__(self, model_dir):
        llama_cpp = load_llama_cpp()
        gguf = next(Path(model_dir).glob("*.gguf"))
        # The small batch saves 190MB of VRAM at the same speed.
        self.llm = llama_cpp.Llama(str(gguf), n_gpu_layers=-1, n_ctx=2048, n_batch=128, n_ubatch=128,
                                   flash_attn=True, verbose=False)

    def _tokens(self, segs):
        toks = []
        for i, (s, special) in enumerate(segs):
            toks += self.llm.tokenize(s.encode(), add_bos=(i == 0), special=special)
        return toks

    def translate(self, text, target_lang, history=(), context=None):
        text = text[:MAX_SRC]
        t0 = time.perf_counter()
        prompt = self._tokens(build_segments(text, target_lang, list(history)[-HISTORY:], context))
        r = self.llm.create_completion(prompt, max_tokens=min(400, 40 + 2 * len(text)),  # a fixed limit cut off long sentences
                                        temperature=0, stop=STOP)
        return clean_output(r["choices"][0]["text"], text), int((time.perf_counter() - t0) * 1000)

    def close(self):
        self.llm.close()
