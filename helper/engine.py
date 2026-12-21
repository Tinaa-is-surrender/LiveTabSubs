import gc
import queue
import threading
import time
from collections import deque

import cuda_env

cuda_env.register_nvidia_dlls()

# These imports need the DLLs registered above.
import onnxruntime  # noqa: E402
import torch  # noqa: E402

onnxruntime.disable_telemetry_events()  # on by default in official Windows builds; call before creating any session

import pagectx  # noqa: E402
import vram  # noqa: E402
from asr import Streamer, load_asr  # noqa: E402
from classifier import SoundClassifier  # noqa: E402
from translator import HISTORY, already_in  # noqa: E402
from models import ALL_MODELS, model_path  # noqa: E402

MAX_MT_BACKLOG = 2  # skip old sentences when translation falls behind


def free_vram():
    return min(vram.gpu_free(), torch.cuda.mem_get_info()[0])  # CUDA reports less only when Windows shrinks this process's share


def release():
    gc.collect()
    torch.cuda.empty_cache()


class Engine:
    def __init__(self, emit, settings, chosen):
        self.emit = emit
        self.settings = settings
        self.chosen = chosen
        if chosen["mt"]:
            # shortcut: changes a module value, pass it to Governor if one process ever runs two engines
            vram.COST["mt"] = ALL_MODELS[chosen["mt"]]["vram_gb"] * vram.GB
        transcribe = load_asr(model_path(chosen["asr"]), device="cpu" if settings.get("asrCpu") else "cuda",
                              language=settings.get("language") or None)
        budget = torch.cuda.mem_get_info()[1] - torch.cuda.memory_reserved()

        self.mt_lock = threading.Lock()
        self.translator = None
        self.classify = SoundClassifier(model_path(chosen["classifier"]), device="cpu") if chosen["classifier"] else None
        from pyannote_vad import PyannoteVAD

        vad = PyannoteVAD(model_path("pyannote-seg-3.0") / "model.onnx")
        self.streamer = Streamer(vad.speech, transcribe, None, self.classify)

        self._apply_switches()
        self.gov = vram.Governor(vram.plan(free_vram(), budget, self._wanted()), budget, self._wanted())
        for name in list(self.gov.enabled):
            self._load(name)
        self.status("start")

        self.history = {}
        self.mt_context = {}
        self.jobs = queue.Queue()
        threading.Thread(target=self._mt_worker, daemon=True).start()

    def _wanted(self):
        s, c = self.settings, self.chosen
        return {n for n, on in (("mt", s["mt"] and c["mt"]), ("separation", s["separation"] and c["separation"]),
                                ("classifier_gpu", s["classifier"] and c["classifier"])) if on}

    def _apply_switches(self):
        self.streamer.classify = self.classify if self.settings["classifier"] else None
        self.streamer.partials = self.settings["partial"]

    def set_settings(self, settings):
        if settings["target"] != self.settings["target"]:
            with self.mt_lock:
                self.history.clear()  # old history would mix languages
                self.settings = settings
        self.settings = settings
        self._apply_switches()
        wanted = self._wanted()
        if wanted != self.gov.wanted:
            before = self.gov.enabled
            on = vram.plan(free_vram() + self.gov.used(), self.gov.budget, wanted, kept=before)
            self.gov.enabled, self.gov.wanted, self.gov.calm_since = on, wanted, None
            for name in [n for n in before if n not in on]:
                self._unload(name)
            for name in [n for n in on if n not in before]:
                self._load(name)
        self.status("settings")

    def _load(self, name):
        try:
            self._load_model(name)
        except Exception as e:
            self.gov.failed(name)
            self._unload(name)
            what = {"mt": "translation", "separation": "vocal separation", "classifier_gpu": "sound detection"}[name]
            self.emit({"type": "error", "message": f"Could not load the {what} model: {type(e).__name__}: {e}"[:200], "user": True})

    def _load_model(self, name):
        if name == "mt":
            from translator import Translator

            with self.mt_lock:
                self.translator = Translator(model_path(self.chosen["mt"]))
        elif name == "classifier_gpu":
            self.classify.to("cuda")
        elif name == "separation":
            from separation import VocalSeparator

            self.streamer.separator = VocalSeparator(model_path(self.chosen["separation"]))

    def _unload(self, name):
        if name == "mt":
            with self.mt_lock:
                if self.translator:
                    self.translator.close()
                self.translator = None
        elif name == "classifier_gpu":
            self.classify.to("cpu")
        elif name == "separation":
            self.streamer.separator = None
        release()

    def status_msg(self, why):
        return {"type": "status", "message": "features", "why": why, "features": list(self.gov.enabled),
                "wanted": sorted(self.gov.wanted),
                "freeMB": free_vram() >> 20}

    def status(self, why):
        self.emit(self.status_msg(why))

    def tick(self):
        act = self.gov.tick(free_vram(), time.monotonic())
        if act is None:
            return
        kind, name = act
        if kind == "shed":
            self._unload(name)
        else:
            self._load(name)
        self.status(f"{kind}:{name}")

    def push(self, tab, pcm):
        self.streamer.push(tab, pcm)

    def stop(self, tab):
        self.streamer.stop(tab)
        self.history.pop(tab, None)
        self.mt_context.pop(tab, None)

    def set_context(self, tab, ctx):
        self.mt_context[tab] = pagectx.mt_context(ctx)

    def step(self, tab):
        try:
            out = self.streamer.step(tab)
        except Exception:
            self.streamer.stop(tab)  # raw and separated buffers may no longer match
            raise
        for m in out:
            if m["type"] == "final":
                # Tells the overlay whether to wait for a translation.
                m["mt"] = self.translator is not None and not already_in(
                    m["text"], self.settings["target"], self.settings["language"])
                if m["mt"]:
                    self.jobs.put((tab, m["id"], m["text"]))
        return out

    def _mt_worker(self):
        while True:
            tab, mid, text = self.jobs.get()
            if self.jobs.qsize() >= MAX_MT_BACKLOG:
                continue
            with self.mt_lock:
                tr = self.translator
                if tr is None:
                    continue
                try:
                    hist = self.history.setdefault(tab, deque(maxlen=HISTORY))
                    out, ms = tr.translate(text, self.settings["target"], hist, self.mt_context.get(tab))
                except Exception as e:
                    self.emit({"type": "error", "message": f"translate: {type(e).__name__}"})
                    continue
            if out:
                hist.append((text, out))
                self.emit({"type": "translation", "tabId": tab, "id": mid, "text": out, "mtMs": ms})
