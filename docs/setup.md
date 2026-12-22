# Setup and settings

## Install

```bash
git clone https://github.com/VedulaAbhishek10/wake_clap.git
cd wake_clap
./install.sh                                        # Linux, macOS
```

```powershell
git clone https://github.com/VedulaAbhishek10/wake_clap.git
cd wake_clap
powershell -ExecutionPolicy Bypass -File install.ps1   # Windows
```

The installer creates `.venv`, installs Wake Clap into it (`pip install -e .`,
which gives you the `wake-clap` command in `.venv/bin`), downloads the Piper
voice into `voices/`, and starts the listener at login (`wake-clap
install-service`). Run it again after moving the folder.

Everyday commands (from the clone: `.venv/bin/wake-clap`):

```bash
wake-clap status          # running? listening, thinking, speaking?
wake-clap stop / start    # the background service
wake-clap doctor          # check everything, with a fix for each problem
wake-clap run --help      # every option
```

**Linux** (systemd user service `wake-clap`):

```bash
journalctl --user -u wake-clap -f                   # watch it work
systemctl --user restart wake-clap.service          # after changing the code
wake-clap uninstall-service                         # stop starting it at login
```

**macOS** (launchd agent `com.wakeclap`): logs in
`~/Library/Logs/wake-clap.log`; stop with
`wake-clap stop`. Allow
Microphone access, and Automation access to Terminal, when macOS asks.

**Windows** (shortcut "Wake Clap" in your Startup folder, runs `pythonw`
with no window): logs in `%TEMP%\wake-clap\wake-clap.log`; stop it in Task
Manager (pythonw.exe) or with `wake-clap stop`; `wake-clap uninstall-service`
removes the shortcut. Claude runs in a
console window through ConPTY (`pywinpty`).

## Settings

Every option below can live in a config file instead of on a command line:

```bash
wake-clap config            # opens it (created with every setting commented out)
wake-clap config --show     # what's in effect, and what came from the file
```

It's `~/.config/wake-clap/config.toml` on Linux,
`~/Library/Application Support/wake-clap/config.toml` on macOS and
`%APPDATA%\wake-clap\config.toml` on Windows. Settings use the option names:

```toml
wake = "both"          # --wake both
stt = "local"          # --stt local
silence = 1.2          # --silence 1.2
speak = false          # --no-speak
folder = "~/code"      # where Claude opens

[projects]
"wake clap" = "~/code/wake_clap"
```

Restart after changing it (`wake-clap stop && wake-clap start`). Options given
on the command line win over the file.

## Tuning

Stop the service (`wake-clap stop`), then run:

```bash
.venv/bin/wake-clap calibrate
```

Clap a few times. It prints levels and `>>> DOUBLE CLAP detected` without
launching anything. Put the values that work for you in the config file:

| Option | Default | Change it if |
|---|---|---|
| `--min-peak` | 0.08 | claps are missed (lower it) / bumps trigger it (raise it) |
| `--ratio` | 8.0 | noisy room triggers it (raise it) |
| `--max-gap` | 0.8 | you clap slowly |
| `--device` | default mic | use another mic (`--list-devices` shows them) |
| `--silence` | 1.5 | it sends mid-sentence (raise it) / waits too long (lower it); 0 turns auto-send off |
| `--speech-level` | auto | it never sends (raise it) / sends while you talk (lower it); auto = 3x background noise |
| `--no-speak` | off | you don't want answers read aloud |
| `--no-tray` | on | you don't want the tray icon |
| `--wake` | clap | `word`: "Hey Jarvis" instead; `both`: either ([features](features.md#wake-word---wake)) |
| `--stt` | claude | `local`: transcribe on your machine with Whisper ([features](features.md#local-speech-to-text---stt-local)) |
| `--interrupt` | off | talking over Claude should stop it (headphones or echo cancellation: [features](features.md#interrupt-by-talking)) |
| `--progress` | speech | while Claude works it says what it's doing ("Running the tests"), at most every 25 s and not for quick answers; `tick` for a soft tick instead, `off` for silence |
| `--action` | open Claude | run something else |
| `--no-music` / `--no-greeting` | on | you want a quiet start |
| `--music-source` | auto | force `spotify`, `youtube`, `browser` or `file` |
| `--music-file` | none | play your own file instead |
| `--music-seconds` | 12 | longer or shorter intro before it listens |
| `--greeting-voice` | system | `piper`: the voice answers are read in |

Environment for `wake_claude.py`: `WAKE_CLAP_DIR` (folder Claude opens in,
default your home), `CLAUDE_BIN`. For `speak.py`: `WAKE_CLAP_VOICE` (another
Piper `.onnx` voice), `WAKE_CLAP_SPEAK_MAX` (characters to read, default 1200).

## Requirements

- Claude Code, signed in with a claude.ai account (Claude's voice dictation
  needs it; with `stt = "local"` any login works)
- Python 3.10+ (the installer puts the packages in `.venv`)
- Linux: PipeWire (`pw-record`, `pw-play`), `notify-send`, and a terminal
  (Ptyxis, GNOME Terminal, Konsole, xfce4-terminal or xterm)
- macOS: Terminal.app
- Windows 10 or later
- For the music: the Spotify app, or `mpv` for YouTube (optional; the browser
  works without either)

