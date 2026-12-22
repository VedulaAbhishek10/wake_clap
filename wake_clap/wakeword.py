#!/usr/bin/env python3
"""Wake word for --wake word / both: "Hey Jarvis" (or your own model) with
openWakeWord, on the machine, alongside or instead of the double clap.

    wakeword.py               listen and print each detection with its score
    wakeword.py --model PATH  try your own openWakeWord .onnx model

Install (openWakeWord 0.6's Linux dependency tflite-runtime has no builds for
new Pythons; the ONNX models it also ships need only these):
    pip install --no-deps openwakeword==0.6.0
    pip install scipy scikit-learn tqdm requests
The models (~5 MB) download on first use.
"""

import argparse
import os
import sys
import time

if __package__ in (None, ""):     # run as a file: make the package importable
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


import numpy as np

CHUNK = 1280                  # openWakeWord's step: 80 ms at 16 kHz
DEFAULT_WORD = "hey_jarvis"


def available():
    try:
        import openwakeword  # noqa: F401
        return True
    except Exception:                          # noqa: BLE001 - not installed or broken
        return False


def _model_files_present(name):
    import openwakeword
    d = os.path.join(os.path.dirname(openwakeword.__file__), "resources", "models")
    need = ["melspectrogram.onnx", "embedding_model.onnx"]
    have = os.listdir(d) if os.path.isdir(d) else []
    return all(n in have for n in need) and (
        os.path.exists(name) or any(h.startswith(name) and h.endswith(".onnx") for h in have))


class WakeWord:
    """feed() 10 ms frames; returns True once when the wake word is heard."""

    def __init__(self, word=DEFAULT_WORD, threshold=0.5, cooldown=2.0):
        from openwakeword.model import Model
        if not _model_files_present(word):
            from openwakeword.utils import download_models
            download_models([] if os.path.exists(word) else [word])
        self.model = Model(wakeword_models=[word], inference_framework="onnx")
        self.threshold = threshold
        self.cooldown = cooldown
        self.buf = np.zeros(0, dtype=np.int16)
        self.quiet_until = 0.0
        self.last_score = 0.0

    def feed(self, frame, rate, now):
        from wake_clap import stt
        x = frame if rate == 16000 else \
            (stt.to_16k_float(frame, rate) * 32767).astype(np.int16)
        self.buf = np.concatenate([self.buf, x])
        heard = False
        while len(self.buf) >= CHUNK:
            chunk, self.buf = self.buf[:CHUNK], self.buf[CHUNK:]
            score = max(self.model.predict(chunk).values())
            self.last_score = score
            if score >= self.threshold and now >= self.quiet_until:
                heard = True
                self.quiet_until = now + self.cooldown
                self.model.reset()
        return heard


def main():
    p = argparse.ArgumentParser(description="Try the wake word: prints each detection.")
    p.add_argument("--model", default=DEFAULT_WORD,
                   help=f"openWakeWord model name or .onnx path (default {DEFAULT_WORD})")
    p.add_argument("--threshold", type=float, default=0.5)
    p.add_argument("--device", default=None, help="microphone (as for clap_detector.py)")
    a = p.parse_args()
    if not available():
        sys.exit(__doc__)
    from wake_clap import clap_detector
    ww = WakeWord(a.model, a.threshold)
    print(f"say '{os.path.basename(a.model).split('_v')[0].replace('_', ' ')}'...", flush=True)
    try:
        for frame in clap_detector.audio_frames(a.device):
            rate = len(frame) * 1000 // clap_detector.FRAME_MS
            if ww.feed(frame, rate, time.monotonic()):
                print(f">>> wake word (score {ww.last_score:.2f})", flush=True)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
