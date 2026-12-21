"""Native Messaging host: 4-byte little-endian length + UTF-8 JSON over stdin/stdout.

This process must not use the network. Only download_models.py does.
"""
import base64
import faulthandler
import json
import os
import queue
import shutil
import struct
import subprocess
import sys
import threading
import time
import traceback
from array import array
from collections import deque
from pathlib import Path

import numpy as np

import models
import pagectx
import vram

VERSION = "0.1.0"
MAX_IN = 1024 * 1024
MAX_PCM_B64 = 256 * 1024
SETTINGS = ("mt", "separation", "classifier", "partial")  # keep in sync with extension/src/settings.ts


MAX_LOG_LINE = 4000


class ProtocolError(Exception):
    pass


def desktop():
    try:
        import ctypes

        buf = ctypes.create_unicode_buffer(260)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, buf) == 0:
            return Path(buf.value)
    except (AttributeError, OSError):
        pass
    return Path.home() / "Desktop"


class SessionLog:
    def __init__(self):
        self.dir = ""
        self.path = None
        self.name = time.strftime("LiveTabSubs %Y-%m-%d %H-%M-%S.txt")  # chosen here, so the extension cannot pick which file is written

    def write(self, line):
        if self.path is None:
            d = Path(self.dir) if self.dir else desktop()
            if not d.is_absolute() or not d.is_dir():
                raise OSError(f"log folder not found: {d}")
            self.path = d / self.name
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(line + "\n")


def read_msg(stream):
    head = stream.read(4)
    if len(head) == 0:
        return None
    if len(head) != 4:
        raise ProtocolError("truncated header")
    (n,) = struct.unpack("<I", head)
    if n > MAX_IN:
        raise ProtocolError(f"message too large: {n}")
    body = stream.read(n)
    if len(body) != n:
        raise ProtocolError("truncated body")
    msg = json.loads(body.decode("utf-8"))
    if not isinstance(msg, dict) or not isinstance(msg.get("type"), str):
        raise ProtocolError("bad message")
    return msg


def write_msg(stream, obj):
    body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
    stream.write(struct.pack("<I", len(body)) + body)
    stream.flush()


def decode_pcm(b64):
    if not isinstance(b64, str) or len(b64) > MAX_PCM_B64:
        raise ProtocolError("bad pcm")
    try:
        raw = base64.b64decode(b64, validate=True)
    except ValueError as e:
        raise ProtocolError("bad base64") from e
    if len(raw) % 2:
        raise ProtocolError("odd pcm length")
    pcm = array("h")
    pcm.frombytes(raw)
    if sys.byteorder != "little":
        pcm.byteswap()
    return pcm


class Host:
    def __init__(self, make_engine, emit):
        self.make_engine = make_engine
        self.emit = emit
        self.engine = None
        self.dirty = set()
        self.settings = {**dict.fromkeys(SETTINGS, True), "language": "", "target": "ko", "asrCpu": False}
        self.contexts = {}
        self.log = SessionLog()
        self.log_on = False
        self.log_failed = False
        self.models = dict.fromkeys(models.KINDS, "")
        self.no_model_warned = False
        self.low_vram_warned = False
        self.vram_short = False
        self.vram_ok_at = None
        self.downloading = None
        self.proc = None
        self.cancelled = False

    def handle(self, msg):
        t = msg["type"]
        if t == "hello":
            return [{"type": "hello", "version": VERSION}]
        if t == "settings":
            if not all(isinstance(msg.get(k), bool) for k in SETTINGS):
                raise ProtocolError("bad settings")
            language = msg.get("language", "")
            if language not in ("", *models.ASR_LANGS):
                raise ProtocolError("bad language")
            target = msg.get("target", "ko")
            if target not in models.TARGET_LANGS:
                raise ProtocolError("bad target")
            self.settings = {**{k: msg[k] for k in SETTINGS}, "language": language, "target": target,
                             "asrCpu": msg.get("asrCpu") is True}
            log_dir = msg.get("logDir", "")
            if not isinstance(log_dir, str) or len(log_dir) > 260:
                raise ProtocolError("bad logDir")
            self.log.dir = log_dir.strip()
            self.log_on = msg.get("logFile") is True
            chosen = msg.get("models", {})
            if not isinstance(chosen, dict) or not all(isinstance(v, str) for v in chosen.values()):
                raise ProtocolError("bad models")
            # Unknown IDs count as not selected, so the other settings survive a model list change.
            self.models = {k: v if models.ALL_MODELS.get(v, {}).get("kind") == k else ""
                           for k, v in ((k, chosen.get(k, "")) for k in models.KINDS)}
            if self.engine:
                self.engine.set_settings(self.settings)
            return []
        if t == "log":
            line = msg.get("line")
            if not isinstance(line, str):
                raise ProtocolError("bad log line")
            if not self.log_on or self.log_failed:
                return []
            try:
                self.log.write(" ".join(line[:MAX_LOG_LINE].splitlines()))
            except OSError as e:
                self.log_failed = True  # report once: the notice itself comes back as a log line
                return [{"type": "error", "message": f"Could not save the log file: {e}"[:200]}]
            return []
        if t == "models":
            return [{"type": "models", "list": models.catalog(), "downloading": self.downloading}]
        if t == "cancel":
            self.cancelled = True
            if p := self.proc:  # the download thread may clear it meanwhile
                p.terminate()
            return []
        if t in ("download", "delete"):
            mid = msg.get("id")
            if not isinstance(mid, str) or models.ALL_MODELS.get(mid, {}).get("kind") not in models.KINDS:
                raise ProtocolError("bad model id")  # known IDs only: never used as a path or command
            if t == "delete":
                return [self.delete(mid)]
            if self.downloading:
                return [{"type": "download", "id": mid, "state": "error", "text": "Another model is being downloaded"}]
            self.downloading, self.cancelled = mid, False
            threading.Thread(target=self.download, args=(mid,), daemon=True).start()
            return []
        tab = msg.get("tabId")
        if not isinstance(tab, int):
            raise ProtocolError("bad tabId")
        if t == "audio":
            pcm = decode_pcm(msg.get("pcm"))
            out = []
            if self.engine is None:
                usable = {k: v if v and models.installed(v) else "" for k, v in self.models.items()}
                if not usable["asr"]:
                    if self.no_model_warned:
                        return []
                    self.no_model_warned = True
                    return [{"type": "error", "message": "No speech recognition model. Download and select one in Settings", "user": True}]
                if not self.settings["asrCpu"]:
                    waiting = self.wait_vram(models.ALL_MODELS[usable["asr"]]["vram_gb"] * vram.GB + vram.LOW_WATER)
                    if waiting is not None:
                        return waiting
                t0 = time.perf_counter()
                try:
                    self.engine = self.make_engine(self.emit, self.settings, usable)
                except Exception as e:
                    # Must end the helper: retrying would reload the model on every audio chunk.
                    raise RuntimeError(f"Could not load the model: {type(e).__name__}: {e}") from e
                for ctab, ctx in self.contexts.items():
                    self.engine.set_context(ctab, ctx)
                out.append({"type": "status", "message": "asr ready", "loadMs": int((time.perf_counter() - t0) * 1000)})
            self.engine.push(tab, np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768)
            self.dirty.add(tab)
            return out
        if t == "context":
            ctx = pagectx.parse(msg)
            self.contexts[tab] = ctx
            self.low_vram_warned = False
            if self.engine:
                self.engine.set_context(tab, ctx)
                return [self.engine.status_msg("tab start")]
            return []
        if t == "stop":
            self.contexts.pop(tab, None)
            if self.engine:
                self.engine.stop(tab)
            self.dirty.discard(tab)
            return []
        raise ProtocolError(f"unknown type: {t}")

    # After a shortage, load only once the room has lasted: games free VRAM briefly between scenes.
    def wait_vram(self, need):
        free, now = vram.gpu_free(), time.monotonic()
        if free >= need:
            if not self.vram_short:
                return None
            self.vram_ok_at = self.vram_ok_at or now
            return None if now - self.vram_ok_at >= vram.RESTORE_AFTER_S else []
        self.vram_short, self.vram_ok_at = True, None
        if self.low_vram_warned:
            return []
        self.low_vram_warned = True
        return [{"type": "status", "message": "low vram", "freeMB": free >> 20, "needMB": int(need) >> 20}]

    def delete(self, mid):
        if self.downloading == mid:
            return {"type": "deleted", "id": mid, "ok": False, "text": "Cannot delete while downloading"}
        try:
            shutil.rmtree(models.model_path(mid), ignore_errors=False)
        except FileNotFoundError:
            pass
        except OSError:  # Windows blocks deleting files the running helper has open
            return {"type": "deleted", "id": mid, "ok": False, "text": "In use. Turn translation off and try again"}
        return {"type": "deleted", "id": mid, "ok": True, "text": ""}

    def download(self, mid):
        env = {k: v for k, v in os.environ.items() if k != "HF_HUB_OFFLINE"}
        env["PYTHONIOENCODING"] = "utf-8"
        env["HF_HOME"] = str(models.MODELS_DIR / ".hf")  # leave nothing in the user profile
        env["HF_HUB_VERBOSITY"] = "error"
        last, sent, ok, done, total = "", 0.0, False, 0, 0
        leftovers = partial_paths(mid)  # decided first: parts installed earlier survive a cancel
        try:
            p = self.proc = subprocess.Popen(
                [sys.executable, str(Path(__file__).with_name("download_models.py")), mid],
                stdin=subprocess.DEVNULL,  # must not inherit the browser's pipe
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, text=True, encoding="utf-8", errors="replace",
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if self.cancelled:  # cancelled before the process started
                p.terminate()
            for line in p.stdout:
                if line.startswith("@progress "):
                    done, total = (int(x) for x in line.split()[1:3])
                elif line.strip():
                    last, done, total = line.strip()[:300], 0, 0
                if time.monotonic() - sent >= 0.5:
                    sent = time.monotonic()
                    self.emit({"type": "download", "id": mid, "state": "progress", "text": last, "done": done, "total": total})
            ok = p.wait() == 0
        except OSError as e:
            last = str(e)[:300]
        finally:
            self.proc = None
            if self.cancelled:
                remove(leftovers)
            self.downloading = None
        state = "cancelled" if self.cancelled else "done" if ok else "error"
        self.emit({"type": "download", "id": mid, "state": state, "text": "" if self.cancelled else last})

    def pump(self):
        dirty, self.dirty = self.dirty, set()
        for tab in dirty:
            yield from self.engine.step(tab)  # send per tab: batching let a translation overtake its own sentence

    def tick(self):
        if self.engine:
            self.engine.tick()


def partial_paths(mid):
    out = [models.model_path(mid)]
    for d in models.ALL_MODELS[mid]["needs"]:
        r = models.RUNTIMES.get(d)
        if r and not (r["dir"] / r["check"]).exists():
            out += [r["dir"], r["dir"].with_suffix(".zip")]
        elif not r and not models.installed(d):
            out.append(models.model_path(d))
    return out


def remove(paths):
    for path in paths:
        for _ in range(10):  # a killed process can hold its files for a moment
            try:
                shutil.rmtree(path) if path.is_dir() else path.unlink(missing_ok=True)
                break
            except OSError:
                time.sleep(0.5)


def default_engine(emit, settings, chosen):
    from engine import Engine

    return Engine(emit, settings, chosen)


# on_eof exits at once, even while a model loads, so the VRAM is free before a new helper starts.
def reader(stream, q, on_eof=lambda: None):
    while True:
        try:
            msg = read_msg(stream)
        except (ProtocolError, ValueError) as e:
            q.put(e)
            if isinstance(e, ProtocolError) and "truncated" in str(e):
                q.put(None)
                on_eof()
                return
            continue
        q.put(msg)
        if msg is None:
            on_eof()
            return


TICK_S = 2.0
MAX_FAILURES, FAILURE_WINDOW_S = 3, 30


def record(e, crash_log):
    e = e.__cause__ or e
    crash_log.write(f"\n{time.strftime('%Y-%m-%d %H:%M:%S')} {type(e).__name__}: {str(e)[:300]}\n")
    traceback.print_tb(e.__traceback__, file=crash_log)
    crash_log.flush()  # os._exit does not flush


def main(crash_log):
    stdout = sys.stdout.buffer
    lock = threading.Lock()  # the translation thread writes too

    def emit(obj):
        with lock:
            write_msg(stdout, obj)

    host = Host(default_engine, emit)
    q = queue.Queue()
    threading.Thread(target=reader, args=(sys.stdin.buffer, q, lambda: os._exit(0)), daemon=True).start()
    try:
        loop(host, q, emit, crash_log)
    except Exception as e:
        record(e, crash_log)
        emit({"type": "error", "message": f"The helper stopped because of an error: {e if e.__cause__ else f'{type(e).__name__}: {e}'}"[:200], "user": True})
        raise


def loop(host, q, emit, crash_log):
    last_tick = time.monotonic()
    failures = deque(maxlen=MAX_FAILURES)
    while True:
        try:
            item = q.get(timeout=TICK_S)
        except queue.Empty:
            item = ...
        while item is not ...:
            if item is None:
                return
            try:
                if isinstance(item, Exception):
                    raise item
                for out in host.handle(item):
                    emit(out)
            except (ProtocolError, ValueError) as e:
                emit({"type": "error", "message": str(e)[:200]})
            item = ... if q.empty() else q.get()
        try:
            if host.engine:
                for out in host.pump():
                    emit(out)
            if time.monotonic() - last_tick >= TICK_S:
                last_tick = time.monotonic()
                host.tick()
        except Exception as e:
            failures.append(time.monotonic())
            if len(failures) == MAX_FAILURES and failures[-1] - failures[0] < FAILURE_WINDOW_S:
                raise
            record(e, crash_log)
            emit({"type": "error", "message": f"Skipped some audio after an error: {type(e).__name__}"})


if __name__ == "__main__":
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["USE_HUB_KERNELS"] = "NO"  # transformers would download and run compiled kernels
    # torch and llama.cpp each load their own OpenMP runtime.
    # shortcut: both run in one process, move translation to its own process if they conflict
    os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"
    # By default idle OpenMP threads spin for 200 ms after each small job and waste CPU cores.
    os.environ.setdefault("KMP_BLOCKTIME", "0")
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    os.environ["ORT_DISABLE_TELEMETRY"] = "1"
    # Error types and code locations only, never speech or text.
    crash_log = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "crash.log"), "a", encoding="utf-8")
    faulthandler.enable(crash_log)
    code = 1
    try:
        main(crash_log)
        code = 0
    except Exception:
        pass
    # Skip cleanup: interpreter shutdown can crash while other threads run.
    os._exit(code)
