import re
import time
from collections import deque
from dataclasses import dataclass, field

import numpy as np

RATE = 16000
SILENCE_END_S = 0.4
MAX_SEG_S = 10.0
CUT_SEARCH_S = 4.0
EMPTY_LOG_S = 1.5
KEEP_S = 0.5
PARTIAL_EVERY_S = 0.5
MIN_COMMIT_S = 1.0
# Noise filter: the model invents words from short noises, so short or low-confidence
# results are kept only if Silero hears speech.
SHORT_CHARS = 3
SHORT_WORDS, SURE_LP = 2, -0.12  # short phrases above this confidence are kept even if quiet
MIN_LOGPROB = -0.5
WEAK_SPEECH = 0.3
MIN_VOCAL = 0.05  # 0.2 also dropped real voices under loud music
# Separation damages voices: mixing some of the original back lowers the error rate.
RAW_MIX = 0.4
RAW_PREFER = 1.5
_PUNCT = " 　。、！？!?.,…・「」¿¡“”\"«»؟،-"
SECOND_LANG = "en"  # shortcut: fixed to English, make it a setting if other second languages are needed
SUSPECT_LP = -0.3
LANG_MARGIN = 0.05
FOREIGN_WINDOW, FOREIGN_MIN = 10, 3
# Latin letters mean misheard speech only when the spoken language is Japanese.
_SUSPECT = re.compile(r"[A-Za-z\[\]『』《》]")


def suspect(text, logprob):
    return logprob < SUSPECT_LP or bool(_SUSPECT.search(text))


# Decoder loops repeat one fragment endlessly. Digits are left alone (1000000).
def squash_repeats(text):
    return re.sub(r"((?!\d).{1,30}?)\1{4,}", r"\1\1\1", text)


def pick(decode, language, foreign_often):
    text, lp = decode(language)
    if language == "ja" and (foreign_often or suspect(text, lp)):
        t2, lp2 = decode(SECOND_LANG)
        if lp2 > lp + (-LANG_MARGIN if foreign_often else LANG_MARGIN):
            bare = lambda t: re.sub(r"[\W_]", "", t).lower()
            return t2, lp2, bare(t2) != bare(text)
    return text, lp, False


def noise_reason(text, logprob, speech_conf, auto=False):
    # Without a language hint, low confidence often means the wrong language.
    if auto and logprob < MIN_LOGPROB:
        return "unsure"
    bare = text.strip(_PUNCT)
    short = len(bare) <= SHORT_CHARS or (
        logprob < SURE_LP and re.match(r"[A-Za-zÀ-ɏ]", bare) and len(bare.split()) <= SHORT_WORDS)
    reason = "phrase" if short else "logprob" if logprob < MIN_LOGPROB else None
    return reason if reason and speech_conf() < WEAK_SPEECH else None


def quietest(audio):
    w = RATE // 5
    start = max(0, len(audio) - int(CUT_SEARCH_S * RATE))
    power = np.convolve(np.square(audio[start:], dtype=np.float64), np.ones(w), "valid")
    return start + int(power.argmin()) + w // 2


def common_prefix(a, b):
    n = 0
    for x, y in zip(a, b):
        if x != y:
            break
        n += 1
    return a[:n]


@dataclass
class TabStream:
    buf: np.ndarray = field(default_factory=lambda: np.zeros(0, np.float32))
    raw: np.ndarray = field(default_factory=lambda: np.zeros(0, np.float32))  # unseparated input, always the same length as buf
    pending: list = field(default_factory=list)
    last_partial: str = ""
    since_asr: int = 0


class Streamer:
    def __init__(self, vad, transcribe, separator=None, classify=None):
        self.vad = vad
        self.transcribe = transcribe
        self.separator = separator
        self.classify = classify
        self.partials = True
        self.tabs = {}
        self.seq = 0

    def push(self, tab, pcm):
        s = self.tabs.setdefault(tab, TabStream())
        s.pending.append(pcm)
        s.since_asr += len(pcm)

    def stop(self, tab):
        self.tabs.pop(tab, None)
        if self.separator:
            self.separator.stop(tab)

    def _final(self, seg, info, kind):
        t0 = time.perf_counter()
        text, meta = self.transcribe(seg, True)
        info["asrMs"] = int((time.perf_counter() - t0) * 1000)
        info["logprob"] = meta.get("logprob")
        if meta.get("reason"):
            info["reason"] = meta["reason"]
        if meta.get("dropped"):
            return [{"type": "dropped", "raw": meta.get("raw", ""), **info}]
        if not text:
            return []
        self.seq += 1
        return [{"type": "final", "id": self.seq, "text": text, "kind": kind, **info}]

    def _commit(self, tab, seg, heard):
        info = {"tabId": tab, "audioSec": round(len(seg) / RATE, 2)}
        kind = "speech"
        if self.classify:
            scores = self.classify(seg)
            info["scores"] = scores
            if max(scores["speech"], scores["singing"]) < MIN_VOCAL:
                return [{"type": "dropped", "raw": "", "reason": "nonvocal", **info}]
            kind = "singing" if scores["singing"] > scores["speech"] else "speech"
        return self._final(heard, info, kind)

    # Separation can erase quiet voices: detect on both tracks and use the original where it did.
    def _detect(self, s):
        if not self.separator:
            return self.vad(s.buf, False), s.buf
        sep, raw = self.vad(s.buf, True), self.vad(s.raw, False)
        cover = lambda r: sum(x["end"] - x["start"] for x in r)
        if cover(raw) > RAW_PREFER * cover(sep):
            return raw, s.raw
        return sep, s.buf

    def _drop(self, s, n):
        n = max(n, 0)
        s.buf, s.raw = s.buf[n:], s.raw[n:]

    def step(self, tab):
        s = self.tabs.get(tab)
        if s is None or s.since_asr < PARTIAL_EVERY_S * RATE:
            return []
        s.since_asr = 0
        new = np.concatenate(s.pending)
        s.pending = []
        s.raw = np.concatenate([s.raw, new])  # always filled, so it stays aligned with buf when the separator is toggled
        if self.separator:
            new = self.separator.process(tab, new)
        s.buf = np.concatenate([s.buf, new])
        speech, audio = self._detect(s)
        if not speech:
            self._drop(s, len(s.buf) - int(KEEP_S * RATE))
            if s.last_partial:
                s.last_partial = ""
                return [{"type": "partial", "tabId": tab, "stable": "", "text": ""}]
            return []

        heard = audio * (1 - RAW_MIX) + s.raw * RAW_MIX
        # Commit at the first pause: waiting for the last one delayed fast talkers by up to 10 s.
        cut = next((r["end"] for r in speech[:-1] if r["end"] - speech[0]["start"] >= MIN_COMMIT_S * RATE), None)
        if cut is None and len(audio) - speech[-1]["end"] >= SILENCE_END_S * RATE:
            cut = speech[-1]["end"]
        if cut is None and len(audio) >= MAX_SEG_S * RATE:
            cut = quietest(audio[:int(MAX_SEG_S * RATE)])  # a backlog must not produce a longer segment
        if cut is not None:
            self._drop(s, cut)
            had_partial, s.last_partial = bool(s.last_partial), ""
            clear = [{"type": "partial", "tabId": tab, "stable": "", "text": ""}] if had_partial else []
            return self._commit(tab, audio[:cut], heard[:cut]) + clear

        if not self.partials:
            return []
        text, meta = self.transcribe(heard, False)
        if meta.get("dropped"):
            text = ""
        stable = common_prefix(s.last_partial, text)
        s.last_partial = text
        return [{"type": "partial", "tabId": tab, "stable": stable, "text": text}]


def to_int8(model, device):
    import torch

    class Int8(torch.nn.Module):
        def __init__(self, layer):
            super().__init__()
            w = layer.weight.data.to(device).float()
            scale = w.abs().amax(tuple(range(1, w.dim())), keepdim=True).clamp_min(1e-8) / 127
            self.register_buffer("q", (w / scale).round().to(torch.int8))
            self.register_buffer("scale", scale.to(layer.weight.dtype))
            self.bias = layer.bias
            self.compute = torch.nn.functional.linear if w.dim() == 2 else torch.nn.functional.conv1d

        @property
        def weight(self):
            return self.q.to(self.scale.dtype) * self.scale

        def forward(self, x):
            return self.compute(x, self.weight, self.bias)

    def fits(m):
        return type(m) is torch.nn.Linear or (type(m) is torch.nn.Conv1d and
                                              (m.kernel_size, m.stride, m.padding, m.groups) == ((1,), (1,), (0,), 1))

    head = model.get_output_embeddings()  # shares its weights with the embeddings, so leave it as is
    for parent in list(model.modules()):
        for name, child in list(parent.named_children()):
            if fits(child) and child is not head:
                setattr(parent, name, Int8(child))
    return model.to(device).eval()


def load_asr(model_dir, device="cuda", language=None):
    import torch
    from faster_whisper.vad import get_vad_model
    from transformers import AutoModelForSpeechSeq2Seq, AutoProcessor

    # bf16 is very slow on CPUs without native support.
    dtype = torch.bfloat16 if device == "cuda" or torch.cpu._is_avx512_bf16_supported() else torch.float32
    proc = AutoProcessor.from_pretrained(str(model_dir), local_files_only=True)
    model = AutoModelForSpeechSeq2Seq.from_pretrained(str(model_dir), dtype=dtype, local_files_only=True, use_safetensors=True)
    model.alignment_head = None
    model = to_int8(model, device) if device == "cuda" else model.eval()  # int8 saves VRAM but is about 4x slower on CPU
    model.generation_config.max_length = None
    silero = get_vad_model()
    recent = deque(maxlen=FOREIGN_WINDOW)  # shortcut: shared by all tabs, split per tab if mixed languages interfere

    def decode(audio, lang, final):
        x = proc.apply_transcription_request(audio, language=lang).to(device, dtype=dtype)
        with torch.inference_mode():
            # The token limit keeps a decoder loop from stalling the pipeline.
            o = model.generate(**x, do_sample=False, max_new_tokens=20 + 15 * len(audio) // RATE,
                               return_dict_in_generate=True, output_scores=final)
            text = squash_repeats(proc.decode(o.sequences, skip_special_tokens=True,
                                              audio_chunk_index=x["audio_chunk_index"])[0])
            if not final:
                return text, None
            scores = model.compute_transition_scores(o.sequences, o.scores, normalize_logits=True)
        return text, float(scores[0].mean())

    def transcribe(audio, final):
        often = sum(recent) >= FOREIGN_MIN
        if not final:
            return decode(audio, SECOND_LANG if often else language, False)[0], {}
        text, logprob, foreign = pick(lambda lang: decode(audio, lang, True), language, often)
        if not text:
            return "", {"raw": "", "dropped": len(audio) >= EMPTY_LOG_S * RATE, "reason": "empty"}

        def speech_conf():
            return float(np.percentile(silero(np.pad(audio, (0, -len(audio) % 512))), 90))

        reason = noise_reason(text, logprob, speech_conf, auto=language is None)
        if not reason:
            recent.append(foreign)
        return ("" if reason else text), {"raw": text, "logprob": round(logprob, 3), "dropped": bool(reason), "reason": reason}

    return transcribe
