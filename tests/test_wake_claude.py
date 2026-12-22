"""wake_claude.py: the settings Claude is started with, and --continue."""

import json
import os

import pytest

from wake_clap import wake_claude


@pytest.fixture
def run(tmp_path, monkeypatch):
    monkeypatch.setattr(wake_claude, "RUN", str(tmp_path))
    monkeypatch.setattr(wake_claude, "FRESH_NEXT", str(tmp_path / "fresh-next"))
    return tmp_path


def test_settings_turn_on_voice_and_every_hook(run, monkeypatch):
    monkeypatch.delenv("WAKE_CLAP_STT", raising=False)
    with open(wake_claude.write_settings()) as f:
        s = json.load(f)
    assert s["voice"] == {"enabled": True, "mode": "tap", "autoSubmit": True}
    assert s["env"]["WAKE_CLAP_RUN"] == str(run)
    kinds = {event: h[0]["hooks"][0]["command"].rsplit(" ", 1)[1]
             for event, h in s["hooks"].items()}
    assert kinds == {
        "SessionStart": "session-start", "UserPromptSubmit": "prompt",
        "Stop": "stop", "SessionEnd": "end", "Interrupt": "interrupt",
        "PreToolUse": "ask", "PermissionRequest": "permission",
    }
    ask, tool = s["hooks"]["PreToolUse"]
    assert ask["matcher"] == "AskUserQuestion"
    assert "matcher" not in tool and tool["hooks"][0]["command"].endswith(" tool")


def test_local_stt_leaves_claude_voice_mode_off(run, monkeypatch):
    monkeypatch.setenv("WAKE_CLAP_STT", "local")
    with open(wake_claude.write_settings()) as f:
        s = json.load(f)
    assert "voice" not in s and "Stop" in s["hooks"]


def test_hook_command_is_quoted_with_forward_slashes(run):
    with open(wake_claude.write_settings()) as f:
        cmd = json.load(f)["hooks"]["Stop"][0]["hooks"][0]["command"]
    assert "\\" not in cmd
    assert cmd.startswith('"') and 'voice_hooks.py" stop' in cmd


def project_dir(home, workdir):
    d = home / ".claude" / "projects" / "".join(
        c if c.isalnum() else "-" for c in workdir)
    d.mkdir(parents=True)
    return d


def test_continue_when_there_is_a_conversation(run, tmp_path, monkeypatch):
    monkeypatch.setattr(wake_claude, "HOME", str(tmp_path))
    monkeypatch.setattr(wake_claude, "WORKDIR", "/home/me/code")
    assert wake_claude.continue_flag() == []
    (project_dir(tmp_path, "/home/me/code") / "abc.jsonl").write_text("{}")
    assert wake_claude.continue_flag() == ["--continue"]


def test_fresh_start_after_goodbye(run, tmp_path, monkeypatch):
    monkeypatch.setattr(wake_claude, "HOME", str(tmp_path))
    monkeypatch.setattr(wake_claude, "WORKDIR", "/w")
    (project_dir(tmp_path, "/w") / "abc.jsonl").write_text("{}")
    (run / "fresh-next").touch()
    assert wake_claude.continue_flag() == []
    assert not (run / "fresh-next").exists()     # only once
    assert wake_claude.continue_flag() == ["--continue"]


def test_find_claude_prefers_env(monkeypatch):
    monkeypatch.setenv("CLAUDE_BIN", "/opt/claude")
    assert wake_claude.find_claude() == "/opt/claude"


def test_find_claude_falls_back(monkeypatch, tmp_path):
    monkeypatch.delenv("CLAUDE_BIN", raising=False)
    monkeypatch.setattr(wake_claude.shutil, "which", lambda _: None)
    monkeypatch.setattr(wake_claude, "HOME", str(tmp_path))
    assert wake_claude.find_claude() == "claude"
    bin_dir = tmp_path / ".local" / "bin"
    bin_dir.mkdir(parents=True)
    name = "claude.exe" if wake_claude.IS_WIN else "claude"
    (bin_dir / name).touch()
    assert wake_claude.find_claude() == os.path.join(str(tmp_path), ".local", "bin", name)
