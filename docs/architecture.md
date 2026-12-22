# How Wake Clap works

```mermaid
flowchart LR
    mic([Microphone]) --> listener
    subgraph listener [wake_clap/clap_detector.py: runs from login]
        clap[Clap detector] --> loop[VoiceDriver<br/>conversation loop]
        word[Wake word<br/>optional] --> loop
        stt[Whisper + Silero<br/>optional] --> loop
    end
    loop -- "opens (wake_claude.py)" --> term[Terminal window]
    term --> relay[claude_relay.py<br/>pseudo-terminal]
    relay --> claude[Claude Code]
    loop -- "keys: dictate, send, type text" --> relay
    claude -- "hooks (voice_hooks.py):<br/>ready, prompt, tool, turn done" --> events[(run folder:<br/>events, answer)]
    events --> loop
    loop -- "answer / progress" --> speak[speak.py<br/>Piper voice] --> spk([Speakers])
    loop -- state.json --> tray[tray.py<br/>tray icon]
```

Everything in the listener runs on your machine. The only thing that leaves
it is what Claude Code itself sends to Anthropic: your prompts and the code
Claude reads. See [privacy](privacy.md).


Clap twice and talk. Claude answers out loud, chimes, and listens again, so
you can hold a whole conversation by voice. Clap while it's talking to cut it
short and speak.

Say goodbye to end the chat: "bye", "see you later", "we'll meet you later",
"talk to you later", "stop the chat", "end the conversation", "that's all",
"good night"... (a short phrase ending with one of these). Claude stops
listening and says goodbye. The next double clap starts a **fresh
conversation** (`/clear` in the open window, or a new window without
`--continue`). Any other clap carries on the current conversation.

1. `wake_clap/clap_detector.py` runs in the background from login (systemd user service
   on Linux, launchd agent on macOS, Startup folder on Windows). It reads your
   mic (`pw-record` on Linux, PortAudio elsewhere) and looks for two sharp,
   short sounds 0.12–0.8 s apart. A third clap (applause) cancels it.
2. On the first double clap, `wake_clap/wake_claude.py` opens Claude Code in a terminal
   window (Ptyxis/GNOME Terminal/Konsole/xterm, Terminal.app, or a console
   window on Windows), continuing your last conversation (`claude
   --continue`), with voice in **tap** mode and the hooks below (via
   `--settings`, so your own settings are untouched).
   At the same time `entrance.py` plays the music and says the greeting (see
   [Entrance](#entrance)). The mic starts listening when the music stops.
3. Claude runs inside `wake_clap/claude_relay.py`, an invisible pass-through terminal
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

## Hooks (`wake_clap/voice_hooks.py`)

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

