"""wakeword.py and --wake. The real-model check skips where openWakeWord or
the Piper voice isn't installed (CI)."""

import os

import numpy as np
import pytest

from wake_clap import clap_detector
from wake_clap import speak
from wake_clap import stt
from wake_clap import wakeword


class FakeModel:
    def __init__(self, scores):
        self.scores, self.calls, self.resets = list(scores), [], 0

    def predict(self, chunk):
        self.calls.append(len(chunk))
        return {"w": self.scores.pop(0) if self.scores else 0.0}

    def reset(self):
        self.resets += 1


def fake(scores, cooldown=2.0):
    w = wakeword.WakeWord.__new__(wakeword.WakeWord)
    w.model, w.threshold, w.cooldown = FakeModel(scores), 0.5, cooldown
    w.buf, w.quiet_until, w.last_score = np.zeros(0, np.int16), 0.0, 0.0
    return w


def feed(w, seconds, rate=16000, start=100.0):
    hits, step = [], rate // 100
    for i in range(round(seconds * 100)):
        if w.feed(np.zeros(step, np.int16), rate, start + i / 100):
            hits.append(round(start + i / 100, 2))
    return hits


def test_scores_every_80_ms():
    w = fake([])
    feed(w, 0.8)
    assert w.model.calls == [1280] * 10


def test_resamples_48k():
    w = fake([])
    feed(w, 0.8, rate=48000)
    assert w.model.calls == [1280] * 10


def test_fires_once_then_cools_down():
    w = fake([0.1, 0.9, 0.95, 0.9] + [0.0] * 30 + [0.9])
    hits = feed(w, 3.5)
    assert len(hits) == 2
    assert hits[1] - hits[0] >= 2.0
    assert w.model.resets == 2


def test_missing_openwakeword_falls_back_to_claps(monkeypatch):
    monkeypatch.setattr(wakeword, "available", lambda: False)
    a = clap_detector.parse_args(["--wake", "both"])
    assert clap_detector.load_wake_word(a) is None
    assert a.wake == "clap"


def test_clap_only_needs_nothing():
    assert clap_detector.load_wake_word(clap_detector.parse_args([])) is None


@pytest.mark.skipif(not wakeword.available() or not os.path.exists(speak.VOICE),
                    reason="openWakeWord or the Piper voice not installed")
@pytest.mark.parametrize("phrase,heard", [
    ("Hey Jarvis.", True), ("Hey Jarvis, open the project.", True),
    ("Hey Travis.", False), ("Open the readme file and fix the typo.", False),
])
def test_real_model_on_speech(phrase, heard):
    import warnings
    warnings.filterwarnings("ignore", category=DeprecationWarning)
    try:
        from piper_tts import PiperVoice
    except ImportError:
        from piper import PiperVoice
    v = PiperVoice.load(speak.VOICE)
    audio = np.frombuffer(b"".join(c.audio_int16_bytes for c in v.synthesize(phrase)), np.int16)
    x = (stt.to_16k_float(audio, v.config.sample_rate) * 32767).astype(np.int16)
    x = np.concatenate([np.zeros(16000, np.int16), x, np.zeros(16000, np.int16)])
    w = wakeword.WakeWord()
    got = any(w.feed(x[i:i + 160], 16000, i / 16000) for i in range(0, len(x) - 160, 160))
    assert got == heard
