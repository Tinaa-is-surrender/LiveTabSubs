import base64
import io
import struct
import unittest
from array import array

import host


def frame(obj):
    import json
    b = json.dumps(obj).encode()
    return struct.pack("<I", len(b)) + b


ASR = {"models": {"asr": "cohere-transcribe-2.0"}}


class HostTest(unittest.TestCase):
    def setUp(self):
        self._installed = host.models.installed
        host.models.installed = lambda mid: True
        self._gpu_free = host.vram.gpu_free
        host.vram.gpu_free = lambda: 8 * host.vram.GB

    def tearDown(self):
        host.models.installed = self._installed
        host.vram.gpu_free = self._gpu_free

    def test_waits_for_vram_before_loading(self):
        made = []

        class Fake:
            def push(self, tab, pcm):
                pass

        h = host.Host(lambda emit, s, c: made.append(c) or Fake(), print)
        h.handle({"type": "settings", **dict.fromkeys(host.SETTINGS, True), **ASR})
        audio = {"type": "audio", "tabId": 1, "pcm": ""}
        host.vram.gpu_free = lambda: 2 * host.vram.GB
        self.assertEqual(h.handle(audio)[0]["message"], "low vram")
        self.assertEqual(h.handle(audio), [])
        clock = [1000.0]
        self.addCleanup(setattr, host.time, "monotonic", host.time.monotonic)
        host.time.monotonic = lambda: clock[0]
        host.vram.gpu_free = lambda: 5 * host.vram.GB
        self.assertEqual(h.handle(audio), [])
        host.vram.gpu_free = lambda: 2 * host.vram.GB
        clock[0] += 60
        self.assertEqual(h.handle(audio), [])
        self.assertEqual(made, [])
        cpu = host.Host(lambda emit, s, c: self.assertIs(s["asrCpu"], True) or Fake(), print)
        cpu.handle({"type": "settings", **dict.fromkeys(host.SETTINGS, True), **ASR, "asrCpu": True})
        self.assertEqual(cpu.handle(audio)[0]["message"], "asr ready")
        host.vram.gpu_free = lambda: 5 * host.vram.GB
        self.assertEqual(h.handle(audio), [])
        clock[0] += host.vram.RESTORE_AFTER_S
        self.assertEqual(h.handle(audio)[0]["message"], "asr ready")
        self.assertEqual(len(made), 1)

    def run_main(self, step, n):
        import os
        import sys
        import threading
        import time
        from types import SimpleNamespace
        from unittest import mock

        class Fake:
            push = tick = lambda *a: None

            def step(self, tab):
                return step()

        r, w = os.pipe()
        out, log, err = io.BytesIO(), io.StringIO(), None

        def feed():
            with os.fdopen(w, "wb", buffering=0) as f:
                f.write(frame({"type": "settings", **dict.fromkeys(host.SETTINGS, True), **ASR}))
                for _ in range(n):
                    f.write(frame({"type": "audio", "tabId": 1, "pcm": ""}))
                    time.sleep(0.03)

        with os.fdopen(r, "rb") as stdin, mock.patch.object(host, "default_engine", lambda *a: Fake()), \
                mock.patch.object(host.os, "_exit"), mock.patch.object(sys, "stdin", SimpleNamespace(buffer=stdin)), \
                mock.patch.object(sys, "stdout", SimpleNamespace(buffer=out)):
            t = threading.Thread(target=feed)
            t.start()
            try:
                host.main(log)
            except Exception as e:
                err = e
            t.join()
        out.seek(0)
        return list(iter(lambda: host.read_msg(out), None)), log.getvalue(), err

    def test_one_failure_skips_repeated_failures_stop_with_reason(self):
        calls = []

        def once():
            calls.append(1)
            if len(calls) == 1:
                raise RuntimeError("CUDA out of memory")
            return [{"type": "partial", "tabId": 1}]

        msgs, log, err = self.run_main(once, 5)
        self.assertIsNone(err)
        self.assertIn("partial", [m["type"] for m in msgs])
        self.assertIn("RuntimeError: CUDA out of memory", log)

        def always():
            raise RuntimeError("CUDA out of memory")

        msgs, log, err = self.run_main(always, 8)
        self.assertIsInstance(err, RuntimeError)
        self.assertTrue(msgs[-1]["user"] and "CUDA out of memory" in msgs[-1]["message"])

    def test_engine_load_failure_stops_instead_of_retrying(self):
        def fail(*a):
            raise ValueError("Failed to load model")

        h = host.Host(fail, print)
        h.handle({"type": "settings", **dict.fromkeys(host.SETTINGS, True), **ASR})
        with self.assertRaisesRegex(RuntimeError, "Failed to load model"):
            h.handle({"type": "audio", "tabId": 1, "pcm": ""})

    def test_roundtrip(self):
        buf = io.BytesIO()
        host.write_msg(buf, {"type": "hello", "x": "한글"})
        buf.seek(0)
        self.assertEqual(host.read_msg(buf), {"type": "hello", "x": "한글"})
        self.assertIsNone(host.read_msg(buf))

    def test_rejects_oversize(self):
        with self.assertRaises(host.ProtocolError):
            host.read_msg(io.BytesIO(struct.pack("<I", host.MAX_IN + 1)))

    def test_rejects_non_object(self):
        with self.assertRaises(host.ProtocolError):
            host.read_msg(io.BytesIO(frame([1, 2])))

    def test_audio_goes_to_streamer_then_pump(self):
        pushed, stepped = [], []

        class Fake:
            def push(self, tab, pcm):
                pushed.append((tab, len(pcm), float(pcm[0])))

            def step(self, tab):
                stepped.append(tab)
                return [{"type": "partial", "tabId": tab}]

            def stop(self, tab):
                pass

            def set_context(self, tab, ctx):
                ctxs.append((tab, ctx))

            def status_msg(self, why):
                return {"type": "status", "why": why}

        ctxs = []
        h = host.Host(lambda emit, settings, chosen: Fake(), print)
        h.handle({"type": "settings", **dict.fromkeys(host.SETTINGS, True), **ASR})
        h.handle({"type": "context", "tabId": 1, "title": "雑談"})
        pcm = base64.b64encode(array("h", [16384] * 4000).tobytes()).decode()
        out = h.handle({"type": "audio", "tabId": 1, "pcm": pcm})
        self.assertEqual(out[0]["type"], "status")
        self.assertEqual(pushed, [(1, 4000, 0.5)])
        self.assertEqual(ctxs, [(1, {"title": "雑談"})])
        self.assertEqual(h.handle({"type": "context", "tabId": 2}), [{"type": "status", "why": "tab start"}])
        self.assertEqual(list(h.pump()), [{"type": "partial", "tabId": 1}])
        self.assertEqual(list(h.pump()), [])
        # The first tab's output must be sent before the second tab is processed.
        order = []
        h.engine.step = lambda tab: order.append(("step", tab)) or [tab]
        h.dirty = {1, 2}
        for tab in h.pump():
            order.append(("sent", tab))
        self.assertEqual([k for k, _ in order], ["step", "sent", "step", "sent"])

    def test_settings_kept_for_engine_then_applied_live(self):
        seen = []

        class Fake:
            def push(self, tab, pcm):
                pass

            def set_settings(self, s):
                seen.append(("live", s["separation"]))

        h = host.Host(lambda emit, s, c: seen.append(("start", s["separation"], c["mt"])) or Fake(), print)
        on = {**dict.fromkeys(host.SETTINGS, True), **ASR}
        h.handle({"type": "settings", **on, "separation": False})
        h.handle({"type": "audio", "tabId": 1, "pcm": ""})
        h.handle({"type": "settings", **on})
        self.assertEqual(seen, [("start", False, ""), ("live", True)])
        with self.assertRaises(host.ProtocolError):
            h.handle({"type": "settings", **on, "mt": "yes"})

    def test_rejects_bad_pcm_and_type(self):
        h = host.Host(lambda emit, settings, chosen: None, print)
        with self.assertRaises(host.ProtocolError):
            h.handle({"type": "audio", "tabId": 1, "pcm": "AA=="})
        with self.assertRaises(host.ProtocolError):
            h.handle({"type": "audio", "tabId": 1, "pcm": "AAA"})
        with self.assertRaises(host.ProtocolError):
            h.handle({"type": "exec", "tabId": 1})
        with self.assertRaises(host.ProtocolError):
            h.handle({"type": "audio", "tabId": "1", "pcm": ""})

    def test_session_log_file(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as d:
            h = host.Host(None, None)
            h.handle({"type": "settings", "mt": True, "separation": True, "classifier": True, "partial": True, "logDir": d,
                      "logFile": True})
            for i in range(300):
                h.handle({"type": "log", "line": f"10:00:00 [final] 줄{i}\n끝"})
            files = list(Path(d).glob("LiveTabSubs *.txt"))
            self.assertEqual(len(files), 1)
            lines = files[0].read_text(encoding="utf-8").splitlines()
            self.assertEqual((len(lines), lines[-1]), (300, "10:00:00 [final] 줄299 끝"))
            h = host.Host(None, None)
            h.log_on = True
            h.log.dir = str(Path(d) / "없음")
            self.assertEqual(h.handle({"type": "log", "line": "a"})[0]["type"], "error")
            self.assertEqual(h.handle({"type": "log", "line": "b"}), [])
            with self.assertRaises(host.ProtocolError):
                h.handle({"type": "settings", "mt": True, "separation": True, "classifier": True, "partial": True, "logDir": 1})

    def test_log_file_off_by_default(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as d:
            h = host.Host(None, None)
            h.handle({"type": "settings", **dict.fromkeys(host.SETTINGS, True), "logDir": d})
            self.assertEqual(h.handle({"type": "log", "line": "a"}), [])
            self.assertEqual(list(Path(d).iterdir()), [])

    def test_models_chosen_and_checked(self):
        made = []
        h = host.Host(lambda emit, s, c: made.append(c) or self.fail_engine(), print)
        pcm = {"type": "audio", "tabId": 1, "pcm": ""}
        self.assertEqual(h.handle(pcm)[0]["type"], "error")
        self.assertEqual(h.handle(pcm), [])
        h.handle({"type": "settings", **dict.fromkeys(host.SETTINGS, True),
                  "models": {"asr": "plamo-3-translate-2b", "mt": "..\\..\\x", "separation": "htdemucs"}})
        self.assertEqual(h.models, {"asr": "", "mt": "", "separation": "htdemucs", "classifier": ""})
        with self.assertRaises(host.ProtocolError):
            h.handle({"type": "settings", **dict.fromkeys(host.SETTINGS, True), "models": {"asr": 1}})
        h.handle({"type": "settings", **dict.fromkeys(host.SETTINGS, True), "language": "de"})
        self.assertEqual(h.settings["language"], "de")
        self.assertEqual(h.settings["target"], "ko")
        h.handle({"type": "settings", **dict.fromkeys(host.SETTINGS, True), "target": "zh-hans"})
        self.assertEqual(h.settings["target"], "zh-hans")
        with self.assertRaises(host.ProtocolError):
            h.handle({"type": "settings", **dict.fromkeys(host.SETTINGS, True), "target": "zh"})
        with self.assertRaises(host.ProtocolError):
            h.handle({"type": "settings", **dict.fromkeys(host.SETTINGS, True), "language": "pt"})
        for bad in ("pyannote-seg-3.0", "llama.cpp-b12651", "../models", 3):
            with self.assertRaises(host.ProtocolError):
                h.handle({"type": "download", "id": bad})
        for bad in ("pyannote-seg-3.0", "../models"):
            with self.assertRaises(host.ProtocolError):
                h.handle({"type": "delete", "id": bad})
        self.assertEqual(made, [])
        lst = h.handle({"type": "models"})[0]["list"]
        self.assertIn("cohere-transcribe-2.0", [m["id"] for m in lst])
        self.assertTrue(all(m["kind"] in host.models.KINDS and m["size_gb"] > 0 for m in lst))

    def test_delete_model_folder_only(self):
        import tempfile
        from pathlib import Path
        from unittest import mock

        with tempfile.TemporaryDirectory() as d, mock.patch.object(host.models, "MODELS_DIR", Path(d)):
            (Path(d) / "htdemucs" / ".cache").mkdir(parents=True)
            (Path(d) / "htdemucs" / "htdemucs.yaml").write_text("x")
            (Path(d) / "pyannote-seg-3.0").mkdir()
            h = host.Host(None, None)
            self.assertTrue(h.handle({"type": "delete", "id": "htdemucs"})[0]["ok"])
            self.assertEqual([p.name for p in Path(d).iterdir()], ["pyannote-seg-3.0"])
            self.assertTrue(h.handle({"type": "delete", "id": "htdemucs"})[0]["ok"])
            h.downloading = "htdemucs"
            self.assertFalse(h.handle({"type": "delete", "id": "htdemucs"})[0]["ok"])

    def test_cancel_download_removes_partial(self):
        import tempfile
        from pathlib import Path
        from unittest import mock

        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            rt = {"x-rt": {"dir": d / "rt", "check": "a.dll"}}
            spec = {**host.models.ALL_MODELS["htdemucs"], "needs": ["x-rt", "pyannote-seg-3.0"]}
            with mock.patch.object(host.models, "MODELS_DIR", d), mock.patch.dict(host.models.RUNTIMES, rt), \
                    mock.patch.dict(host.models.ALL_MODELS, {"htdemucs": spec}):
                (d / "htdemucs").mkdir()
                (d / "rt").mkdir()
                (d / "rt.zip").write_text("x")
                (d / "pyannote-seg-3.0").mkdir()
                host.remove(host.partial_paths("htdemucs"))
                self.assertEqual([p.name for p in d.iterdir()], ["pyannote-seg-3.0"])

    def test_reader_calls_on_eof(self):
        import queue

        for data in (frame({"type": "hello"}), frame({"type": "hello"})[:6]):
            q, ended = queue.Queue(), []
            host.reader(io.BytesIO(data), q, lambda: ended.append(1))
            self.assertEqual(ended, [1])
            self.assertIsNone(list(q.queue)[-1])

    def fail_engine(self):
        raise AssertionError("engine should not be made")


if __name__ == "__main__":
    unittest.main()
