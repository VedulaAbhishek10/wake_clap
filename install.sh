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
.venv/bin/pip install -q -r requirements.txt
.venv/bin/pip install -q -U "yt-dlp[default]"   # YouTube changes often

echo "==> voice: $VOICE"
[ -f "voices/$VOICE.onnx" ] ||
    .venv/bin/python -m "$(.venv/bin/python -c 'import piper_tts' 2>/dev/null &&
        echo piper_tts || echo piper).download_voices" "$VOICE" --data-dir voices

chmod +x clap_detector.py wake_claude.py entrance.py doctor.py

if [ "$OS" = Darwin ]; then
    echo "==> launchd agent"
    PLIST="$HOME/Library/LaunchAgents/com.wakeclap.plist"
    mkdir -p "$HOME/Library/LaunchAgents"
    launchctl unload "$PLIST" 2>/dev/null || true
    sed -e "s|@WAKE_CLAP_DIR@|$HERE|g" -e "s|@HOME@|$HOME|g" macos/com.wakeclap.plist > "$PLIST"
    launchctl load "$PLIST"
    echo "Done. Clap twice to start. Logs: tail -f ~/Library/Logs/wake-clap.log"
    echo "macOS asks for Microphone access the first time (and Automation access"
    echo "to Terminal when Claude first opens): allow both."
else
    echo "==> systemd user service"
    mkdir -p "$HOME/.config/systemd/user"
    sed "s|@WAKE_CLAP_DIR@|$HERE|g" systemd/wake-clap.service \
        > "$HOME/.config/systemd/user/wake-clap.service"
    systemctl --user daemon-reload
    systemctl --user enable wake-clap.service
    systemctl --user restart wake-clap.service
    echo "Done. Clap twice to start. Logs: journalctl --user -u wake-clap -f"
fi
