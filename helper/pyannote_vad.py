import numpy as np

RATE = 16000
SEG_SAMPLES = 10 * RATE
MIN_GAP_S = 0.3
MIN_SPEECH_S = 0.25
PAD_S = 0.1
SPEECH_PROB = 0.5  # 0.2 hid the pauses, so sentences were cut in the middle


def mask_to_regions(mask, n_samples):
    if not len(mask) or not mask.any():
        return []
    step = n_samples / len(mask)
    edges = np.flatnonzero(np.diff(np.r_[0, mask.astype(np.int8), 0]))
    regions = []
    for a, b in zip(edges[::2], edges[1::2]):
        if (b - a) * step < MIN_SPEECH_S * RATE:
            continue
        start, end = max(0, int(a * step - PAD_S * RATE)), min(n_samples, int(b * step + PAD_S * RATE))
        if regions and start - regions[-1]["end"] < MIN_GAP_S * RATE:
            regions[-1]["end"] = end
        else:
            regions.append({"start": start, "end": end})
    return regions


class PyannoteVAD:
    def __init__(self, model):
        import onnxruntime as ort

        # This runs every 0.5 s: with the defaults, spinning threads wasted CPU between calls.
        so = ort.SessionOptions()
        so.intra_op_num_threads = 2
        so.add_session_config_entry("session.intra_op.allow_spinning", "0")
        self.seg = ort.InferenceSession(str(model), so, providers=["CPUExecutionProvider"])
        self.seg_input = self.seg.get_inputs()[0].name

    def speech(self, audio, separated=False):  # separated is part of the Streamer interface, unused here
        out = []
        for i in range(0, max(len(audio), 1), SEG_SAMPLES):
            chunk = audio[i:i + SEG_SAMPLES]
            x = np.zeros(SEG_SAMPLES, np.float32)
            x[:len(chunk)] = chunk
            logp = self.seg.run(None, {self.seg_input: x[None, None, :]})[0][0]  # class 0: nobody is speaking
            speech = 1 - np.exp(logp[:, 0]) >= SPEECH_PROB
            out.append(speech[: max(1, int(len(speech) * len(chunk) / SEG_SAMPLES))])
        return mask_to_regions(np.concatenate(out), len(audio))
