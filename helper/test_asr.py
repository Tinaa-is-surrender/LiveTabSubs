import unittest

import numpy as np

import asr

R = asr.RATE


class StreamerTest(unittest.TestCase):
    drop = False

    def make(self, speech_end):
        calls = []

        def vad(audio, separated=False):
            return [] if speech_end is None else [{"start": 0, "end": min(speech_end, len(audio))}]

        def transcribe(audio, final):
            calls.append((len(audio), final))
            if self.drop:
                return "", {"raw": "ごめん", "dropped": True, "logprob": -1.2}
            return ("こんにちは" if final else "こんに"[: 1 + len(calls) % 3]), {"dropped": False}

        return asr.Streamer(vad, transcribe), calls

    def test_no_speech_trims_buffer(self):
        s, calls = self.make(None)
        s.push(1, np.zeros(3 * R, np.float32))
        self.assertEqual(s.step(1), [])
        self.assertEqual(len(s.tabs[1].buf), int(asr.KEEP_S * R))
        self.assertEqual(calls, [])

    def test_partial_while_speaking_then_final_after_silence(self):
        s, calls = self.make(10 * R)
        s.push(1, np.zeros(R, np.float32))
        out = s.step(1)
        self.assertEqual(out[0]["type"], "partial")
        s.push(1, np.zeros(100, np.float32))
        self.assertEqual(s.step(1), [])

        s2, calls2 = self.make(R)
        s2.push(1, np.zeros(2 * R, np.float32))
        out = s2.step(1)
        self.assertEqual(out[0]["type"], "final")
        self.assertEqual(out[0]["text"], "こんにちは")
        self.assertEqual(out[0]["id"], 1)
        self.assertEqual(calls2, [(R, True)])
        self.assertEqual(len(s2.tabs[1].buf), R)

    def test_forced_cut_when_too_long(self):
        s, calls = self.make(100 * R)
        s.push(1, np.zeros(int(asr.MAX_SEG_S * R), np.float32))
        out = s.step(1)
        self.assertEqual(out[0]["type"], "final")
        self.assertLess(len(s.tabs[1].buf), asr.CUT_SEARCH_S * R)

    def test_backlogged_speech_is_cut_at_limit(self):
        s, calls = self.make(100 * R)
        s.push(1, np.zeros(40 * R, np.float32))
        for _ in range(3):
            s.step(1)
            s.push(1, np.zeros(R // 2, np.float32))
        self.assertTrue(all(final and n <= asr.MAX_SEG_S * R for n, final in calls))
        self.assertEqual(sum(n for n, _ in calls) + len(s.tabs[1].buf), 41 * R)

    def test_dropped_final_is_reported_not_shown(self):
        self.drop = True
        s, _ = self.make(R)
        s.push(1, np.zeros(2 * R, np.float32))
        out = s.step(1)
        self.assertEqual([m["type"] for m in out], ["dropped"])
        self.assertEqual(out[0]["raw"], "ごめん")

    def test_separator_applied_to_batched_input(self):
        calls = []

        class Sep:
            def process(self, tab, pcm):
                calls.append(len(pcm))
                return pcm * 0

            def stop(self, tab):
                calls.append("stop")

        s = asr.Streamer(lambda a, sep=False: [], lambda a, f: ("", {}), Sep())
        s.push(1, np.ones(R // 4, np.float32))
        s.push(1, np.ones(R // 4, np.float32))
        s.step(1)
        self.assertEqual(calls, [R // 2])
        self.assertFalse(s.tabs[1].buf.any())
        s.stop(1)
        self.assertEqual(calls[-1], "stop")

    def test_quiet_voice_falls_back_to_raw_audio(self):
        class Sep:
            def process(self, tab, pcm):
                return pcm * 0

            def stop(self, tab):
                pass

        heard = []

        def vad(audio, separated=False):
            return [] if separated or not audio.any() else [{"start": 0, "end": R}]

        def transcribe(audio, final):
            heard.append(bool(audio.any()))
            return "小声", {}

        s = asr.Streamer(vad, transcribe, Sep())
        s.push(1, np.full(2 * R, 0.01, np.float32))
        out = s.step(1)
        self.assertEqual([m["text"] for m in out if m["type"] == "final"], ["小声"])
        self.assertEqual(heard, [True])
        self.assertEqual(len(s.tabs[1].raw), len(s.tabs[1].buf))

    def test_raw_mixed_in_and_aligned_when_separator_toggles(self):
        class Sep:
            def process(self, tab, pcm):
                return pcm * 0.5

            def stop(self, tab):
                pass

        heard = []
        s = asr.Streamer(lambda a, sep=False: [{"start": 0, "end": len(a)}],
                         lambda a, f: (heard.append(a) or "声", {}))
        for sep in (None, Sep(), None):
            s.separator = sep
            s.push(1, np.ones(R, np.float32))
            s.step(1)
        self.assertEqual(len(s.tabs[1].raw), len(s.tabs[1].buf))
        mixed = 0.5 * (1 - asr.RAW_MIX) + asr.RAW_MIX
        np.testing.assert_allclose(heard[-1][[0, R, 2 * R]], [1, mixed, 1], rtol=1e-5)

    def test_partials_off_only_final(self):
        calls = []
        end = [R]
        s = asr.Streamer(lambda a, sep=False: [{"start": 0, "end": min(len(a), end[0])}],
                         lambda a, f: (calls.append(f) or "声", {}))
        s.partials = False
        s.push(1, np.zeros(R, np.float32))
        self.assertEqual(s.step(1), [])
        s.push(1, np.zeros(R, np.float32))
        self.assertEqual([m["type"] for m in s.step(1)], ["final"])
        self.assertEqual(calls, [True])

    def classified(self, scores):
        calls = []
        s = asr.Streamer(lambda a, sep=False: [{"start": 0, "end": R}],
                         lambda a, f: (calls.append(f) or "歌詞", {}), classify=lambda a: scores)
        s.push(1, np.zeros(2 * R, np.float32))
        return s.step(1), calls

    def test_classifier_kind_and_nonvocal_gate(self):
        out, _ = self.classified({"speech": 0.1, "singing": 0.7, "music": 0.3})
        self.assertEqual((out[0]["type"], out[0]["kind"]), ("final", "singing"))
        out, _ = self.classified({"speech": 0.8, "singing": 0.0, "music": 0.0})
        self.assertEqual(out[0]["kind"], "speech")
        out, calls = self.classified({"speech": 0.01, "singing": 0.0, "music": 0.9})
        self.assertEqual((out[0]["type"], out[0]["reason"]), ("dropped", "nonvocal"))
        self.assertEqual(calls, [])
        out, _ = self.classified({"speech": 0.091, "singing": 0.041, "music": 0.526})
        self.assertEqual(out[0]["type"], "final")

    def test_commits_at_first_pause_even_if_speech_resumes(self):
        calls = []
        regions = [{"start": 0, "end": 2 * R}, {"start": int(2.4 * R), "end": 3 * R}]
        s = asr.Streamer(lambda a, sep=False: regions if len(a) == 3 * R else [], lambda a, f: (calls.append((len(a), f)) or "声", {}))
        s.push(1, np.zeros(3 * R, np.float32))
        self.assertEqual(s.step(1)[0]["type"], "final")
        self.assertEqual(calls, [(2 * R, True)])
        self.assertEqual(len(s.tabs[1].buf), R)

    def test_forced_cut_lands_in_quiet_spot(self):
        a = np.ones(10 * R, np.float32)
        a[8 * R:int(8.3 * R)] = 0
        self.assertTrue(8 * R <= asr.quietest(a) <= 8.3 * R)

    def test_common_prefix(self):
        self.assertEqual(asr.common_prefix("こんにちは", "こんばんは"), "こん")

    def test_noise_filter(self):
        self.assertEqual(asr.noise_reason("うん。", -0.04, lambda: 0.04), "phrase")
        self.assertEqual(asr.noise_reason("声援の嘘本当。", -0.69, lambda: 0.14), "logprob")
        self.assertIsNone(asr.noise_reason("はい。", -0.1, lambda: 0.9))
        self.assertEqual(asr.noise_reason("Thank you.", -0.16, lambda: 0.03), "phrase")
        self.assertEqual(asr.noise_reason("¡Gracias!", -0.3, lambda: 0.03), "phrase")
        self.assertEqual(asr.squash_repeats("Thank you! " * 30), "Thank you! " * 3)
        self.assertIsNone(asr.noise_reason("What?", -0.02, lambda: 0.19))
        self.assertIsNone(asr.noise_reason("Not me.", -0.44, lambda: 0.7))
        self.assertIsNone(asr.noise_reason("진짜 무서워요.", -0.1, lambda: self.fail("unneeded check")))
        self.assertEqual(asr.noise_reason("Tam tố không tìm", -0.71, lambda: 0.9, auto=True), "unsure")
        self.assertIsNone(asr.noise_reason("So total viele sind jetzt!", -0.25, lambda: 0.9, auto=True))
        self.assertIsNone(asr.noise_reason("トップは。", -1.14, lambda: 0.98))
        self.assertIsNone(asr.noise_reason("夜に駆けて行く", -0.1, lambda: self.fail("unneeded check")))

    def test_int8_linear_close_to_original(self):
        import torch

        class M(torch.nn.Module):
            def __init__(self):
                super().__init__()
                self.a, self.head = torch.nn.Linear(64, 32), torch.nn.Linear(32, 8)
                self.conv, self.wide = torch.nn.Conv1d(32, 32, 1), torch.nn.Conv1d(32, 32, 3, padding=1)

            def get_output_embeddings(self):
                return self.head

            def forward(self, x):
                return self.head(self.wide(self.conv(self.a(x).T[None]))[0].T)

        torch.manual_seed(0)
        m, x = M(), torch.randn(4, 64)
        want = m(x)
        got = asr.to_int8(m, "cpu")(x)
        self.assertEqual((m.a.q.dtype, m.conv.q.dtype), (torch.int8, torch.int8))
        self.assertIsInstance(m.wide, torch.nn.Conv1d)
        self.assertIsInstance(m.head, torch.nn.Linear)
        self.assertLess((got - want).abs().max().item(), 0.05)


class SeparatorLengthTest(unittest.TestCase):
    def test_output_length_matches_backlogged_input(self):
        import julius
        import torch

        from separation import VocalSeparator

        sep = VocalSeparator.__new__(VocalSeparator)
        sep.torch, sep.julius, sep.device, sep.sr, sep.vocals, sep.hist = torch, julius, "cpu", 44100, 0, {}
        sep.window, sep.win16 = 44100, R
        sep.model = lambda mix: mix[:, None]
        for n in (R // 2, R, 3 * R):
            self.assertEqual(len(sep.process(1, np.ones(n, np.float32))), n)
        sep.model = None
        self.assertEqual(len(sep.process(1, np.zeros(R // 4, np.float32))), R // 4)
        self.assertEqual((sep.hist[1][-R // 4:].any(), sep.hist[1][:R // 2].all()), (False, True))


class LanguageTest(unittest.TestCase):
    def test_squash_repeats(self):
        self.assertEqual(asr.squash_repeats("はい、で、" + "で、" * 48), "はい、で、で、で、")
        for keep in ("オッケーオッケーオッケー", "ハハハハ!", "うんうんうん。", "1000000円"):
            self.assertEqual(asr.squash_repeats(keep), keep)

    def test_pick(self):
        dec = lambda ja, auto: lambda lang: ja if lang == "ja" else auto
        en = ("Cats out, coach.", -0.04)
        self.assertEqual(asr.pick(dec(("キャッツアウトコーチ。", -0.707), en), "ja", False), (*en, True))
        self.assertEqual(asr.pick(dec(("《「After all these years」》", -0.21), en), "ja", False)[2], True)
        self.assertEqual(asr.pick(dec(("オッケーオッケー。", -0.048), en), "ja", False)[0], "オッケーオッケー。")
        self.assertEqual(asr.pick(dec(("うん。", -0.4), ("嗯。", -0.38)), "ja", False)[0], "うん。")
        self.assertEqual(asr.pick(dec(("I don't know。", -0.07), ("I don't know.", 0.0)), "ja", True),
                         ("I don't know.", 0.0, False))
        online = (("オンラインプレイソフト。", -0.038), ("Online play soft.", -0.06))
        self.assertEqual(asr.pick(dec(*online), "ja", False)[0], "オンラインプレイソフト。")
        self.assertEqual(asr.pick(dec(*online), "ja", True)[0], "Online play soft.")
        self.assertEqual(asr.pick(dec(("うん。", -0.017), ("うん。", -0.266)), "ja", True)[0], "うん。")
        main = lambda lang_text: lambda lang: lang_text.get(lang, en)
        self.assertEqual(asr.pick(main({"de": ("Hallo, wie geht's?", -0.4)}), "de", True), ("Hallo, wie geht's?", -0.4, False))
        self.assertEqual(asr.pick(main({None: ("Okay.", -0.4)}), None, False), ("Okay.", -0.4, False))


if __name__ == "__main__":
    unittest.main()
