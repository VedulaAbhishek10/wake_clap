#!/usr/bin/env python3
"""Record the labelled clips for the clap test suite.

Walks through each clip in PLAN: tells you what to do, records from the same
microphone the detector uses, saves tests/audio/<name>.wav and its label in
tests/audio/clips.csv. Clips already recorded are skipped, so you can stop
and come back.

Stop the wake-clap service first, so it doesn't react to your claps:
    systemctl --user stop wake-clap        # Linux

Usage (from the project folder):
    .venv/bin/python tests/record_clips.py              # record what's missing
    .venv/bin/python tests/record_clips.py --list       # show the plan
    .venv/bin/python tests/record_clips.py --only door  # just the door clips
    .venv/bin/python tests/record_clips.py --only double_far_03 --redo

Every clip starts with 2 seconds of quiet so the detector can learn the
room's background noise, like it has when running all day.
"""

import argparse
import os
import sys
import time

import numpy as np

import clap_eval
from clap_eval import Clip

from wake_clap import clap_detector

LEAD_IN = 2.0   # seconds of quiet before "GO"

# (name, how many, double claps in each, seconds, what to do)
PLAN = [
    ("double_near", 5, 1, 6, "Sit where you usually sit. Clap twice, once."),
    ("double_far", 5, 1, 6, "Stand across the room. Clap twice, once."),
    ("double_soft", 5, 1, 6, "From your usual spot, clap twice quietly."),
    ("double_loud", 5, 1, 6, "From your usual spot, clap twice hard."),
    ("double_music", 3, 1, 8, "Play music at a normal level. Clap twice, once."),
    ("double_speech", 2, 1, 8, "Talk (or play a video with talking). Clap twice, once."),
    ("single_clap", 3, 0, 6, "Clap once."),
    ("applause", 2, 0, 8, "Applaud: clap many times quickly."),
    ("speech", 3, 0, 10, "Talk normally: read something aloud (nothing private)."),
    ("typing", 2, 0, 10, "Type on your keyboard, normally and then fast."),
    ("music", 2, 0, 12, "Play music with strong drums, fairly loud."),
    ("door_slam", 2, 0, 8, "Shut a door firmly (one or two times)."),
    ("dropped_object", 3, 0, 8, "Drop something onto a desk or the floor."),
    ("desk_knock", 2, 0, 8, "Knock on your desk: a few single knocks."),
    ("cough", 2, 0, 8, "Cough a few times."),
    ("quiet_room", 1, 0, 20, "Stay quiet: just the room."),
]


def planned_clips():
    for name, count, expected, seconds, what in PLAN:
        for i in range(1, count + 1):
            clip = Clip(f"{name}_{i:02d}.wav", expected,
                        "double" if expected else "other", what)
            yield clip, seconds


def record(seconds, device):
    """Record from the detector's microphone. Returns (int16 samples, rate)."""
    frames = clap_detector.audio_frames(device)
    got, rate = [], None
    total = LEAD_IN + seconds
    said_go = False
    last_shown = None
    start = time.monotonic()
    try:
        for frame in frames:
            got.append(frame)
            rate = rate or len(frame) * 1000 // clap_detector.FRAME_MS
            elapsed = time.monotonic() - start
            if not said_go and elapsed >= LEAD_IN:
                print("   GO!", flush=True)
                said_go = True
            left = int(total - elapsed) + 1
            if said_go and left != last_shown and left > 0:
                print(f"   {left}...", flush=True)
                last_shown = left
            if sum(len(f) for f in got) >= total * rate:
                break
    finally:
        frames.close()
    if not got:
        raise RuntimeError("no audio from the microphone")
    return np.concatenate(got)[: int(total * rate)], rate


def main():
    p = argparse.ArgumentParser(description="Record clips for the clap test suite.")
    p.add_argument("--list", action="store_true", help="show the plan and exit")
    p.add_argument("--only", help="record only clips whose name starts with this")
    p.add_argument("--redo", action="store_true", help="re-record clips that exist")
    p.add_argument("--device", default=None, help="microphone (as for clap_detector.py)")
    a = p.parse_args()

    labelled = {c.file: c for c in clap_eval.read_manifest()}
    todo = []
    for clip, seconds in planned_clips():
        if a.only and not clip.file.startswith(a.only):
            continue
        done = os.path.exists(clip.path)
        if a.list:
            print(f"{'x' if done else ' '} {clip.file:<22} {seconds:>2}s  {clip.description}")
            continue
        if done and not a.redo:
            labelled.setdefault(clip.file, clip)
            continue
        todo.append((clip, seconds))
    if a.list:
        return 0
    if not todo:
        print("Nothing to record: every clip in the plan exists (use --redo to replace).")
        return 0

    print(f"{len(todo)} clips to record. Each starts with {LEAD_IN:.0f} s of quiet;"
          " act after GO.\n")
    for n, (clip, seconds) in enumerate(todo, 1):
        print(f"[{n}/{len(todo)}] {clip.file}: {clip.description}")
        answer = input("   Enter = record, s = skip, q = quit: ").strip().lower()
        if answer == "q":
            break
        if answer == "s":
            continue
        print("   quiet...", flush=True)
        samples, rate = record(seconds, a.device)
        clap_eval.write_wav(clip.path, samples, rate)
        labelled[clip.file] = clip
        clap_eval.write_manifest(labelled.values())   # save as we go
        peak = np.max(np.abs(samples.astype(np.int32))) / 32768
        print(f"   saved ({len(samples) / rate:.1f} s, loudest {peak:.2f})\n")

    clap_eval.write_manifest(labelled.values())
    print("Score the detector with: .venv/bin/python tests/clap_eval.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
