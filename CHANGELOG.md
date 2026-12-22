# Changelog

All notable changes. The format follows [Keep a Changelog](https://keepachangelog.com/),
and versions follow [Semantic Versioning](https://semver.org/).

## Unreleased

### Added
- Voice choice: `voice` in the config, `wake-clap voices`, `wake-clap
  download-voice NAME`, `speak.py --voice NAME`.
- Entrance song choice (`[entrance]`): random from songs or folders, or a
  different song per time of day.
- Clap patterns (`[clap-patterns]`): 3 to 6 claps for music control, pausing
  Wake Clap, or a command.
- Morning briefing on the first clap of the day (`[briefing]`: calendar,
  weather, repos with uncommitted changes).
- `wake-clap` command: `run`, `start`, `stop`, `status`, `config`, `doctor`,
  `calibrate`, `install-service`, `uninstall-service`, `download-voice`,
  `download-music`; installable with pip / pipx (`pyproject.toml`).
- Config file (`~/.config/wake-clap/config.toml` or the platform equivalent)
  for every setting, and `[projects]` for switching projects by voice.
- Spoken summaries: Claude ends each reply with a 🔊 line, which is read
  instead of the first 1200 characters.
- Spoken progress cues while Claude works (`progress`: speech, tick, off).
- Tray / menu bar icon with the current state; Pause, Open log, Quit.
- Interrupt by talking (`interrupt = true`, with headphones or echo cancellation).
- Local speech-to-text with faster-whisper and Silero VAD (`stt = "local"`).
- Wake word "Hey Jarvis" with openWakeWord (`wake = "word"` or `"both"`).
- `wake-clap doctor`: checks mic, speaker, Claude sign-in, voice, song, tray,
  service and recent log errors, each with a fix.
- Tests: recorded-clip harness for clap detection, unit tests for the voice
  loop, hooks, speech and launcher; CI on Linux, macOS and Windows.

### Changed
- Code moved into the `wake_clap` package; the installers call
  `wake-clap install-service`. Old service files keep working.
- Uses `piper_tts` (piper-tts's new module name), falling back to `piper`.

### Fixed
- Links at the end of a line no longer swallow the pause after them when
  read aloud; relative paths are read as their file name.
- `--help` no longer opens Claude (`wake_claude.py`) or waits for input.

## 0.1.0

First version: double clap to open Claude Code with voice dictation, answers
read aloud with Piper, goodbye phrases, permission prompts and questions by
voice, the "Back In Black" entrance; Linux, with macOS and Windows support.
