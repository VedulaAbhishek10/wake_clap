# Wake Clap

[![CI](https://github.com/VedulaAbhishek10/wake_clap/actions/workflows/ci.yml/badge.svg)](https://github.com/VedulaAbhishek10/wake_clap/actions/workflows/ci.yml)

Clap twice (or say "Hey Jarvis") and talk to [Claude Code](https://claude.com/claude-code)
hands-free. Claude opens to AC/DC's "Back In Black", greets you, and listens.
You talk, it works, it reads you the answer, and it listens again, so a
whole conversation happens without touching the keyboard.

<!-- Demo: a short GIF or video of a double clap and a spoken exchange goes here. -->

Runs on Linux (used daily), macOS and Windows (tested in CI; real-machine
reports welcome).

## Quick start

You need [Claude Code](https://claude.com/claude-code) and Python 3.10+.

```bash
git clone https://github.com/VedulaAbhishek10/wake_clap.git
cd wake_clap
./install.sh            # Windows: powershell -ExecutionPolicy Bypass -File install.ps1
```

That installs everything into `.venv`, downloads the voice, and starts Wake
Clap at login. Then:

1. **Clap twice.** Claude opens and the music plays.
2. **After the chime, talk.** Stop talking and it sends what you said.
3. **Listen.** Claude reads a one-line summary of its answer, then chimes
   and listens again. Clap to cut it short.
4. **Say "bye"** (or "see you later", "that's all"...) to end the chat.

Something not working? `.venv/bin/wake-clap doctor` checks everything and
says how to fix it.

## What it can do

- **Answers out loud**, summed up in a sentence or two; the full answer
  stays on screen.
- **Progress while Claude works**: "Running the tests", "Making changes".
- **Permission prompts and questions by voice**: say "yes", or "option 2".
- **Switch projects by voice**: "open the wake clap project".
- **Wake word** "Hey Jarvis", alongside or instead of clapping.
- **Local speech-to-text** with Whisper: offline, any login, other languages.
- **Interrupt by talking** (with headphones or echo cancellation).
- **Tray icon** showing whether it's listening, thinking or speaking.
- **Clap patterns**: three claps to pause the music, or anything you like.
- **Morning briefing** on the first clap of the day: meetings, weather,
  repos with uncommitted changes.

Details for each: [features](https://github.com/VedulaAbhishek10/wake_clap/blob/main/docs/features.md).

## Everyday commands

```bash
wake-clap status        # running? listening, thinking, speaking?
wake-clap stop / start  # the background service
wake-clap config        # settings (wake word, local speech-to-text, ...)
wake-clap doctor        # check everything
```

From a clone they're in `.venv/bin/` (Windows: `.venv\Scripts\`).

## Documentation

- [Features](https://github.com/VedulaAbhishek10/wake_clap/blob/main/docs/features.md): entrance, wake word, local speech-to-text,
  project switching, interrupting, tray icon
- [Setup and settings](https://github.com/VedulaAbhishek10/wake_clap/blob/main/docs/setup.md): install details per platform, the
  config file, tuning clap detection, requirements
- [How it works](https://github.com/VedulaAbhishek10/wake_clap/blob/main/docs/architecture.md): the pieces and how they talk
- [Privacy and safety](https://github.com/VedulaAbhishek10/wake_clap/blob/main/docs/privacy.md): what stays on your machine, what
  doesn't, and how voice approvals work
- [Troubleshooting](https://github.com/VedulaAbhishek10/wake_clap/blob/main/docs/troubleshooting.md)
- [Development](https://github.com/VedulaAbhishek10/wake_clap/blob/main/docs/development.md) and [contributing](https://github.com/VedulaAbhishek10/wake_clap/blob/main/CONTRIBUTING.md)

## License

MIT, see [LICENSE](https://github.com/VedulaAbhishek10/wake_clap/blob/main/LICENSE). Third-party parts and their licenses:
[docs/licenses.md](https://github.com/VedulaAbhishek10/wake_clap/blob/main/docs/licenses.md).
