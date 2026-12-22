# Troubleshooting

Start with the doctor. It checks the mic, the speaker, Claude Code and your
sign-in, the voice, the entrance song, the tray, the service and the last
errors in the log, and gives a one-line fix for each problem:

```bash
wake-clap doctor            # from a clone: .venv/bin/wake-clap doctor
wake-clap doctor --quiet    # without recording or playing sound
```

## It doesn't react to claps

- `wake-clap status`: is the listener running? If not, `wake-clap start`.
- Paused from the tray menu? `wake-clap status` says so; untick Pause.
- `wake-clap calibrate` (stop the service first) prints mic levels as you
  clap. If claps peak below 0.08, lower `min-peak` in the config file; if the
  room is noisy, `ratio` matters more. See [setup: tuning](setup.md#tuning).
- Wrong microphone: `wake-clap run --list-devices`, then set `device`.

## It triggers by itself

Raise `min-peak` or `ratio` (claps) or `wake-threshold` (wake word). Each
trigger is in the log ("double clap", "wake word (score 0.83)"). The recorded
clip tests show how changes play out: [development](development.md).

## Claude opens but never starts listening

- The folder Claude opens in must be trusted by Claude Code: open `claude`
  there once by hand and answer "Yes, I trust this folder".
- Claude's voice dictation needs a claude.ai login (`claude auth status`).
  Not signed in that way? Use `stt = "local"`: see [features](features.md#local-speech-to-text---stt-local).
- "Claude didn't start" after 45 s: look at the terminal window for errors.

## It stops listening mid-sentence, or never sends

`silence` is how long a pause ends what you're saying (default 1.5 s).
`speech-level` is what counts as talking; `0` means 3x the room's noise.

## No music, or the wrong music

The song comes from the first source that works: a local file, the Spotify
app, YouTube (needs `mpv`), then a browser tab. YouTube sometimes refuses the
stream (HTTP 403): `wake-clap download-music` keeps a local copy. The doctor
shows YouTube errors from `music.log`.

## No tray icon

Stock GNOME has no tray: install the "AppIndicator and KStatusNotifierItem
Support" extension. Everything else works without it.

## Logs

- Linux: `journalctl --user -u wake-clap -f`
- macOS: `~/Library/Logs/wake-clap.log`
- Windows: `%TEMP%\wake-clap\wake-clap.log`

Still stuck? [Open an issue](https://github.com/VedulaAbhishek10/wake_clap/issues/new/choose)
with the doctor's output and the last lines of the log.
