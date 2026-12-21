#!/usr/bin/env bash
# Called by clap_detector.py on a double clap when no voice session is
# running: opens Claude Code in a normal terminal window, continuing your last
# conversation (claude --continue).
#
# Claude runs inside claude_relay.py, which is invisible but lets the clap
# listener type keys into Claude (start/send dictation) whichever window has
# focus. Hooks (voice_hooks.py) tell the listener when Claude is ready, when a
# prompt was sent and when Claude's turn is over.
set -u

HERE="$(cd "$(dirname "$0")" && pwd)"
RUN="${WAKE_CLAP_RUN:-${XDG_RUNTIME_DIR:-/tmp}/wake-clap}"
WORKDIR="${WAKE_CLAP_DIR:-$HOME}"
CLAUDE_BIN="${CLAUDE_BIN:-$(command -v claude || echo "$HOME/.local/bin/claude")}"
mkdir -p "$RUN/events"

H="WAKE_CLAP_RUN='$RUN' python3 '$HERE/voice_hooks.py'"
hook() { printf '[{"hooks":[{"type":"command","command":"%s %s"}]}]' "$H" "$1"; }
hookm() { printf '[{"matcher":"%s","hooks":[{"type":"command","command":"%s %s"}]}]' "$1" "$H" "$2"; }

# Tap mode: one Space starts recording, the next sends. Passed with
# --settings so your own settings are left alone.
SETTINGS=$(cat <<EOF
{"voice":{"enabled":true,"mode":"tap","autoSubmit":true},
 "hooks":{
  "SessionStart":$(hook session-start),
  "UserPromptSubmit":$(hook prompt),
  "Stop":$(hook stop),
  "SessionEnd":$(hook end),
  "Interrupt":$(hook interrupt),
  "PreToolUse":$(hookm AskUserQuestion ask),
  "PermissionRequest":$(hook permission)}}
EOF
)

# Close a leftover session from an older version, if any (conversation is saved).
if [ -f "$RUN/claude.pid" ]; then
    old=$(cat "$RUN/claude.pid")
    if [ -n "$old" ] && kill -0 "$old" 2>/dev/null &&
       grep -q claude "/proc/$old/cmdline" 2>/dev/null; then
        kill -TERM "$old"
        for _ in $(seq 20); do kill -0 "$old" 2>/dev/null || break; sleep 0.1; done
    fi
fi
rm -f "$RUN/claude.pid" "$RUN"/events/* "$RUN"/permission-*  # keeps fresh-next

# Continue the last conversation in WORKDIR if there is one.
proj="$HOME/.claude/projects/$(printf '%s' "$WORKDIR" | sed 's/[^A-Za-z0-9]/-/g')"
cont=()
if [ -f "$RUN/fresh-next" ]; then
    rm -f "$RUN/fresh-next"          # last chat ended with goodbye: start fresh
elif compgen -G "$proj/*.jsonl" >/dev/null; then
    cont=(--continue)
fi

# Written to a file because Ptyxis rewrites "$" in command-line arguments.
{
    printf 'cd %q || exit 1\n' "$WORKDIR"
    printf 'echo $$ > %q\n' "$RUN/claude.pid"
    printf 'exec python3 %q %q %q %s --settings %q\n' \
        "$HERE/claude_relay.py" "$RUN/relay.sock" "$CLAUDE_BIN" "${cont[*]:-}" "$SETTINGS"
} > "$RUN/launch.sh"

if command -v ptyxis >/dev/null; then
    ptyxis --new-window -- bash "$RUN/launch.sh" >/dev/null 2>&1 &
elif command -v gnome-terminal >/dev/null; then
    gnome-terminal -- bash "$RUN/launch.sh" >/dev/null 2>&1 &
else
    echo "no terminal found (ptyxis or gnome-terminal)" >&2
    exit 1
fi
