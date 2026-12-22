# Privacy and safety

Wake Clap listens to your microphone all the time it runs, so here is exactly
what happens to what it hears, and what leaves your machine.

## What stays on your machine

- **Clap detection and the wake word.** Audio is read in 10 ms pieces,
  analysed in memory and thrown away. It isn't recorded, saved or sent
  anywhere. The log notes only *that* something triggered ("double clap",
  "wake word (score 0.83)").
- **Local speech-to-text** (`stt = "local"`). While you talk, the recording is
  kept in memory, transcribed by Whisper on your machine, and discarded. The
  text is typed into Claude Code; the log records only how many words.
- **Speech.** Answers are read aloud by Piper, a voice model running locally.
- **Tray icon, doctor, config.** Local only.

## What leaves your machine

- **Your prompts and Claude's work**, through Claude Code, exactly as if you
  typed them: Claude Code sends them to Anthropic. See Anthropic's privacy
  policy and Claude Code's data usage documentation.
- **Your voice, with Claude Code's own dictation** (the default,
  `stt = "claude"`). Wake Clap only presses Space to start and stop Claude
  Code's [voice dictation](https://code.claude.com/docs/en/voice-dictation),
  which "streams your recorded audio to Anthropic's servers for transcription",
  with the current project name and git branch as recognition hints. Its
  documentation doesn't say how long that audio is kept. Use `stt = "local"`
  to keep audio on your machine.
- **Downloads on first use**: the Piper voice, the Whisper model (Hugging
  Face) and the wake word models (GitHub). Nothing about you is sent.
- **Morning briefing**, only if you set it up: the place name goes to
  wttr.in for the weather, and a calendar URL is fetched. Repos are checked
  locally with `git status`.
- **The entrance music** comes from Spotify, YouTube or your browser, unless
  you keep a local copy (`wake-clap download-music`) or turn it off
  (`music = false`).

## Files it writes

In a private run folder (`$XDG_RUNTIME_DIR/wake-clap` on Linux, the temp
folder elsewhere): Claude's last answer (to read it aloud), the latest
progress cue, the current state, and small event files. They're overwritten
as you go and cleared when the computer restarts on Linux. Nothing is kept
across sessions except the log.

## Voice approvals: how they work, and their limits

Claude Code asks before it runs commands or edits files you haven't
pre-approved. A menu can't be answered by voice, so Wake Clap does this:

1. The request is refused for now, and Claude is told to explain in one or
   two sentences what it wants to do and why, and to ask you yes or no.
2. If your **next** prompt starts with a yes ("yes", "go ahead", "do it"...),
   that **exact** tool call, with exactly the same input, is allowed **once**
   when Claude retries it. Anything else is a no.

What that means in practice:

- You approve Claude's **description** of the action, not the action as you'd
  see it on screen. Claude usually describes it accurately, but if it matters,
  look at the screen before you say yes.
- **Anyone in the room** who says "yes" at the right moment approves it, and
  speech recognition can mishear.
- An approval can't be reused: a different command, or the same one again
  later, asks again.
- Your own Claude Code permission settings still apply first. Commands you
  deny there stay denied; to be safe by voice, keep risky commands in your
  `deny` list or ask mode rather than relying on a spoken yes.

## Turning it off

`wake-clap stop` stops listening; Pause in the tray menu ignores claps until
you resume; `wake-clap uninstall-service` stops it starting at login.
