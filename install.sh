#!/usr/bin/env bash
# Sets up Wake Clap on Linux or macOS: a .venv with the Python packages, the
# Piper voice, and a background service that listens for claps from login
# (systemd user service on Linux, launchd agent on macOS).
# Windows: use install.ps1.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
VOICE="${WAKE_CLAP_VOICE_NAME:-en_GB-alan-medium}"
OS="$(uname -s)"
cd "$HERE"

need() { command -v "$1" >/dev/null || { echo "missing: $1${2:+ ($2)}" >&2; exit 1; }; }
need python3
if [ "$OS" = Linux ]; then
    need pw-record "PipeWire"; need pw-play "PipeWire"; need notify-send "libnotify"
fi
command -v claude >/dev/null || [ -x "$HOME/.local/bin/claude" ] ||
    echo "warning: Claude Code (claude) not found on PATH" >&2
command -v mpv >/dev/null || { command -v yt-dlp >/dev/null && command -v ffplay >/dev/null; } ||
    echo "note: for Back In Black from YouTube without a browser tab, install mpv" \
         "(it uses yt-dlp). Or have the Spotify app installed." >&2

echo "==> Python packages (.venv)"
[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -q -e .
.venv/bin/pip install -q -U "yt-dlp[default]"   # YouTube changes often

echo "==> voice: $VOICE"
WAKE_CLAP_VOICE_NAME="$VOICE" .venv/bin/wake-clap download-voice

echo "==> start at login"
.venv/bin/wake-clap install-service
echo "Done. Clap twice to start. If something doesn't work: .venv/bin/wake-clap doctor"
