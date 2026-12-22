# Development

## Tests

```bash
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest
.venv/bin/ruff check .
```

CI runs the same on Linux and Windows on every push, and on macOS on `main`
and on manual runs (macOS runners are scarce).

The clap tests replay labelled recordings (`tests/audio/`) through the
detector and report how many double claps it caught and how often it fired
on something else (applause, speech, typing, music, a door slam...). To record
the clips from your own microphone, stop the service and run
`.venv/bin/python tests/record_clips.py`; it walks you through each one.

To try other detector settings on the same clips before changing anything:

```bash
.venv/bin/python tests/clap_eval.py --ratio 6 --min-peak 0.06 -v
```


## Layout

| Path | What |
|---|---|
| `wake_clap/clap_detector.py` | the listener: mic, `ClapDetector`, `VoiceDriver` (the conversation loop), options |
| `wake_clap/voice_hooks.py` | Claude Code hooks: events for the listener, goodbye, voice approvals, progress, project switching |
| `wake_clap/wake_claude.py` | opens Claude in a terminal with the hooks |
| `wake_clap/claude_relay.py` | pseudo-terminal that lets the listener type into Claude |
| `wake_clap/speak.py` | Piper text-to-speech, markdown to speech |
| `wake_clap/stt.py`, `wakeword.py` | optional local speech-to-text and wake word |
| `wake_clap/entrance.py` | the music and greeting |
| `wake_clap/tray.py`, `doctor.py`, `cli.py`, `config.py` | tray icon, checks, the `wake-clap` command, config file |
| `tests/` | tests, plus `record_clips.py` and `clap_eval.py` for clap detection |

Modules can run as files (`python wake_clap/speak.py -t hi`) or as modules
(`python -m wake_clap.speak -t hi`); hooks and child processes use file paths,
so a clone works without being pip-installed.

## Releasing

See [packaging/README.md](../packaging/README.md).
