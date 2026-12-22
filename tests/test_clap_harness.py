"""The replay harness itself, on synthetic audio generated here.

These only check that clips are cut into frames and fed with the right clock;
they say nothing about real-world accuracy (that is test_clap_audio.py).
"""

import numpy as np

import clap_eval

RATE = 16000


def room(seconds, level=0.003, seed=0):
    rng = np.random.default_rng(seed)
    return rng.normal(0, level, int(seconds * RATE))


def add_clap(x, at, peak=0.6, seed=1):
    """A clap-like burst: broadband noise that dies away in ~15 ms."""
    rng = np.random.default_rng(seed)
    n = int(0.05 * RATE)
    burst = rng.normal(0, 1, n) * np.exp(-np.arange(n) / (0.004 * RATE))
    burst *= peak / np.max(np.abs(burst))
    i = int(at * RATE)
    x[i:i + n] += burst
    return x


def to_int16(x):
    return (np.clip(x, -1, 1) * 32767).astype(np.int16)


def triggers(x):
    return clap_eval.find_triggers(to_int16(x), RATE, clap_eval.detector_args())


def test_double_clap_fires_once():
    x = add_clap(add_clap(room(5), 2.0), 2.35, seed=2)
    hits = triggers(x)
    assert len(hits) == 1
    assert 2.3 <= hits[0] <= 2.5


def test_double_clap_early_in_clip_is_not_lost_to_cooldown():
    x = add_clap(add_clap(room(3), 1.0), 1.35, seed=2)
    assert len(triggers(x)) == 1


def test_single_clap_does_not_fire():
    assert triggers(add_clap(room(5), 2.0)) == []


def test_claps_too_far_apart_do_not_fire():
    assert triggers(add_clap(add_clap(room(6), 1.5), 3.0, seed=2)) == []


def test_steady_tone_does_not_fire():
    t = np.arange(5 * RATE) / RATE
    x = room(5) + 0.5 * np.sin(2 * np.pi * 440 * t) * (t > 2)
    assert triggers(x) == []


def test_wav_round_trip(tmp_path):
    x = to_int16(add_clap(room(1), 0.5))
    path = str(tmp_path / "c.wav")
    clap_eval.write_wav(path, x, RATE)
    y, rate = clap_eval.read_wav(path)
    assert rate == RATE and np.array_equal(x, y)


def test_manifest_round_trip(tmp_path):
    path = str(tmp_path / "clips.csv")
    clips = [clap_eval.Clip("b.wav", 0, "other", "cough"),
             clap_eval.Clip("a.wav", 1, "double", "near, twice")]
    clap_eval.write_manifest(clips, path)
    back = clap_eval.read_manifest(path)
    assert [c.file for c in back] == ["a.wav", "b.wav"]
    assert back[0] == clips[1]


def test_summary_counts_misses_and_false_triggers():
    a = clap_eval.Result(clap_eval.Clip("a.wav", 1, "double"), [])
    b = clap_eval.Result(clap_eval.Clip("b.wav", 1, "double"), [2.0])
    c = clap_eval.Result(clap_eval.Clip("c.wav", 0, "other"), [1.0, 3.0])
    s = clap_eval.summary([a, b, c])
    assert (s["detected"], s["double_claps"], s["false_triggers"]) == (1, 2, 2)
    assert s["missed_clips"] == ["a.wav"] and s["false_clips"] == ["c.wav"]
