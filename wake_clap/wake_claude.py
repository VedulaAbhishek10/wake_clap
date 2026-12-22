#!/usr/bin/env python3
"""Called by clap_detector.py on a double clap when no voice session is
running: opens Claude Code in a terminal window, continuing your last
conversation (claude --continue).

Claude runs inside claude_relay.py, which is invisible but lets the clap
listener type keys into Claude (start/send dictation) whichever window has
focus. Hooks (voice_hooks.py) tell the listener when Claude is ready, when a
prompt was sent and when Claude's turn is over.

Environment: WAKE_CLAP_DIR (folder Claude opens in, default your home),
CLAUDE_BIN (path to claude), WAKE_CLAP_STT (local: leave Claude's voice mode
off, the listener types what you said).
"""

import glob
import json
import os
import re
import shlex
import shutil
import subprocess
import sys

if __package__ in (None, ""):     # run as a file: make the package importable
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from wake_clap.common import (EVENTS, FRESH_NEXT, IS_MAC, IS_WIN, PYTHON, RELAY_PORT,
                    RELAY_SOCK, RUN, applescript_str, log, script)

HOME = os.path.expanduser("~")


def _workdir():
    if os.environ.get("WAKE_CLAP_DIR"):
        return os.environ["WAKE_CLAP_DIR"]
    from wake_clap import config
    folder = config.load().get("folder")
    if isinstance(folder, str) and os.path.isdir(os.path.expanduser(folder)):
        return os.path.abspath(os.path.expanduser(folder))
    return HOME


WORKDIR = _workdir()


def find_claude():
    if os.environ.get("CLAUDE_BIN"):
        return os.environ["CLAUDE_BIN"]
    found = shutil.which("claude")
    if found:
        return found
    for name in (["claude.exe", "claude.cmd"] if IS_WIN else ["claude"]):
        p = os.path.join(HOME, ".local", "bin", name)
        if os.path.exists(p):
            return p
    return "claude"


def write_settings():
    """Voice in tap mode plus our hooks. Passed with --settings, so your own
    settings are left alone."""
    hook_py = script("voice_hooks")[1]
    # Hooks run through a shell (Git Bash on Windows): forward slashes and
    # double quotes work in all of them.
    base = f'"{PYTHON}" "{hook_py}"'.replace("\\", "/")

    def hook(kind, matcher=None):
        h = {"hooks": [{"type": "command", "command": f"{base} {kind}"}]}
        if matcher:
            h["matcher"] = matcher
        return [h]

    settings = {
        "env": {"WAKE_CLAP_RUN": RUN},
        "hooks": {
            "SessionStart": hook("session-start"),
            "UserPromptSubmit": hook("prompt"),
            "Stop": hook("stop"),
            "SessionEnd": hook("end"),
            "Interrupt": hook("interrupt"),
            "PreToolUse": hook("ask", "AskUserQuestion") + hook("tool"),
            "PermissionRequest": hook("permission"),
        },
    }
    if os.environ.get("WAKE_CLAP_STT") != "local":
        # Claude's own dictation, driven by Space presses from the listener.
        # With --stt local the listener transcribes and types the text itself.
        settings["voice"] = {"enabled": True, "mode": "tap", "autoSubmit": True}
    path = os.path.join(RUN, "settings.json")
    with open(path, "w") as f:
        json.dump(settings, f)
    return path


def continue_flag():
    """--continue if there's a conversation to continue, unless the last
    chat ended with goodbye (then start fresh)."""
    if os.path.exists(FRESH_NEXT):
        os.remove(FRESH_NEXT)
        return []
    proj = os.path.join(HOME, ".claude", "projects", re.sub(r"[^A-Za-z0-9]", "-", WORKDIR))
    return ["--continue"] if glob.glob(os.path.join(proj, "*.jsonl")) else []


def open_terminal(cmd):
    """Run cmd (a list) in a new terminal window, in WORKDIR."""
    if IS_WIN:
        subprocess.Popen(cmd, cwd=WORKDIR, creationflags=subprocess.CREATE_NEW_CONSOLE)
        return True

    # A small script, because some terminals rewrite "$" in arguments.
    script = os.path.join(RUN, "launch.sh")
    with open(script, "w") as f:
        f.write(f"cd {shlex.quote(WORKDIR)} || exit 1\nexec {shlex.join(cmd)}\n")
    if IS_MAC:
        return subprocess.run(
            ["osascript", "-e", 'tell application "Terminal"\n'
             f'  do script {applescript_str("bash " + shlex.quote(script))}\n'
             '  activate\nend tell'], capture_output=True).returncode == 0
    for term, args in (("ptyxis", ["--new-window", "--"]), ("gnome-terminal", ["--"]),
                       ("konsole", ["-e"]), ("xfce4-terminal", ["-x"]), ("xterm", ["-e"])):
        if shutil.which(term):
            subprocess.Popen([term, *args, "bash", script], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
            return True
    return False


def main():
    if any(a in ("-h", "--help") for a in sys.argv[1:]):
        print(__doc__.strip())
        return
    os.makedirs(EVENTS, exist_ok=True)
    for name in os.listdir(EVENTS):
        os.remove(os.path.join(EVENTS, name))
    for name in os.listdir(RUN):
        if name.startswith("permission-"):
            os.remove(os.path.join(RUN, name))

    endpoint = RELAY_PORT if IS_WIN else RELAY_SOCK
    cmd = [*script("claude_relay"), endpoint, find_claude(),
           *continue_flag(), "--settings", write_settings()]
    if not open_terminal(cmd):
        log("no terminal found")
        sys.exit(1)


if __name__ == "__main__":
    main()
