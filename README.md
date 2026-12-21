# Wake Clap

Clap twice and Claude Code opens and starts listening.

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

1. `clap_detector.py` runs in the background from login (systemd user
   service). It reads your mic through `pw-record` and looks for two sharp,
   short sounds 0.12–0.8 s apart. A third clap (applause) cancels it.
2. On the first double clap, `wake_claude.sh` opens Claude Code in a Ptyxis
   window, continuing your last conversation (`claude --continue`), with
   voice in **tap** mode and the hooks below (via `--settings`, so your own
   settings are untouched).
3. Claude runs inside `claude_relay.py`, an invisible pass-through terminal
   that lets the listener type keys into Claude, whichever window has focus.
4. The loop: Claude is ready → Space starts dictation → after 1.5 s of
   silence Space stops it and Claude sends (short answers like "option 3" get
   an Enter) → Claude works → its turn ends → `speak.py` reads the answer
   aloud → chime → listening again. A minute of silence pauses it. Closing Claude (window, `/exit`, Ctrl+C) stops it at once:
   speech is cut off and the mic goes off until the next double clap.
5. `speak.py` uses [Piper](https://github.com/OHF-Voice/piper1-gpl), a local
   neural voice (`voices/en_GB-alan-medium`), so nothing is sent anywhere.
   Code blocks and tables aren't read out ("the code is on screen"), and
   long answers stop after ~1200 characters ("the rest is on screen").

### Hooks (`voice_hooks.py`)

| Hook | What it does |
|---|---|
| `SessionStart` | tells the listener Claude is ready |
| `UserPromptSubmit` | tells it a prompt went in; blocks goodbye phrases and ends the chat; records a spoken "yes" to a permission question |
| `Stop` | Claude's turn is over: saves its answer to read aloud, then listen again |
| `Interrupt` | you pressed Esc: pause |
| `SessionEnd` | Claude was closed: stop reading aloud and turn the mic off (not on `/clear`) |
| `PreToolUse` (`AskUserQuestion`) | blocks the menu; Claude lists the options as 1., 2., 3. and you say "option 3" |
| `PermissionRequest` | blocks the menu; Claude asks yes/no out loud. Say "yes" and that exact same call is allowed once |

## Install

```bash
git clone https://github.com/VedulaAbhishek10/wake_clap.git
cd wake_clap
./install.sh
```

`install.sh` creates `.venv` with Piper (`requirements.txt`), downloads the
voice into `voices/`, and installs and starts the `wake-clap` systemd user
service pointing at this folder. Run it again after moving the folder.

```bash
journalctl --user -u wake-clap -f                   # watch it work
systemctl --user restart wake-clap.service          # after changing the code
systemctl --user disable --now wake-clap.service    # stop / disable
```

## Tuning

Stop the service (`systemctl --user stop wake-clap`), then run:

```bash
python3 clap_detector.py --calibrate
```

Clap a few times. It prints levels and `>>> DOUBLE CLAP detected` without
launching anything. Adjust options and add them to the `ExecStart=` line in
`~/.config/systemd/user/wake-clap.service`, then `systemctl --user daemon-reload`
and restart:

| Option | Default | Change it if |
|---|---|---|
| `--min-peak` | 0.08 | claps are missed (lower it) / bumps trigger it (raise it) |
| `--ratio` | 8.0 | noisy room triggers it (raise it) |
| `--max-gap` | 0.8 | you clap slowly |
| `--device` | default mic | use another mic (`pw-record --list-targets`) |
| `--silence` | 1.5 | it sends mid-sentence (raise it) / waits too long (lower it); 0 turns auto-send off |
| `--speech-level` | auto | it never sends (raise it) / sends while you talk (lower it); auto = 3x background noise |
| `--no-speak` | off | you don't want answers read aloud |
| `--action` | `wake_claude.sh` | run something else |

Environment for `wake_claude.sh`: `WAKE_CLAP_DIR` (folder Claude opens in,
default `$HOME`), `CLAUDE_BIN`. For `speak.py`: `WAKE_CLAP_VOICE` (another
Piper `.onnx` voice), `WAKE_CLAP_SPEAK_MAX` (characters to read, default 1200).

## Requirements

- Claude Code signed in with a claude.ai account (voice dictation needs it)
- Linux with PipeWire (`pw-record`, `pw-play`), `notify-send`
- `python3` + `numpy` (system Python; e.g. `sudo dnf install python3-numpy`)
- Ptyxis or GNOME Terminal

## License

MIT, see [LICENSE](LICENSE). Piper and its voices have their own licenses
(Piper is GPL-3.0); they're downloaded at install time, not included here.
