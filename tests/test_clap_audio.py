"""Clap detection on recorded clips (tests/audio/, labelled in clips.csv).

Record the clips with tests/record_clips.py. Without them these tests skip.
"""

import os

import pytest

import clap_eval
import conftest

CLIPS = clap_eval.read_manifest()
needs_clips = pytest.mark.skipif(
    not CLIPS, reason="no recorded clips: run tests/record_clips.py")

_cache = {}


def results():
    """Every clip through the detector once, with today's default settings."""
    if "all" not in _cache:
        _cache["all"] = clap_eval.evaluate(CLIPS, clap_eval.detector_args())
        conftest.CLAP_RESULTS[:] = _cache["all"]
    return _cache["all"]


def result(file):
    return next(r for r in results() if r.clip.file == file)


@needs_clips
def test_every_labelled_clip_exists():
    missing = [c.file for c in CLIPS if not os.path.exists(c.path)]
    assert not missing, f"listed in clips.csv but missing: {missing}"


@needs_clips
@pytest.mark.parametrize("file", [c.file for c in CLIPS])
def test_no_false_triggers(file):
    r = result(file)
    assert r.false_triggers == 0, (
        f"{file}: expected {r.clip.expected} double clap(s), detector fired "
        f"{r.got} times at {r.triggers} s")


@needs_clips
def test_detection_rate():
    s = clap_eval.summary(results())
    if s["rate"] is None:
        pytest.skip("no double-clap clips recorded yet")
    assert s["rate"] >= 0.95, (
        f"detected {s['detected']}/{s['double_claps']} double claps "
        f"({100 * s['rate']:.1f}%); missed in {s['missed_clips']}")
