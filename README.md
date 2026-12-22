# Wake Clap

[![CI](https://github.com/VedulaAbhishek10/wake_clap/actions/workflows/ci.yml/badge.svg)](https://github.com/VedulaAbhishek10/wake_clap/actions/workflows/ci.yml)

Clap twice and Claude Code opens to AC/DC's "Back In Black", greets you
with "Welcome back sir. Initializing all systems.", and starts listening.

Runs on **Linux** (tested), **macOS** and **Windows** (written, not yet tested
on real machines: please report what breaks).

## How it works

Clap twice and talk. Claude answers out loud, chimes, and listens again, so
you can hold a whole conversation by voice. Clap while it's talking to cut it
short and speak.

Say goodbye to end the chat: "bye", "see you later", "we'll meet you later",
"talk to you later", "stop the chat", "end the conversation", "that's all",
"good night"... (a short phrase ending with one of these). Claude stops
listening and says goodbye. The next double clap starts a **fresh
conversation** (`/clear` in the open window, or a new window without
`--continue`). Any other clap carries on the current conversation.

1. `clap_detector.py` runs in the background from login (systemd user service
   on Linux, launchd agent on macOS, Startup folder on Windows). It reads your
   mic (`pw-record` on Linux, PortAudio elsewhere) and looks for two sharp,
   short sounds 0.12–0.8 s apart. A third clap (applause) cancels it.
2. On the first double clap, `wake_claude.py` opens Claude Code in a terminal
   window (Ptyxis/GNOME Terminal/Konsole/xterm, Terminal.app, or a console
   window on Windows), continuing your last conversation (`claude
   --continue`), with voice in **tap** mode and the hooks below (via
   `--settings`, so your own settings are untouched).
   At the same time `entrance.py` plays the music and says the greeting (see
   [Entrance](#entrance)). The mic starts listening when the music stops.
3. Claude runs inside `claude_relay.py`, an invisible pass-through terminal
   that lets the listener type keys into Claude, whichever window has focus.
4. The loop: Claude is ready → Space starts dictation → after 1.5 s of
   silence Space stops it and Claude sends (short answers like "option 3" get
   an Enter) → Claude works → its turn ends → `speak.py` reads the answer
   aloud → chime → listening again. A minute of silence pauses it. Closing Claude (window, `/exit`, Ctrl+C) stops it at once:
   speech is cut off and the mic goes off until the next double clap.
5. `speak.py` uses [Piper](https://github.com/OHF-Voice/piper1-gpl), a local
   neural voice (`voices/en_GB-alan-medium`), so nothing is sent anywhere.
   Claude is asked to end each reply with a line starting with 🔊 that sums
   it up in a sentence or two; only that line is read aloud, the full answer
   stays on screen. If a reply has no 🔊 line, the whole answer is read, minus
   code blocks and tables ("the code is on screen"), stopping after ~1200
   characters ("the rest is on screen").

### Hooks (`voice_hooks.py`)

| Hook | What it does |
|---|---|
| `SessionStart` | tells the listener Claude is ready |
| `UserPromptSubmit` | tells it a prompt went in; asks Claude for the 🔊 summary line; blocks goodbye phrases and ends the chat; records a spoken "yes" to a permission question |
| `Stop` | Claude's turn is over: saves its answer to read aloud, then listen again |
| `Interrupt` | you pressed Esc: pause |
| `SessionEnd` | Claude was closed: stop reading aloud and turn the mic off (not on `/clear`) |
| `PreToolUse` (all tools) | tells the listener what Claude is doing, for the spoken progress cues |
| `PreToolUse` (`AskUserQuestion`) | blocks the menu; Claude lists the options as 1., 2., 3. and you say "option 3" |
| `PermissionRequest` | blocks the menu; Claude asks yes/no out loud. Say "yes" and that exact same call is allowed once |

## Entrance

Only when a clap **opens** Claude (not when it's already open). The music
plays for 12 s while Claude starts, with the greeting over it, then stops
before the mic listens (music would ruin dictation). Claps are ignored while
it plays: the drums would set it off.

Where the music comes from, the first that works:

| | Source | Needs |
|---|---|---|
| 1 | a local file | `music/back-in-black.mp3` (made by `wake-clap download-music`, see below), or any file with `--music-file` |
| 2 | Spotify | the Spotify desktop app installed (logged in). Linux: controlled over MPRIS; macOS: AppleScript; Windows: opens the track and presses the media Play key |
| 3 | YouTube, hidden | `mpv` (it uses `yt-dlp`), or `yt-dlp` + `ffplay`. Just the audio, no window |
| 4 | YouTube in the browser | nothing. **Can't be stopped automatically**: pause it yourself before you talk |

**Most reliable: a local copy.** YouTube refuses the stream now and then,
so save the song once and it starts instantly, offline:

```bash
wake-clap download-music     # music/back-in-black.mp3, 1 min from the riff
```

It's for your own use (downloading is against YouTube's terms), so it isn't
in the repo (`music/` is ignored) and the installer doesn't fetch it. Any
`music/back-in-black.mp3` you put there yourself works the same.

The greeting uses the computer's own voice (`spd-say`/`espeak-ng` on Linux,
`say -v Daniel` on macOS, SAPI on Windows); `--greeting-voice piper` uses the
voice Claude's answers are read in. Try it without clapping:

```bash
python -m wake_clap.entrance                       # the whole thing
python -m wake_clap.entrance --music-source spotify
```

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

## Switching projects by voice

Claude opens in your home folder (or `WAKE_CLAP_DIR`). To jump between
projects by voice, name them in `~/.config/wake-clap/config.toml`
(macOS: `~/Library/Application Support/wake-clap/config.toml`, Windows:
`%APPDATA%\wake-clap\config.toml`):

```toml
[projects]
"wake clap" = "~/code/wake_clap"
work = "~/work/main-repo"
```

Then say "open the wake clap project", "switch to work" or "let's work on
wake clap". It says "Opening wake clap", closes the current Claude and opens
one in that folder, carrying on that project's last conversation. Only names
in the file count, so "open the readme" still goes to Claude as usual.

## Local speech-to-text (`--stt local`)

By default your words are turned into text by Claude Code's own voice mode
(the listener presses Space for you), which needs a claude.ai login. With
`--stt local`, the listener records you itself, tells when you've stopped
with Silero VAD, transcribes with [faster-whisper](https://github.com/SYSTRAN/faster-whisper)
on your machine, and types the text into Claude. Offline, works with any
login (API key, Bedrock, ...), and other languages work too.

```bash
.venv/bin/pip install faster-whisper     # ~100 MB, once
```

Then set `stt = "local"` in the config file (`wake-clap config`) and restart. The model
(`base.en`, ~150 MB) downloads on first use. Options: `--whisper-model
small.en` (more accurate, slower), `--whisper-model small --language de`
for other languages, `--whisper-device cuda` for an NVIDIA GPU (falls back to
the CPU if CUDA isn't set up). Try a recording with `python -m wake_clap.stt file.wav`.

On a laptop CPU, `base.en` writes down a 5-second sentence in under a second.

## Wake word (`--wake`)

Say "Hey Jarvis" instead of clapping, with
[openWakeWord](https://github.com/dscripka/openWakeWord) on your machine:

```bash
.venv/bin/pip install --no-deps openwakeword==0.6.0
.venv/bin/pip install scipy scikit-learn tqdm requests
.venv/bin/python -m wake_clap.wakeword   # try it: prints each detection
```

(`--no-deps` because openWakeWord lists `tflite-runtime` on Linux, which has no
builds for current Pythons; Wake Clap uses its ONNX models instead.)

Then set `wake = "both"` (claps or the word) or `wake = "word"` (word only)
in the config file (`wake-clap config`) and restart. The models (~5 MB) download on first use. Each
detection is logged with its score: if it ever triggers by itself, raise
`--wake-threshold` (default 0.5). `--wake-word` takes another openWakeWord
model name or your own `.onnx`. Saying it while Claude talks cuts it short,
like a double clap.

## Interrupt by talking

Clapping twice always cuts Claude short. With `--interrupt`, talking over it
does too: after about half a second of your voice, it stops, chimes and
listens. Short sounds (a cough, a word to someone else) don't count.

The mic must not hear Claude's own voice, or it interrupts itself:

- **Headphones:** works as is.
- **Speakers on Linux:** use PipeWire's echo cancellation. Save this as
  `~/.config/pipewire/pipewire.conf.d/echo-cancel.conf`, restart PipeWire
  (`systemctl --user restart pipewire`), pick "Echo-cancelled speakers" as
  the output in your sound settings, and run with
  `--interrupt --device echo-cancel-source`:

  ```
  context.modules = [
    { name = libpipewire-module-echo-cancel
      args = {
        library.name = aec/libspa-aec-webrtc
        capture.props  = { node.name = "echo-cancel-capture" }
        source.props   = { node.name = "echo-cancel-source"
                           node.description = "Echo-cancelled mic" }
        sink.props     = { node.name = "echo-cancel-sink"
                           node.description = "Echo-cancelled speakers" }
        playback.props = { node.name = "echo-cancel-playback" }
      }
    }
  ]
  ```

- **Speakers on macOS and Windows:** there is no system-wide echo
  cancellation to plug in; use headphones, or leave `--interrupt` off.

Limits: echo cancellation reduces Claude's voice a lot but not always to
nothing; loud speakers close to the mic can still trigger it. If it stops
by itself, turn the volume down or raise `--speech-level`.

## Tray icon

While the listener runs, a tray / menu bar icon shows what it's doing: grey
(clap twice to start), blue (listening), red (recording: speak now), amber
(thinking), green (speaking), and a pause sign when paused. Its menu pauses
it (claps are ignored), opens the log, or quits Wake Clap. Turn it off with
`--no-tray`.

Linux needs a desktop with a tray: KDE, Cinnamon, XFCE and others have one.
Stock GNOME doesn't: install the *AppIndicator and KStatusNotifierItem
Support* extension (`gnome-shell-extension-appindicator`) and PyGObject in the
venv. Without a tray everything else works as before.

## When something doesn't work

```bash
.venv/bin/wake-clap doctor
```

It records a second from the mic, plays a short tone, and checks Claude Code
and your sign-in, the voice, the entrance song, the background service and the
last errors in the log. Each line is a tick or a cross with a one-line fix.
`--quiet` skips the mic and speaker.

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
| `--wake` | clap | `word`: "Hey Jarvis" instead; `both`: either (see below) |
| `--stt` | claude | `local`: transcribe on your machine with Whisper (see below) |
| `--interrupt` | off | talking over Claude should stop it (headphones or echo cancellation: see below) |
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

## Tests

```bash
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest
.venv/bin/ruff check .
```

CI runs the same on Linux, macOS and Windows on every push.

The clap tests replay labelled recordings (`tests/audio/`) through the
detector and report how many double claps it caught and how often it fired
on something else (applause, speech, typing, music, a door slam...). To record
the clips from your own microphone, stop the service and run
`.venv/bin/python tests/record_clips.py`; it walks you through each one.

To try other detector settings on the same clips before changing anything:

```bash
.venv/bin/python tests/clap_eval.py --ratio 6 --min-peak 0.06 -v
```

## Requirements

- Claude Code signed in with a claude.ai account (voice dictation needs it)
- Python 3.9+ (the installer puts the packages in `.venv`)
- Linux: PipeWire (`pw-record`, `pw-play`), `notify-send`, and a terminal
  (Ptyxis, GNOME Terminal, Konsole, xfce4-terminal or xterm)
- macOS: Terminal.app
- Windows 10 or later
- For the music: the Spotify app, or `mpv` for YouTube (optional; the browser
  works without either)

## License

MIT, see [LICENSE](LICENSE). Piper and its voices have their own licenses
(Piper is GPL-3.0); they're downloaded at install time, not included here.
