"""Every script starts, imports cleanly on this platform, and answers --help
without doing anything (no terminal opened, no sound, no mic)."""

import os
import subprocess
import sys

import pytest

from conftest import ROOT

SCRIPTS = ["wake_clap/" + m + ".py" for m in (
    "briefing", "cli", "clap_detector", "claude_relay", "doctor", "entrance", "speak", "stt", "tray",
    "voice_hooks", "wake_claude", "wakeword")] + [
    "clap_detector.py", "tests/clap_eval.py", "tests/record_clips.py"]


@pytest.mark.parametrize("script", SCRIPTS)
def test_help(script, tmp_path):
    # cp1252: what a Windows console uses when piped. Help must still print.
    env = {**os.environ, "WAKE_CLAP_RUN": str(tmp_path / "run"), "PYTHONIOENCODING": "cp1252"}
    p = subprocess.run([sys.executable, os.path.join(ROOT, script), "--help"],
                       capture_output=True, text=True, env=env, timeout=60,
                       stdin=subprocess.DEVNULL)
    assert p.returncode == 0, p.stderr
    assert len(p.stdout.strip()) > 40
    assert not (tmp_path / "run").exists() or not os.listdir(tmp_path / "run")
