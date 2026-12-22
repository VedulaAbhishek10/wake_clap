# Features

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

### Your own songs

Pick something else, or a different song each time, in the config file:

```toml
[entrance]
songs = ["~/Music/entrance/", "~/Music/thunderstruck.mp3"]   # files or folders: random pick
morning = "~/Music/calm.mp3"        # 5-12; also afternoon (12-17), evening (17-22), night (22-5)
```

The time of day's choice wins when it's set; otherwise one of `songs` is
picked at random on every entrance. With nothing set it's Back In Black.
Your own files play from the start for `music-seconds` (12 s by default).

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


## Morning briefing

On the first clap of the day, after the entrance, Wake Clap tells you about
your day before it listens: "Good morning. You have 2 meetings today:
standup at 9:30 AM and design review at 2 PM. Weather in London: light rain,
7 degrees. 3 repos have uncommitted changes: wake clap, api and notes."

It's off until you add a `[briefing]` table to the config file (`wake-clap
config`); each line is optional:

```toml
[briefing]
calendar = "~/calendar.ics"   # an .ics file or URL (Google Calendar: Settings >
                              # your calendar > "Secret address in iCal format")
weather = "London"            # a place name for wttr.in
repos = ["~/code"]            # folders to scan (two levels deep) for git repos
```

Try it any time with `python -m wake_clap.briefing`. Recurring calendar
events count only on their first date, and times with a time zone are read
as written.

## Clap patterns

Two claps open Claude. Give other counts a job in the config file:

```toml
[clap-patterns]
3 = "play-pause"      # music: play-pause, next, previous
4 = "pause"           # pause / resume Wake Clap itself (like the tray menu)
5 = "notify-send hi"  # or any command
```

Patterns work for 3 to 6 claps; a longer burst is applause and does nothing.
Music control uses `playerctl` (or any MPRIS player) on Linux, Spotify or
Music on macOS, and the media keys on Windows.

With patterns set, a double clap has to wait about a second to be sure no
third clap is coming. Without them it fires at once, as before.

## Voices

Answers are read in Piper's `en_GB-alan-medium` voice. To use another:

```bash
wake-clap voices                            # what's installed, and some to try
wake-clap download-voice en_US-ryan-high
python -m wake_clap.speak --voice en_US-ryan-high -t "Hello, how does this sound?"
```

Then set `voice = "en_US-ryan-high"` in the config file (or a path to any
Piper `.onnx` voice). The greeting uses it too with `greeting-voice = "piper"`.
All voices: [rhasspy/piper-voices](https://huggingface.co/rhasspy/piper-voices).
Their licenses differ, so check a voice's MODEL_CARD before using it for
anything public (see [licenses](licenses.md)).
