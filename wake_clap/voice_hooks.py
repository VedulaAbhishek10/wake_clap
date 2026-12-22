#!/usr/bin/env python3
"""Claude Code hooks for hands-free voice sessions (set up by wake_claude.py).

    voice_hooks.py session-start   SessionStart      Claude is ready
    voice_hooks.py prompt          UserPromptSubmit  a prompt was sent (and asks
                                                     Claude to end with a 🔊 line);
                                                     "open the X project" switches
    voice_hooks.py stop            Stop              Claude finished its turn (saves
                                                     its answer to read aloud)
    voice_hooks.py interrupt       Interrupt         you pressed Esc
    voice_hooks.py end             SessionEnd        Claude was closed: mic off
    voice_hooks.py ask             PreToolUse(AskUserQuestion)
    voice_hooks.py tool            PreToolUse        what Claude is doing, for a
                                                     short spoken progress cue
    voice_hooks.py permission      PermissionRequest

Events for the clap listener are written as files in RUN/events (see common.py).

Menus can't be answered by voice, so:
  * AskUserQuestion is blocked; Claude is told to list the options as a
    numbered list in its reply, and you answer by saying e.g. "option 3".
  * A permission prompt is turned into a spoken yes/no question. If your next
    prompt is "yes" (or "go ahead", ...), that exact same tool call is allowed
    once when Claude retries it. Anything else has to be asked again.
"""

import hashlib
import json
import os
import re
import sys

if __package__ in (None, ""):     # run as a file: make the package importable
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from wake_clap.common import EVENTS, FRESH_NEXT, LAST_ANSWER, RUN

PROGRESS = os.path.join(RUN, "progress.txt")
SWITCH_TO = os.path.join(RUN, "switch-to")     # "name\nfolder" for the listener
PENDING = os.path.join(RUN, "permission-pending")
APPROVED = os.path.join(RUN, "permission-approved")

YES = re.compile(r"^(yes|yeah|yep|yup|sure|ok|okay|go ahead|do it|approve[d]?|"
                 r"allow( it)?|proceed|go for it|confirm(ed)?)\b")
# Saying one of these ends the voice chat (mic off until you clap again).
GOODBYE = (r"(good ?bye|bye( bye)?|bye for now|see you( later| soon| around)?|see ya|"
           r"(we'?ll |i'?ll )?(meet|talk to|catch) you later|talk (to you )?later|"
           r"later then|good ?night|(stop|end|close|finish) (the )?(chat|conversation|session)|"
           r"(stop|end) (listening|voice( mode)?)|go to sleep|that'?s all( for now)?|"
           r"that'?s it( for now)?|we'?re done( here)?|i'?m done|pause( voice| listening)?)")
NAMES = (r"( (claude|jarvis|buddy|man|mate|then|now|for now|thanks|thank you|"
         r"have a (nice|good|great) (day|night|one|evening)))*")
BYE_END = re.compile(rf"(^|\b){GOODBYE}{NAMES}$")


# Added to every prompt: the 🔊 line is what speak.py reads aloud.
SPOKEN = (
    "The user is talking to you by voice; your reply is shown on screen and only "
    "its last line is read aloud. End every reply with one line that starts with "
    "\"🔊 \" and says the gist in one or two short, natural spoken sentences: no "
    "code, file paths, markdown or lists. If you are asking the user something, "
    "that line must ask it, with the choices (e.g. \"Option 1 keeps the old API, "
    "option 2 removes it. Which one?\").")


BASH_CUES = [
    (r"\b(pytest|unittest|tox|nox|jest|vitest|mocha|rspec|phpunit|ctest)\b|"
     r"\b(npm|pnpm|yarn|bun|go|cargo|dotnet|mvn|gradle|make|mix)\s+(run\s+)?test",
     "Running the tests"),
    (r"\b(pip|pipx|uv|npm|pnpm|yarn|bun|cargo|gem|brew|apt|apt-get|dnf|winget)\s+"
     r"(install|add|i|sync)\b", "Installing packages"),
    (r"\b(make|cmake|ninja|tsc|webpack|vite)\b|"
     r"\b(npm|pnpm|yarn|cargo|go|dotnet)\s+(run\s+)?build", "Building"),
    (r"\b(ruff|flake8|pylint|mypy|eslint|prettier|black|clippy|rubocop)\b", "Checking the code"),
    (r"^\s*git\b", "Using git"),
    (r"\b(curl|wget|gh)\b", "Fetching something"),
]
TOOL_CUES = {
    "Read": "Reading the code", "Grep": "Searching the code", "Glob": "Looking at the files",
    "LS": "Looking at the files", "Edit": "Making changes", "MultiEdit": "Making changes",
    "Write": "Writing a file", "NotebookEdit": "Editing the notebook",
    "WebFetch": "Reading a web page", "WebSearch": "Searching the web",
    "Task": "Getting a helper on it", "Agent": "Getting a helper on it",
}
SILENT_TOOLS = {"AskUserQuestion", "TodoWrite", "TodoRead", "ExitPlanMode", "EnterPlanMode",
                "ToolSearch", "Skill"}


def progress_cue(tool, tool_input=None):
    """A few words on what Claude is doing, to say aloud. None: say nothing."""
    if not tool or tool in SILENT_TOOLS:
        return None
    if tool == "Bash":
        cmd = str((tool_input or {}).get("command", ""))
        for pattern, cue in BASH_CUES:
            if re.search(pattern, cmd):
                return cue
        return "Running a command"
    return TOOL_CUES.get(tool, "Working on it")


def project_switch(said):
    """(name, folder) when the prompt asks to open a project from the config."""
    if len(said.split()) > 10:
        return None
    from wake_clap import config
    target = config.match_project(said, config.projects())
    if target and not os.path.isdir(target[1]):
        return None                    # a stale entry: let Claude answer instead
    return target


def is_goodbye(said):
    """A short prompt that ends with a goodbye phrase.
    "okay thanks bye", "we'll see you later", "stop the chat" -> yes;
    "write a goodbye message for my team" -> no."""
    return len(said.split()) <= 8 and bool(BYE_END.search(said))


def event(name):
    os.makedirs(EVENTS, exist_ok=True)
    open(os.path.join(EVENTS, name), "w").close()


def out(obj):
    json.dump(obj, sys.stdout)


def normalize(text):
    text = text.lower().strip()
    text = re.sub(r"[^\w\s']", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def call_id(data):
    blob = json.dumps([data.get("tool_name"), data.get("tool_input")], sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()


def read(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except FileNotFoundError:
        return None


def remove(path):
    try:
        os.remove(path)
    except FileNotFoundError:
        pass


def main():
    kind = sys.argv[1] if len(sys.argv) > 1 else ""
    if kind in ("-h", "--help"):
        print(__doc__.strip())
        return
    os.makedirs(EVENTS, exist_ok=True)
    try:
        data = json.load(sys.stdin)
    except ValueError:
        data = {}

    if kind == "session-start":
        event("ready")

    elif kind == "prompt":
        said = normalize(data.get("prompt", ""))
        if is_goodbye(said):
            open(FRESH_NEXT, "w").close()
            event("bye")
            out({"decision": "block",
                 "reason": "Voice chat ended. Clap twice to talk again."})
            return
        target = project_switch(said)
        if target:
            name, folder = target
            with open(SWITCH_TO, "w", encoding="utf-8") as f:
                f.write(f"{name}\n{folder}")
            event("switch")
            out({"decision": "block",
                 "reason": f"Switching to the {name} project ({folder})."})
            return
        pending = read(PENDING)
        remove(PENDING)
        remove(APPROVED)
        if pending and YES.match(said):
            with open(APPROVED, "w") as f:
                f.write(pending)
        event("submitted")
        out({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit",
                                    "additionalContext": SPOKEN}})

    elif kind == "stop":
        os.makedirs(RUN, exist_ok=True)
        with open(LAST_ANSWER, "w", encoding="utf-8") as f:
            f.write(data.get("last_assistant_message") or "")
        event("turn-done")

    elif kind == "end":
        if data.get("reason") != "clear":    # /clear also ends a session; keep going
            event("ended")

    elif kind == "interrupt":
        event("sleep")

    elif kind == "tool":
        cue = progress_cue(data.get("tool_name"), data.get("tool_input"))
        if cue:
            with open(PROGRESS, "w", encoding="utf-8") as f:
                f.write(cue)
            event("progress")

    elif kind == "ask":
        out({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": (
                "The user is talking to you by voice and can't use menus. Don't "
                "use AskUserQuestion. Ask the same question in your reply instead, "
                "as a short numbered list (1., 2., 3., ...), each option one line, "
                "then end your turn. The user will answer out loud, e.g. "
                "'option 2' or by describing their choice."),
        }})

    elif kind == "permission":
        cid = call_id(data)
        if read(APPROVED) == cid:
            remove(APPROVED)
            out({"hookSpecificOutput": {"hookEventName": "PermissionRequest",
                                        "decision": {"behavior": "allow"}}})
            return
        os.makedirs(RUN, exist_ok=True)
        with open(PENDING, "w") as f:
            f.write(cid)
        out({"hookSpecificOutput": {"hookEventName": "PermissionRequest", "decision": {
            "behavior": "deny",
            "message": (
                "Not run yet: the user is talking to you by voice and can't see "
                "permission menus. In one or two plain sentences, tell them what "
                "you want to do and why, ask them to say yes or no, and end your "
                "turn. If they say yes, retry exactly the same tool call with "
                "exactly the same input; it will then be allowed. If they say no "
                "or anything else, don't retry it."),
        }}})


if __name__ == "__main__":
    main()
