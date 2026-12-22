# Wake Clap roadmap

The goal: a polished, public, open-source project. Clap (or say a wake word)
and talk to Claude Code hands-free, on Linux, macOS and Windows, reliably
enough that people use it every day.

We take this one phase at a time. Each item lists **why** it matters and
**done when**, so we know when to move on. Tick items off as they land.

## Where we are (December 2026)

- [x] Double clap opens Claude Code; hands-free voice loop (dictate → Claude
      works → answer read aloud → listen again)
- [x] Goodbye phrases end the chat; the next clap starts a fresh conversation
- [x] Permission prompts and multiple-choice questions answered by voice
- [x] Entrance: "Back In Black" (local file → Spotify → YouTube → browser)
      plus "Welcome back sir. Initializing all systems."
- [x] Linux: working and used daily (systemd service)
- [ ] macOS and Windows: code written, **never run on a real machine**

Known weak spots:

- Clap detection settings were tuned by ear; it occasionally triggers on its
  own and we can't yet say how often.
- Dictation drives Claude Code's own voice mode by faking Space/Enter key
  presses through the relay. It's the most fragile part and needs a claude.ai
  login.
- Long answers are cut off after ~1200 characters ("the rest is on screen").
- No way to tell what state it's in (listening? thinking?) without the log.
- YouTube streaming fails intermittently (HTTP 403).

---

## Phase 1: Trustworthy

Nothing else matters if it misfires or breaks silently.

### 1.1 Recorded-audio test suite
- **Status:** harness, recorder and tests built; **waiting on the recordings**
  (`tests/record_clips.py`) to measure the real detection rate.
- **Why:** turns clap tuning from guesswork into numbers; catches regressions
  when the detector changes.
- **What:** a `tests/audio/` folder of short labelled WAV clips: single and
  double claps (near, far, soft, loud), applause, speech, typing, music, door
  slam, dropped object, cough. A test feeds each clip through
  `ClapDetector` and checks triggers against labels.
- **Done when:** `pytest` reports detection rate and false triggers; zero
  false triggers on the non-clap clips; ≥95% of double claps detected.

### 1.2 Unit tests for everything else ✅
- **Why:** the voice loop, hooks and goodbye matching are pure logic and easy
  to break.
- **What:** tests for `VoiceDriver` state changes (fake clock, fake events),
  `voice_hooks.py` (goodbye phrases, yes/no permission flow), `speak.py`'s
  markdown-to-speech cleanup, `wake_claude.py` settings generation.
- **Done when:** these run in under 10 seconds with no mic or speaker.

### 1.3 CI on all three platforms ✅ (badge in README; macOS 3.12 runner was queued out once)
- **Why:** macOS and Windows are untested; CI catches import errors and
  platform slips on every push.
- **What:** GitHub Actions on ubuntu, macos and windows: install, lint, run
  the tests from 1.1 and 1.2, run `--help` for every script.
- **Done when:** a green badge in the README for all three.

### 1.4 `doctor` command ✅
- **Why:** when something doesn't work, the user shouldn't have to read logs
  (we spent a while finding the YouTube 403).
- **What:** `wake-clap doctor` checks the mic (records 1 s, reports the level),
  the speaker (plays a tone), `claude` on PATH and signed in, Piper voice
  present, entrance song present, service running, last errors from the log.
- **Done when:** each check prints ✓ or ✗ with a one-line fix.

### 1.5 Real macOS and Windows runs
- **Status:** open: needs a real Mac and Windows PC. CI imports and tests pass on both.
- **Why:** "written but untested" isn't something to put forward publicly.
- **What:** run the installer and a full voice conversation on a real Mac and
  a real Windows PC; fix what breaks (expect: mic permissions on macOS,
  ConPTY relay and Spotify media keys on Windows).
- **Done when:** a full conversation works on both, and the README says so.

---

## Phase 2: Feels like JARVIS

The features you'd notice every single day.

### 2.1 Spoken summaries instead of truncation ✅
- **Why:** reading the first 1200 characters and stopping mid-thought is the
  worst part of using it by voice.
- **What:** the hooks ask Claude to end each reply with a short line meant to
  be heard (e.g. in a marked block); `speak.py` reads only that, falling back
  to today's behaviour if it's missing.
- **Done when:** long technical answers are summed up in 1–2 natural sentences.

### 2.2 Progress while Claude works ✅
- **Why:** a minute of silence while Claude edits files feels like it froze.
- **What:** `PreToolUse`/`PostToolUse` hooks give brief spoken cues ("Reading
  the code", "Running tests"), rate-limited so it's not chatty; or a soft
  ticking sound as an option.
- **Done when:** you always know it's working, without it being annoying.

### 2.3 Status indicator ✅ (code; not yet seen on a desktop with a tray)
- **Why:** you can't tell if it's listening unless you watch the log.
- **What:** a tray / menu bar icon with states: off, listening, recording,
  thinking, speaking. Menu: pause, open log, quit. (Linux: AppIndicator;
  macOS: menu bar; Windows: system tray.)
- **Done when:** the icon always matches the real state.

### 2.4 Interrupt by speaking ✅ (`--interrupt`; to try with headphones)
- **Why:** clapping to cut Claude off works, but talking is more natural.
- **What:** detect your voice while Claude is speaking and stop it. Needs
  echo cancellation (PipeWire's echo-cancel module on Linux) or headphones.
- **Done when:** you can talk over it with headphones; documented limits for
  speakers.

---

## Phase 3: Own the listening

The biggest technical step: stop depending on fake key presses.

### 3.1 Local speech-to-text ✅ (`stt = "local"`, opt-in until compared with Claude's dictation)
- **Why:** removes the most fragile part (driving Claude's dictation with
  Space/Enter), works offline, supports other languages, and works without a
  claude.ai login.
- **What:** transcribe with whisper.cpp or faster-whisper on the machine, then
  type the finished text into Claude through the relay. Our own end-of-speech
  detection (Silero VAD) instead of "1.5 s of silence".
- **Done when:** a full conversation works with Claude's voice mode off, at
  least as fast and accurate as today.

### 3.2 Wake word ✅ (code; the day-of-room-noise check is still to do)
- **Why:** claps are fun, but a wake word works across the room or with your
  hands full.
- **What:** openWakeWord (free, runs locally) with "Hey Jarvis" (or a custom
  word), alongside the clap. Configurable: clap, wake word, or both.
- **Done when:** low false triggers over a day of normal room noise.

### 3.3 Project switching by voice ✅
- **Why:** Claude always opens in your home folder.
- **What:** "open the wake clap project" / "switch to work" maps spoken names
  to folders in the config file.
- **Done when:** saying a project name opens Claude in that folder.

---

## Phase 4: Ready for the public

### 4.1 One-command install ✅ (package + `wake-clap`; PyPI, Homebrew, winget need a release)
- **What:** a proper Python package (`pipx install wake-clap`) with a
  `wake-clap` command (`start`, `stop`, `status`, `doctor`, `calibrate`,
  `download-music`); Homebrew formula (macOS); winget package (Windows).

### 4.2 Config file ✅
- **What:** `~/.config/wake-clap/config.toml` (or the platform equivalent)
  instead of long flags in service files. `wake-clap config` to edit.

### 4.3 Docs and presentation ✅ (demo GIF still to record; version tag at release)
- **What:** README with a demo GIF/video at the top, a quick start that fits
  on one screen, a troubleshooting page, and an architecture diagram.
- Contributing guide, issue templates, changelog, version tags.

### 4.4 Privacy and safety statement ✅ (docs/privacy.md)
- **What:** clearly state what runs locally (clap detection, speech, voice)
  and what goes to Anthropic (your prompts, via Claude Code); that the mic is
  only processed in memory; how voice permission approval works and its
  limits.

### 4.5 Licensing check ✅ (docs/licenses.md: default voice and wake word models are non-commercial)
- **What:** confirm the licences of everything we depend on (Piper is GPL-3.0,
  voices vary) and that we ship no copyrighted music (the entrance song stays
  user-supplied / downloaded locally, never in the repo).

---

## Phase 5: Just for fun ✅ (all four built; see docs/features.md)

- **Morning briefing** on the first clap of the day: meetings, weather, repos
  with uncommitted changes.
- **Clap patterns**: two claps for Claude, three to pause music, etc.
- **Entrance options**: pick the song, random pick, or a different song per
  time of day.
- **Voice choices**: several Piper voices, selectable in the config.

---

## How we work on this

- One item at a time, in order within a phase; a phase can start once the
  previous one's essentials are done.
- Each item is a branch and a pull request with tests.
- Update this file as items land or plans change.
