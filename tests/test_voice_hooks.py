"""voice_hooks.py: goodbye matching, and each hook as Claude Code runs it
(JSON on stdin, a reply on stdout, event files for the clap listener)."""

import json
import os
import subprocess
import sys

import pytest

from wake_clap import voice_hooks
from conftest import ROOT

HOOKS = os.path.join(ROOT, "wake_clap", "voice_hooks.py")


@pytest.mark.parametrize("said", [
    "bye", "goodbye", "good bye claude", "okay thanks bye", "bye for now",
    "see you later", "we'll see you later", "talk to you later", "good night jarvis",
    "stop the chat", "end the conversation", "that's all for now", "i'm done",
    "go to sleep", "bye then have a nice day", "pause listening",
])
def test_goodbyes(said):
    assert voice_hooks.is_goodbye(voice_hooks.normalize(said))


@pytest.mark.parametrize("said", [
    "write a goodbye message for my team",
    "add a bye function to the module",
    "see you later is the name of the song in the readme can you fix the typo",
    "why does the session end too early",
    "stop the server and run the tests again then tell me what failed please",
    "what's the time",
    "",
])
def test_not_goodbyes(said):
    assert not voice_hooks.is_goodbye(voice_hooks.normalize(said))


def test_normalize():
    assert voice_hooks.normalize("  OK, Bye!  ") == "ok bye"
    assert voice_hooks.normalize("We'll  see you\nlater.") == "we'll see you later"


@pytest.mark.parametrize("said,yes", [
    ("yes", True), ("yeah go ahead", True), ("ok", True), ("go for it", True),
    ("sure thing", True), ("allow it", True),
    ("no", False), ("not yet", False), ("yesterday's build", False), ("okayish", False),
])
def test_yes_words(said, yes):
    assert bool(voice_hooks.YES.match(said)) == yes


class Hooks:
    """Runs voice_hooks.py like Claude Code does, against a private run folder."""

    def __init__(self, run):
        self.run_dir = str(run)
        self.events = os.path.join(self.run_dir, "events")

    def __call__(self, kind, data=None):
        env = {**os.environ, "WAKE_CLAP_RUN": self.run_dir,
               "WAKE_CLAP_CONFIG": os.path.join(self.run_dir, "config.toml")}
        p = subprocess.run([sys.executable, HOOKS, kind], input=json.dumps(data or {}),
                           capture_output=True, text=True, env=env, timeout=20)
        assert p.returncode == 0, p.stderr
        return json.loads(p.stdout) if p.stdout.strip() else None

    def take_events(self):
        names = sorted(os.listdir(self.events)) if os.path.isdir(self.events) else []
        for n in names:
            os.remove(os.path.join(self.events, n))
        return names

    def exists(self, name):
        return os.path.exists(os.path.join(self.run_dir, name))


@pytest.fixture
def hooks(tmp_path):
    return Hooks(tmp_path)


def test_session_start_says_ready(hooks):
    assert hooks("session-start") is None
    assert hooks.take_events() == ["ready"]


def test_prompt_is_submitted_and_asks_for_a_spoken_line(hooks):
    out = hooks("prompt", {"prompt": "run the tests"})["hookSpecificOutput"]
    assert out["hookEventName"] == "UserPromptSubmit"
    assert "🔊" in out["additionalContext"]
    assert hooks.take_events() == ["submitted"]


def test_goodbye_blocks_prompt_and_ends_chat(hooks):
    reply = hooks("prompt", {"prompt": "Okay, thanks. Bye!"})
    assert reply["decision"] == "block"
    assert hooks.take_events() == ["bye"]
    assert hooks.exists("fresh-next")


def test_stop_saves_answer(hooks):
    hooks("stop", {"last_assistant_message": "All 12 tests pass."})
    assert hooks.take_events() == ["turn-done"]
    with open(os.path.join(hooks.run_dir, "last-answer.txt"), encoding="utf-8") as f:
        assert f.read() == "All 12 tests pass."


def test_end_and_clear(hooks):
    hooks("end", {"reason": "clear"})
    assert hooks.take_events() == []          # /clear: keep the voice loop going
    hooks("end", {"reason": "prompt_input_exit"})
    assert hooks.take_events() == ["ended"]


def test_interrupt_pauses(hooks):
    hooks("interrupt")
    assert hooks.take_events() == ["sleep"]


def test_ask_user_question_is_denied_with_instructions(hooks):
    out = hooks("ask", {"tool_name": "AskUserQuestion"})["hookSpecificOutput"]
    assert out["permissionDecision"] == "deny"
    assert "numbered list" in out["permissionDecisionReason"]


RM = {"tool_name": "Bash", "tool_input": {"command": "rm -rf build"}}
LS = {"tool_name": "Bash", "tool_input": {"command": "ls"}}


def decision(reply):
    return reply["hookSpecificOutput"]["decision"]["behavior"]


def test_permission_spoken_yes_allows_the_same_call_once(hooks):
    assert decision(hooks("permission", RM)) == "deny"      # asks you out loud
    hooks("prompt", {"prompt": "Yes, go ahead."})
    assert decision(hooks("permission", RM)) == "allow"     # Claude retries: allowed
    assert decision(hooks("permission", RM)) == "deny"      # but only once


def test_permission_yes_does_not_allow_a_different_call(hooks):
    hooks("permission", RM)
    hooks("prompt", {"prompt": "yes"})
    assert decision(hooks("permission", LS)) == "deny"


def test_permission_anything_but_yes_is_a_no(hooks):
    hooks("permission", RM)
    hooks("prompt", {"prompt": "no, don't delete it"})
    assert decision(hooks("permission", RM)) == "deny"


def test_yes_without_a_pending_question_approves_nothing(hooks):
    hooks("prompt", {"prompt": "yes"})
    assert decision(hooks("permission", RM)) == "deny"


def test_bad_json_is_ignored(hooks):
    env = {**os.environ, "WAKE_CLAP_RUN": hooks.run_dir}
    p = subprocess.run([sys.executable, HOOKS, "session-start"], input="not json",
                       capture_output=True, text=True, env=env, timeout=20)
    assert p.returncode == 0
    assert hooks.take_events() == ["ready"]


@pytest.mark.parametrize("tool,inp,cue", [
    ("Read", {}, "Reading the code"),
    ("Edit", {}, "Making changes"),
    ("WebSearch", {}, "Searching the web"),
    ("Bash", {"command": "python -m pytest -q"}, "Running the tests"),
    ("Bash", {"command": "npm run test"}, "Running the tests"),
    ("Bash", {"command": "cargo test --all"}, "Running the tests"),
    ("Bash", {"command": "pip install -r requirements.txt"}, "Installing packages"),
    ("Bash", {"command": "npm run build"}, "Building"),
    ("Bash", {"command": "ruff check ."}, "Checking the code"),
    ("Bash", {"command": "git status"}, "Using git"),
    ("Bash", {"command": "ls -la"}, "Running a command"),
    ("mcp__github__create_issue", {}, "Working on it"),
    ("TodoWrite", {}, None),
    ("AskUserQuestion", {}, None),
    (None, {}, None),
])
def test_progress_cues(tool, inp, cue):
    assert voice_hooks.progress_cue(tool, inp) == cue


def test_tool_hook_reports_progress(hooks):
    assert hooks("tool", {"tool_name": "Bash", "tool_input": {"command": "pytest"}}) is None
    assert hooks.take_events() == ["progress"]
    with open(os.path.join(hooks.run_dir, "progress.txt"), encoding="utf-8") as f:
        assert f.read() == "Running the tests"


def test_tool_hook_stays_quiet_for_bookkeeping(hooks):
    hooks("tool", {"tool_name": "TodoWrite"})
    assert hooks.take_events() == []


def test_open_a_configured_project(hooks, tmp_path):
    proj = tmp_path / "proj"
    proj.mkdir()
    with open(os.path.join(hooks.run_dir, "config.toml"), "w") as f:
        f.write(f'[projects]\n"wake clap" = {str(proj)!r}\n')
    reply = hooks("prompt", {"prompt": "Open the Wake Clap project."})
    assert reply["decision"] == "block"
    assert hooks.take_events() == ["switch"]
    with open(os.path.join(hooks.run_dir, "switch-to"), encoding="utf-8") as f:
        assert f.read() == f"wake clap\n{proj}"


def test_unknown_or_missing_project_goes_to_claude(hooks, tmp_path):
    with open(os.path.join(hooks.run_dir, "config.toml"), "w") as f:
        f.write(f'[projects]\ngone = {str(tmp_path / "deleted")!r}\n')
    for said in ("open the gone project", "open the readme"):
        out = hooks("prompt", {"prompt": said})
        assert "decision" not in out
        assert hooks.take_events() == ["submitted"]
