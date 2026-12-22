#!/usr/bin/env python3
"""Replay recorded clips through ClapDetector and score it.

Each clip in tests/audio/ is labelled in tests/audio/clips.csv with how many
double claps it contains (0 for everything that isn't one). The clip is cut
into 10 ms frames and fed to the detector with a fake clock, exactly as the
live loop does with the microphone.

Usage (from the project folder):
    .venv/bin/python tests/clap_eval.py                 # score today's settings
    .venv/bin/python tests/clap_eval.py --ratio 6       # try other detector flags
    .venv/bin/python tests/clap_eval.py -v              # also list trigger times

Any clap_detector.py flag (--ratio, --min-peak, --min-gap, --max-gap,
--cooldown) can be passed to try settings before changing the defaults.
"""

import csv
import os
import sys
import wave
from dataclasses import dataclass, field

import numpy as np

TESTS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TESTS)
AUDIO = os.path.join(TESTS, "audio")
MANIFEST = os.path.join(AUDIO, "clips.csv")
FIELDS = ["file", "expected", "kind", "description"]

if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from wake_clap import clap_detector  # noqa: E402

# The live loop uses time.monotonic(), which is far from zero. Start the fake
# clock there too, or the detector's cooldown (measured from 0) would swallow
# a double clap in a clip's first few seconds.
CLOCK_START = 1000.0


@dataclass
class Clip:
    file: str
    expected: int        # double claps in the clip
    kind: str            # "double" (contains double claps) or "other"
    description: str = ""

    @property
    def path(self):
        return os.path.join(AUDIO, self.file)


@dataclass
class Result:
    clip: Clip
    triggers: list = field(default_factory=list)   # seconds into the clip

    @property
    def got(self):
        return len(self.triggers)

    @property
    def detected(self):
        return min(self.got, self.clip.expected)

    @property
    def false_triggers(self):
        return max(self.got - self.clip.expected, 0)


def read_manifest(path=MANIFEST):
    if not os.path.exists(path):
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return [Clip(r["file"], int(r["expected"]), r["kind"], r.get("description", ""))
                for r in csv.DictReader(f)]


def write_manifest(clips, path=MANIFEST):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for c in sorted(clips, key=lambda c: c.file):
            w.writerow({"file": c.file, "expected": c.expected, "kind": c.kind,
                        "description": c.description})


def read_wav(path):
    """Mono int16 samples and the sample rate. Stereo keeps the first channel."""
    with wave.open(path, "rb") as w:
        if w.getsampwidth() != 2:
            raise ValueError(f"{path}: need 16-bit audio, got {8 * w.getsampwidth()}-bit")
        rate, channels = w.getframerate(), w.getnchannels()
        data = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
    return data[::channels].copy(), rate


def write_wav(path, samples, rate):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(np.asarray(samples, dtype=np.int16).tobytes())


def detector_args(argv=()):
    """The detector's settings: its defaults, changed by any flags given."""
    return clap_detector.parse_args(list(argv))


def find_triggers(samples, rate, args):
    """Seconds into the audio at which the detector reports a double clap."""
    det = clap_detector.ClapDetector(args)
    step = rate * clap_detector.FRAME_MS // 1000
    hits = []
    for i in range(len(samples) // step):
        t = i * step / rate
        if det.feed(samples[i * step:(i + 1) * step], CLOCK_START + t):
            hits.append(round(t, 2))
    return hits


def evaluate(clips, args):
    results = []
    for c in clips:
        samples, rate = read_wav(c.path)
        results.append(Result(c, find_triggers(samples, rate, args)))
    return results


def summary(results):
    doubles = [r for r in results if r.clip.kind == "double"]
    expected = sum(r.clip.expected for r in doubles)
    detected = sum(r.detected for r in doubles)
    return {
        "clips": len(results),
        "double_claps": expected,
        "detected": detected,
        "rate": detected / expected if expected else None,
        "false_triggers": sum(r.false_triggers for r in results),
        "false_clips": [r.clip.file for r in results if r.false_triggers],
        "missed_clips": [r.clip.file for r in doubles if r.detected < r.clip.expected],
    }


def report(results, verbose=False):
    """A table of every clip, then the totals, as lines of text."""
    lines = []
    width = max([len(r.clip.file) for r in results] + [4])
    lines.append(f"{'clip':<{width}}  want  got")
    for r in results:
        mark = "" if r.got == r.clip.expected else \
            ("  <- FALSE TRIGGER" if r.false_triggers else "  <- MISSED")
        line = f"{r.clip.file:<{width}}  {r.clip.expected:>4}  {r.got:>3}{mark}"
        if verbose and r.triggers:
            line += f"   at {', '.join(f'{t:.2f}s' for t in r.triggers)}"
        lines.append(line)
    s = summary(results)
    lines.append("")
    if s["rate"] is not None:
        lines.append(f"double claps detected: {s['detected']}/{s['double_claps']}"
                     f" ({100 * s['rate']:.1f}%, target >= 95%)")
    else:
        lines.append("double claps detected: no double-clap clips")
    lines.append(f"false triggers: {s['false_triggers']} (target 0)")
    return lines


def main():
    argv = sys.argv[1:]
    verbose = "-v" in argv
    argv = [a for a in argv if a != "-v"]
    if "-h" in argv or "--help" in argv:
        print(__doc__.strip())
        return 0
    clips = read_manifest()
    if not clips:
        print("No clips yet. Record some with: .venv/bin/python tests/record_clips.py")
        return 1
    missing = [c.file for c in clips if not os.path.exists(c.path)]
    if missing:
        print("Listed in clips.csv but missing: " + ", ".join(missing))
        return 1
    results = evaluate(clips, detector_args(argv))
    print("\n".join(report(results, verbose)))
    s = summary(results)
    ok = s["false_triggers"] == 0 and (s["rate"] is None or s["rate"] >= 0.95)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
