#!/usr/bin/env python3
"""Claude Code hooks for hands-free voice sessions (set up by wake_claude.sh).

    voice_hooks.py session-start   SessionStart      Claude is ready
    voice_hooks.py prompt          UserPromptSubmit  a prompt was sent
    voice_hooks.py stop            Stop              Claude finished its turn (saves
                                                     its answer to read aloud)
    voice_hooks.py interrupt       Interrupt         you pressed Esc
    voice_hooks.py end             SessionEnd        Claude was closed: mic off
    voice_hooks.py ask             PreToolUse(AskUserQuestion)
    voice_hooks.py permission      PermissionRequest

Events for the clap listener are written as files in $XDG_RUNTIME_DIR/wake-clap/events.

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

RUN = os.environ.get("WAKE_CLAP_RUN") or os.path.join(
    os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "wake-clap")
EVENTS = os.path.join(RUN, "events")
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
LAST_ANSWER = os.path.join(RUN, "last-answer.txt")
FRESH_NEXT = os.path.join(RUN, "fresh-next")   # next clap starts a new conversation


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
        pending = read(PENDING)
        remove(PENDING)
        remove(APPROVED)
        if pending and YES.match(said):
            with open(APPROVED, "w") as f:
                f.write(pending)
        event("submitted")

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
