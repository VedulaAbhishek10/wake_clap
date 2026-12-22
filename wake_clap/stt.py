#!/usr/bin/env python3
"""Local speech-to-text for --stt local: faster-whisper, with Silero VAD to
tell when you've stopped talking. Nothing leaves the machine.

    stt.py FILE.wav            transcribe a recording (to try it)
    stt.py --model small.en    a bigger, more accurate model

Models download once from Hugging Face on first use (base.en is ~150 MB).
Needs: pip install faster-whisper
"""

import os
import argparse
import re
import sys
import threading

if __package__ in (None, ""):     # run as a file: make the package importable
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


import numpy as np

RATE = 16000                 # what Whisper and Silero expect
DEFAULT_MODEL = "base.en"

# Whisper sometimes "hears" these in silence or noise.
HALLUCINATIONS = re.compile(
    r"^(thanks?( you)?( for watching)?|you|bye|\.+|(\[|\()?(music|silence|blank_audio|"
    r"inaudible)(\]|\))?)[.!]*$", re.I)


def available():
    try:
        import faster_whisper  # noqa: F401
        return True
    except Exception:                          # noqa: BLE001 - not installed or broken
        return False


def to_16k_float(samples, rate):
    """int16 (or float) samples at any rate -> float32 in -1..1 at 16 kHz."""
    x = np.asarray(samples)
    x = x.astype(np.float32) / 32768.0 if x.dtype == np.int16 else x.astype(np.float32)
    if rate != RATE and len(x):
        n = int(round(len(x) * RATE / rate))
        x = np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)
    return x


def clean(text):
    """Whisper's text, ready to type into Claude: one line, no filler."""
    text = re.sub(r"\s+", " ", text or "").strip()
    return "" if HALLUCINATIONS.match(text) else text


class Transcriber:
    """Loads the Whisper model in the background; transcribe() is blocking."""

    def __init__(self, model=DEFAULT_MODEL, language=None, device="cpu"):
        self.model_name = model
        self.language = language or ("en" if model.endswith(".en") else None)
        self.device = device
        self.model = None
        self.error = None
        self._loaded = threading.Event()

    def start_loading(self):
        threading.Thread(target=self._load, daemon=True).start()
        return self

    def _load(self, device=None):
        device = device or self.device
        try:
            from faster_whisper import WhisperModel
            self.model = WhisperModel(self.model_name, device=device,
                                      compute_type="int8" if device == "cpu" else "auto")
            self.device = device
        except Exception as e:                 # noqa: BLE001 - reported to the user
            self.error = e
        finally:
            self._loaded.set()

    def wait(self, timeout=None):
        return self._loaded.wait(timeout)

    def transcribe(self, samples, rate):
        if not self._loaded.is_set():
            self._load()
        if self.model is None:
            raise RuntimeError(f"speech model didn't load: {self.error}")
        audio = to_16k_float(samples, rate)
        try:
            return self._run(audio)
        except RuntimeError as e:
            # A GPU without its CUDA libraries only fails here, on first use.
            if self.device == "cpu" or not re.search(r"cuda|cublas|cudnn", str(e), re.I):
                raise
            print(f"stt: GPU failed ({e}); using the CPU", file=sys.stderr, flush=True)
            self._load("cpu")
            return self._run(audio)

    def _run(self, audio):
        segments, _ = self.model.transcribe(
            audio, language=self.language, beam_size=1, vad_filter=True,
            condition_on_previous_text=False)
        return clean(" ".join(s.text for s in segments))


class SpeechDetector:
    """Is someone talking right now? Silero VAD on the last second of audio,
    re-checked every 0.1 s. Falls back to None (caller uses loudness) when the
    model isn't there."""

    WINDOW = 1.0         # seconds of audio Silero looks at
    EVERY = 0.1          # how often it looks
    RECENT = 0.25        # speech in the last this-many seconds counts as "talking"
    THRESHOLD = 0.5

    def __init__(self):
        self.model = None
        try:
            from faster_whisper.vad import get_vad_model
            self.model = get_vad_model()
        except Exception:                      # noqa: BLE001 - no VAD: loudness instead
            self.model = None
        self.reset()

    @property
    def ok(self):
        return self.model is not None

    def reset(self):
        self.buf = np.zeros(0, dtype=np.float32)
        self.since_check = 0.0
        self.talking = False

    def feed(self, frame, rate):
        """Add a frame; returns True while speech is heard (None without a model)."""
        if not self.ok:
            return None
        x = to_16k_float(frame, rate)
        self.buf = np.concatenate([self.buf, x])[-int(self.WINDOW * RATE):]
        self.since_check += len(x) / RATE
        if self.since_check >= self.EVERY and len(self.buf) >= 512:
            self.since_check = 0.0
            self.talking = self._speech_at_end()
        return self.talking

    def _speech_at_end(self):
        n = len(self.buf) // 512 * 512
        probs = np.asarray(self.model(self.buf[-n:])).reshape(-1)
        recent = max(1, int(self.RECENT * RATE / 512))
        return bool(np.max(probs[-recent:]) >= self.THRESHOLD)


def main():
    p = argparse.ArgumentParser(description="Transcribe a WAV file with the local model.")
    p.add_argument("wav", help="a WAV file (16-bit)")
    p.add_argument("--model", default=DEFAULT_MODEL,
                   help=f"Whisper model (default {DEFAULT_MODEL}; try small.en, or "
                        "base/small for other languages)")
    p.add_argument("--language", default=None, help="e.g. en, de, fr (default: detect)")
    p.add_argument("--device", default="cpu", help="cpu (default), cuda or auto")
    a = p.parse_args()
    if not available():
        sys.exit("faster-whisper isn't installed: pip install faster-whisper")
    import wave
    with wave.open(a.wav, "rb") as w:
        if w.getsampwidth() != 2:
            sys.exit("need a 16-bit WAV file")
        ch, rate = w.getnchannels(), w.getframerate()
        samples = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)[::ch]
    print(Transcriber(a.model, a.language, a.device).transcribe(samples, rate))


if __name__ == "__main__":
    main()
