"""stt.py: local speech-to-text. Real-model checks skip where the model or
the Piper voice isn't installed (CI)."""

import os

import numpy as np
import pytest

from wake_clap import speak
from wake_clap import stt


def test_resample_to_16k():
    x = (np.sin(np.linspace(0, 100, 48000)) * 10000).astype(np.int16)
    y = stt.to_16k_float(x, 48000)
    assert y.dtype == np.float32 and len(y) == 16000
    assert 0.25 < np.max(np.abs(y)) <= 0.31
    assert len(stt.to_16k_float(x[:160], 16000)) == 160
    assert len(stt.to_16k_float(np.zeros(0, np.int16), 44100)) == 0


@pytest.mark.parametrize("raw,want", [
    ("  Open the README\nfile. ", "Open the README file."),
    (" Thank you.", ""), ("Thanks for watching!", ""), ("you", ""), ("...", ""),
    ("[BLANK_AUDIO]", ""), ("(music)", ""), ("", ""), (None, ""),
    ("Thank you, now run the tests.", "Thank you, now run the tests."),
])
def test_clean(raw, want):
    assert stt.clean(raw) == want


def test_detector_without_model(monkeypatch):
    d = stt.SpeechDetector.__new__(stt.SpeechDetector)
    d.model = None
    d.reset()
    assert d.feed(np.zeros(160, np.int16), 16000) is None


needs_model = pytest.mark.skipif(not stt.available(), reason="faster-whisper not installed")
needs_voice = pytest.mark.skipif(not os.path.exists(speak.VOICE), reason="no Piper voice")


@pytest.fixture(scope="module")
def speech():
    import warnings
    warnings.filterwarnings("ignore", category=DeprecationWarning)
    try:
        from piper_tts import PiperVoice
    except ImportError:
        from piper import PiperVoice
    v = PiperVoice.load(speak.VOICE)
    audio = b"".join(c.audio_int16_bytes for c in v.synthesize(
        "Open the readme file and fix the typo in the second paragraph."))
    return np.frombuffer(audio, np.int16), v.config.sample_rate


def frames_flagged(audio, rate):
    d = stt.SpeechDetector()
    step = rate // 100
    return np.array([d.feed(audio[i * step:(i + 1) * step], rate)
                     for i in range(len(audio) // step)], bool)


@needs_model
@needs_voice
def test_vad_hears_speech_not_silence_or_noise(speech):
    audio, rate = speech
    quiet = np.zeros(rate * 2, np.int16)
    flags = frames_flagged(np.concatenate([quiet, audio, quiet]), rate)
    n = len(audio) * 100 // rate
    assert flags[200:200 + n].mean() > 0.7       # talking
    assert flags[:200].mean() == 0                # before
    assert flags[-100:].mean() == 0               # a second after
    noise = np.random.default_rng(0).normal(0, 300, rate * 2).astype(np.int16)
    assert frames_flagged(noise, rate).mean() < 0.05


def model_cached(name="base.en"):
    try:
        from faster_whisper.utils import download_model
        download_model(name, local_files_only=True)
        return True
    except Exception:                             # noqa: BLE001
        return False


@needs_model
@needs_voice
@pytest.mark.skipif(not model_cached(), reason="Whisper base.en not downloaded")
def test_whisper_transcribes_speech(speech):
    audio, rate = speech
    tr = stt.Transcriber("base.en")
    text = tr.transcribe(audio, rate).lower()
    for word in ("open", "readme", "typo", "second paragraph"):
        assert word in text.replace("read me", "readme")
    assert tr.transcribe(np.zeros(rate, np.int16), rate) == ""
