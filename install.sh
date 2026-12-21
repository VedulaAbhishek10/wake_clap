#!/usr/bin/env bash
# Sets up Wake Clap: text-to-speech venv, the Piper voice, and the systemd
# user service that listens for claps from login.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
VOICE="${WAKE_CLAP_VOICE_NAME:-en_GB-alan-medium}"
cd "$HERE"

for cmd in python3 pw-record pw-play notify-send; do
    command -v "$cmd" >/dev/null || { echo "missing: $cmd" >&2; exit 1; }
done
python3 -c "import numpy" 2>/dev/null ||
    { echo "missing: numpy for python3 (e.g. sudo dnf install python3-numpy)" >&2; exit 1; }
command -v claude >/dev/null || [ -x "$HOME/.local/bin/claude" ] ||
    echo "warning: Claude Code (claude) not found on PATH" >&2

echo "==> text-to-speech (.venv)"
[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -q -r requirements.txt

echo "==> voice: $VOICE"
[ -f "voices/$VOICE.onnx" ] ||
    .venv/bin/python -m piper.download_voices "$VOICE" --data-dir voices

echo "==> systemd user service"
chmod +x clap_detector.py wake_claude.sh
mkdir -p "$HOME/.config/systemd/user"
sed "s|@WAKE_CLAP_DIR@|$HERE|g" systemd/wake-clap.service \
    > "$HOME/.config/systemd/user/wake-clap.service"
systemctl --user daemon-reload
systemctl --user enable --now wake-clap.service

echo "Done. Clap twice to start. Logs: journalctl --user -u wake-clap -f"
