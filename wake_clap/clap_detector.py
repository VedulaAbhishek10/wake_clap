#!/usr/bin/env python3
"""Double-clap detector.

Reads mono 16-bit audio from the microphone (PipeWire's `pw-record` on
Linux, PortAudio via `sounddevice` on macOS and Windows), looks for two sharp
transients ("claps") in quick succession, and opens Claude when it hears them.

Usage:
    clap_detector.py                       # open Claude (wake_claude.py)
    clap_detector.py --calibrate           # print levels so you can tune thresholds
    clap_detector.py --action "notify-send clap"
"""

import argparse
import json
import os
import queue
import shlex
import shutil
import subprocess
import sys
import threading
import time
from collections import deque

import numpy as np

if __package__ in (None, ""):     # run as a file: make the package importable
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from wake_clap import entrance
from wake_clap.common import (EVENTS, FRESH_NEXT, IS_LINUX, IS_WIN, LAST_ANSWER, RUN,
                    chime, kill, log, log_to_file_if_no_console, notify, play_file,
                    script, session_alive, spawn, type_keys)

RATE = 16000     # pw-record; with sounddevice, the device's own rate is used
FRAME_MS = 10    # analysis frame


def build_parser():
    p = argparse.ArgumentParser(
        description="Listen for a double clap (or the wake word) and talk to Claude. "
                    "Every option can also be set in the config file (wake-clap config).")
    p.add_argument("--action", default=None,
                   help="command to run on a double clap (default: open Claude "
                        "with wake_claude.py)")
    p.add_argument("--ratio", type=float, default=8.0,
                   help="clap must be this many times louder than background")
    p.add_argument("--min-peak", type=float, default=0.08,
                   help="absolute minimum peak (0..1) for a clap")
    p.add_argument("--min-gap", type=float, default=0.12,
                   help="min seconds between the two claps")
    p.add_argument("--max-gap", type=float, default=0.80,
                   help="max seconds between the two claps")
    p.add_argument("--cooldown", type=float, default=3.0,
                   help="seconds to ignore claps after triggering")
    p.add_argument("--device", default=None,
                   help="microphone: a PipeWire source on Linux (pw-record "
                        "--list-targets), else a number or name from --list-devices")
    p.add_argument("--list-devices", action="store_true",
                   help="list microphones (macOS/Windows: sounddevice) and exit")
    p.add_argument("--calibrate", action="store_true",
                   help="print levels instead of triggering")
    p.add_argument("--silence", type=float, default=1.5,
                   help="auto-send after this many seconds of silence (0 = off)")
    p.add_argument("--no-speak", dest="speak", action="store_false",
                   help="don't read Claude's answers aloud")
    p.add_argument("--progress", choices=("speech", "tick", "off"), default="speech",
                   help="while Claude works: say what it's doing now and then "
                        "(default), a soft tick, or nothing")
    p.add_argument("--wake", choices=("clap", "word", "both"), default="clap",
                   help="what starts a conversation: a double clap (default), the "
                        "wake word, or either (wakeword.py: needs openwakeword)")
    p.add_argument("--wake-word", default="hey_jarvis",
                   help="openWakeWord model name or .onnx path (default hey_jarvis)")
    p.add_argument("--wake-threshold", type=float, default=0.5,
                   help="wake word score (0..1) needed; raise it if it triggers by itself")
    p.add_argument("--stt", choices=("claude", "local"), default="claude",
                   help="who turns speech into text: Claude Code's voice mode "
                        "(default; needs a claude.ai login) or a local Whisper "
                        "model (stt.py: offline, any login, other languages)")
    p.add_argument("--whisper-model", default="base.en",
                   help="local model for --stt local (base.en, small.en, or "
                        "base/small for other languages)")
    p.add_argument("--whisper-device", default="cpu",
                   help="where --stt local runs Whisper: cpu (default), cuda, auto")
    p.add_argument("--language", default=None,
                   help="language for --stt local, e.g. en, de (default: detect)")
    p.add_argument("--interrupt", action="store_true",
                   help="talking while Claude speaks stops it (use headphones or an "
                        "echo-cancelled mic, or it hears itself)")
    p.add_argument("--no-tray", dest="tray", action="store_false",
                   help="don't show the tray / menu bar icon")
    p.add_argument("--speech-level", type=float, default=0.0,
                   help="RMS level (0..1) that counts as talking; 0 = auto "
                        "(3x the room's background noise)")
    entrance.add_args(p)
    return p


# Command-line-only options, not settings.
NOT_SETTINGS = {"help", "list_devices", "calibrate"}
# Settings used elsewhere (wake_claude.py), not options here.
OTHER_SETTINGS = {"folder", "voice"}


def parse_args(argv=None, cfg=None):
    """Options: built-in defaults, then the config file, then the command line."""
    p = build_parser()
    if cfg is None:
        from wake_clap import config
        cfg = config.load()
    p.set_defaults(**config_defaults(p, cfg))
    return p.parse_args(argv)


def config_defaults(parser, cfg):
    """The config file's top-level settings, checked against the options."""
    actions = {a.dest: a for a in parser._actions if a.dest not in NOT_SETTINGS}
    out = {}
    for key, value in cfg.items():
        if isinstance(value, dict):
            continue                              # tables: [projects], ...
        dest = key.replace("-", "_")
        if dest in OTHER_SETTINGS:
            continue
        a = actions.get(dest)
        if value == "":
            value = None                          # "" in the file: not set
        if a is None:
            log(f"config: unknown setting '{key}' (see wake-clap run --help)")
            continue
        if isinstance(a, (argparse._StoreTrueAction, argparse._StoreFalseAction)):
            if not isinstance(value, bool):
                log(f"config: '{key}' should be true or false")
                continue
        elif value is None:
            pass
        elif a.type is not None and not isinstance(value, bool):
            try:
                value = a.type(value)
            except (TypeError, ValueError):
                log(f"config: '{key}' should be a {a.type.__name__}")
                continue
        elif value is not None and not isinstance(value, str):
            value = str(value)
        if a.choices and value not in a.choices:
            log(f"config: '{key}' must be one of {', '.join(map(str, a.choices))}")
            continue
        out[dest] = value
    return out


def config_template():
    """A config file with every setting commented out, from the options."""
    lines = ["# Wake Clap settings. Uncomment and change what you need, then restart:",
             "#   wake-clap stop && wake-clap start",
             "# The command line overrides these (wake-clap run --help).", ""]
    for a in build_parser()._actions:
        if a.dest in NOT_SETTINGS or a.help is None:
            continue
        key = a.dest.replace("_", "-")
        text = " ".join(a.help.split())
        if isinstance(a, argparse._StoreFalseAction):
            value, text = "true", f"false: {text}"
        elif isinstance(a, argparse._StoreTrueAction):
            value, text = "false", f"true: {text}"
        elif a.default is None:
            value = '""'
        elif isinstance(a.default, str):
            value = f'"{a.default}"'
        else:
            value = repr(a.default)
        lines.append(f"# {text}")
        lines.append(f"# {key} = {value}")
        lines.append("")
    lines += ["# Folder Claude opens in (default: your home):", '# folder = "~/code"', "",
              "# Voice answers are read in: a name from `wake-clap voices`, or a .onnx path:",
              '# voice = "en_GB-alan-medium"', "",
              "# Say \"open the <name> project\" to switch:", "[projects]",
              '# "wake clap" = "~/code/wake_clap"', ""]
    return "\n".join(lines)


PROGRESS = os.path.join(RUN, "progress.txt")   # written by voice_hooks.py
TICK = os.path.join(RUN, "tick.wav")
SWITCH_TO = os.path.join(RUN, "switch-to")     # voice_hooks.py: "name\nfolder"
STATE = os.path.join(RUN, "state.json")       # what the voice loop is doing (tray.py)
PAUSED = os.path.join(RUN, "paused")          # tray "Pause": ignore claps until removed


def write_state(state, paused=False):
    """Atomically record the voice loop's state for tray.py and doctor."""
    try:
        os.makedirs(RUN, exist_ok=True)
        tmp = f"{STATE}.{os.getpid()}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"state": state, "paused": paused, "pid": os.getpid(),
                       "since": time.time()}, f)
        os.replace(tmp, STATE)
    except OSError:
        pass


def is_paused():
    return os.path.exists(PAUSED)


def make_tick(path=TICK, rate=22050):
    """A soft, short click for --progress tick."""
    t = np.arange(int(0.025 * rate)) / rate
    x = 0.12 * np.sin(2 * np.pi * 1800 * t) * np.exp(-t / 0.004)
    import wave
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes((x * 32767).astype(np.int16).tobytes())
    return path


def read_progress():
    try:
        with open(PROGRESS, encoding="utf-8") as f:
            return f.read().strip()[:80]
    except OSError:
        return ""


def start_speaking(*args):
    """Read text aloud (speak.py, Piper). Returns the process, or None."""
    return spawn([*script("speak"), *args])


def take_events():
    """Return and clear the events Claude's hooks (voice_hooks.py) wrote."""
    try:
        names = os.listdir(EVENTS)
    except FileNotFoundError:
        return []
    found = []
    for n in names:
        try:
            os.remove(os.path.join(EVENTS, n))
            found.append(n)
        except FileNotFoundError:
            pass
    return found


class VoiceDriver:
    """Runs the hands-free conversation loop.

        starting  --ready-->  listen  (press Space: dictation starts)
        listen    --you talk, then silence-->  press Space (stop); Claude sends,
                  or we press Enter for short answers
        working   --Claude's turn ends (Stop hook)-->  speaking (reads the answer)
        speaking  --done (or you clap to cut it short)-->  chime, listen again
        anything  --"bye" / "see you later" / Esc / a minute of silence /
                    Claude closed-->  off

    Claude's hooks tell us when it's ready, when a prompt went in and when its
    turn is over, so keys are only pressed at the right moments.
    """

    POLL = 0.2           # how often to check for hook events
    SETTLE = 1.5         # wait after "ready" for the prompt box to appear
    CHIME_GAP = 0.7      # wait after the chime before recording
    DEAF = 0.3           # ignore sound right after recording starts
    MIN_SPEECH = 0.3     # seconds of talking needed before silence counts
    NO_SPEECH = 55.0     # Claude stops recording by itself after 60 s of silence
    START_TIMEOUT = 45.0 # give up if Claude doesn't start
    SWITCH_TIMEOUT = 15.0  # project switch: wait this long for Claude to close
    MAX_RECORDING = 90.0 # --stt local: stop recording after this long anyway
    ENTER_AFTER = 2.5    # press Enter if Claude hasn't sent it by itself
    CUE_AFTER = 8.0      # progress: nothing for quick answers
    CUE_GAP = 25.0       # progress: at most one spoken cue this often
    CUE_REPEAT = 60.0    # ... and the same words again only after this long
    CUE_FRESH = 10.0     # don't say what Claude was doing a while ago
    TICK_AFTER = 3.0     # progress tick: start after this long
    BARGE_GRACE = 0.6    # --interrupt: ignore the start of each answer
    BARGE_SPEECH = 0.4   # ... then this much talking stops Claude's voice
    TICK_EVERY = 2.0

    def __init__(self, args):
        self.a = args
        self.state = "off"
        self.next_poll = 0.0
        self.listen_at = 0.0
        self.deadline = 0.0
        self.speech = 0.0
        self.rec_start = 0.0
        self.last_voice = 0.0
        self.floor = 0.001       # learned background level
        self.voice_proc = None   # text-to-speech process
        self.clear_enter_at = None
        self.entrance = entrance.from_args(args)
        self.work_start = 0.0
        self.cue = None          # (words, time) of the latest progress report
        self.last_cue = (None, -1e9)
        self.next_tick = 0.0
        self.paused = False
        self.speak_start = 0.0
        self.barge = 0.0         # seconds of your voice while Claude speaks
        # --stt local: we record and transcribe ourselves.
        self.local = getattr(args, "stt", "claude") == "local"
        self.audio = []          # frames of the current recording
        self.rate = None
        self.transcriber = None
        self.vad = None
        self.heard = None        # (text,) when transcription finished, or an error
        self.switch_to = None    # (name, folder) while switching projects
        self.briefing = None     # {"text", "done"} on the first clap of the day
        if self.local:
            self._setup_local()

    def _setup_local(self):
        from wake_clap import stt
        if not stt.available():
            log("--stt local needs faster-whisper: pip install faster-whisper; "
                "using Claude's voice mode")
            self.local = False
            return
        self.transcriber = stt.Transcriber(self.a.whisper_model, self.a.language,
                                           self.a.whisper_device).start_loading()
        self.vad = stt.SpeechDetector()
        if not self.vad.ok:
            log("Silero VAD not available: using loudness to tell when you stop")

    @property
    def recording(self):
        return self.state == "recording"

    def _is_voice(self, rms):
        if rms < self.floor * 2:
            self.floor = 0.998 * self.floor + 0.002 * rms
        self.floor = min(max(self.floor, 0.0003), 0.02)
        level = self.a.speech_level or max(self.floor * 3, 0.0015)
        return rms >= level

    def _set(self, state, why=""):
        if state != self.state:
            log(f"{self.state} -> {state}" + (f" ({why})" if why else ""))
            write_state(state, self.paused)
        self.state = state

    def _check_pause(self):
        """The tray's Pause: stop any conversation and ignore claps."""
        paused = is_paused()
        if paused == self.paused:
            return
        self.paused = paused
        if paused:
            self._hush()
            self.entrance.stop()
            self.clear_enter_at = None
            self._set("off", "paused")
        log("paused: claps ignored" if paused else "resumed: listening for claps")
        write_state(self.state, paused)

    def _listen_soon(self, now, delay, with_chime=True):
        if with_chime:
            chime()
        self.listen_at = now + delay
        self._set("listen")

    def _hush(self):
        kill(self.voice_proc)
        self.voice_proc = None

    def _stop_all(self, why):
        self._hush()
        self.entrance.stop()
        self.clear_enter_at = None
        self._set("off", why)
        notify("Voice off", "Claude was closed. Clap twice to start it again.")

    def on_clap(self, now):
        """Double clap: start listening, opening Claude first if needed.
        While Claude is talking, a double clap cuts it short."""
        if self.recording or self.state == "starting" or self.entrance.busy(now):
            return       # dictating, or Claude is opening (the music has drums)
        if self.paused:
            return
        self._hush()
        if session_alive():
            take_events()
            if os.path.exists(FRESH_NEXT):
                # The last chat ended with goodbye: start a new conversation.
                os.remove(FRESH_NEXT)
                type_keys(b"\x15/clear")
                self.clear_enter_at = now + 0.5   # let the command menu settle
                self.deadline = now + self.START_TIMEOUT
                self._set("starting", "new conversation")
                return
            self._listen_soon(now, self.CHIME_GAP)
            return
        take_events()
        self._launch()
        if self.a.music or self.a.greeting:
            self.entrance.start()
        self._prepare_briefing(now)
        self.deadline = now + self.START_TIMEOUT
        self._set("starting", "opening Claude")

    BRIEFING_WAIT = 6.0  # longest to wait for the briefing (network) before listening

    def _prepare_briefing(self, now):
        """First clap of the day: put the morning briefing together while
        Claude opens (calendar and weather can take a moment)."""
        from wake_clap import briefing, config
        cfg = config.load().get("briefing")
        if not cfg or not self.a.speak or not briefing.due():
            return
        self.briefing = {"text": None, "done": False, "until": now + self.START_TIMEOUT}

        def work(state=self.briefing):
            try:
                state["text"] = briefing.build(cfg)
            except Exception as e:                 # noqa: BLE001 - never block the voice loop
                log(f"briefing failed: {e}")
            state["done"] = True

        threading.Thread(target=work, daemon=True).start()

    def _briefing_now(self, now):
        """Speak the briefing if it's ready. True while it holds up listening."""
        b = self.briefing
        if b is None:
            return False
        if not b["done"] and now < self.listen_at + self.BRIEFING_WAIT:
            return True                            # still fetching: wait a little
        self.briefing = None
        if not b["text"]:
            return False
        from wake_clap import briefing
        briefing.mark_done()
        log("morning briefing")
        self.voice_proc = start_speaking("-t", b["text"])
        self.speak_start, self.barge = now, 0.0
        self._set("speaking", "morning briefing")
        return True

    def _launch(self, folder=None):
        if self.a.action:
            spawn(shlex.split(self.a.action, posix=not IS_WIN))
            return
        env = {**os.environ, "WAKE_CLAP_STT": "local" if self.local else "claude"}
        if folder:
            env["WAKE_CLAP_DIR"] = folder
        spawn(script("wake_claude"), env=env)

    def feed(self, rms, now, frame=None):
        voice = self._is_voice(rms)
        if self.state == "recording" and self.local and frame is not None:
            self.rate = self.rate or len(frame) * 1000 // FRAME_MS
            self.audio.append(frame)
            heard = self.vad.feed(frame, self.rate)
            if heard is not None:
                voice = heard

        if now >= self.next_poll:
            self.next_poll = now + self.POLL
            self._check_pause()
            for ev in take_events():
                self._on_event(ev, now)
            if self.state == "switching":
                self._switching(now)
                return
            # Claude closed (window shut, /exit, Ctrl+C): stop talking and listening.
            if self.state not in ("off", "starting") and not session_alive():
                self._stop_all("Claude was closed")
                return

        if self.clear_enter_at is not None and now >= self.clear_enter_at:
            type_keys(b"\r")
            self.clear_enter_at = None

        if self.state == "starting" and now >= self.deadline:
            self.entrance.stop()
            self._set("off", "Claude didn't start")
            notify("Claude didn't start", "Check the terminal window.")

        elif self.state == "listen" and now >= self.listen_at and not self.entrance.stopped:
            # Opening entrance: wait for the music and greeting, then stop the
            # music before the mic listens.
            if self.entrance.busy(now):
                return
            self.entrance.stop()
            if not self._briefing_now(now):
                self._listen_soon(now, self.CHIME_GAP)

        elif self.state == "listen" and now >= self.listen_at and self.briefing is not None:
            self._briefing_now(now)                # no entrance: briefing first

        elif self.state == "listen" and now >= self.listen_at:
            if self.local:
                if not type_keys(b""):
                    self._set("off", "Claude isn't running")
                    return
                self.audio = []
                self.vad.reset()
            # Clear anything half-typed first: dictation only starts on an empty prompt.
            elif not type_keys(b"\x15") or not type_keys(b" "):
                self._set("off", "Claude isn't running")
                return
            self.speech, self.rec_start, self.last_voice = 0.0, now, now
            self._set("recording")

        elif self.state == "transcribing":
            if self.heard is not None:
                self._type_heard(now)

        elif self.state == "working":
            self._progress(now)

        elif self.state == "speaking":
            if self.voice_proc is None or self.voice_proc.poll() is not None:
                self.voice_proc = None
                self._listen_soon(now, self.CHIME_GAP)
            elif self.a.interrupt and self._barged_in(voice, now):
                log("you talked over the answer: stopping it")
                self._hush()
                self._listen_soon(now, self.CHIME_GAP)

        elif self.state == "sending":
            # Claude auto-submits 3+ words; shorter answers ("option 3") need Enter.
            if not self.entered and now >= self.enter_at:
                type_keys(b"\r")
                self.entered, self.enter_at = True, now + 3.0
            elif self.entered and now >= self.enter_at:
                self._listen_soon(now, self.CHIME_GAP)   # nothing was heard; listen again

        elif self.state == "recording":
            if now - self.rec_start < self.DEAF:
                return
            if voice:
                self.speech += FRAME_MS / 1000
                self.last_voice = now
            elif self.speech >= self.MIN_SPEECH:
                if self.a.silence > 0 and now - self.last_voice >= self.a.silence:
                    self._end_recording(now)
            elif now - self.rec_start >= self.NO_SPEECH:
                self._set("off", "no speech; clap twice to talk again")
                notify("Voice paused", "Clap twice to talk again.")
            if self.state == "recording" and self.local and \
                    now - self.rec_start >= self.MAX_RECORDING:
                self._end_recording(now)

    def _end_recording(self, now):
        if not self.local:
            type_keys(b" ")                      # stop Claude's dictation; it sends
            self.enter_at, self.entered = now + self.ENTER_AFTER, False
            self._set("sending", "you stopped talking")
            return
        audio, rate = np.concatenate(self.audio) if self.audio else np.zeros(0, np.int16), \
            self.rate or 16000
        self.audio, self.heard = [], None

        def work():
            try:
                self.heard = (self.transcriber.transcribe(audio, rate),)
            except Exception as e:               # noqa: BLE001 - reported, then listen again
                self.heard = e

        threading.Thread(target=work, daemon=True).start()
        self._set("transcribing", "you stopped talking")

    def _type_heard(self, now):
        heard, self.heard = self.heard, None
        if isinstance(heard, Exception):
            log(f"transcription failed: {heard}")
            notify("Couldn't transcribe", str(heard)[:120])
            self._listen_soon(now, self.CHIME_GAP)
            return
        text = heard[0]
        if not text:
            log("heard nothing to send")
            self._listen_soon(now, self.CHIME_GAP)
            return
        log(f"heard {len(text.split())} words")     # not the words: logs are kept
        if not type_keys(b"\x15" + text.encode("utf-8")):
            self._set("off", "Claude isn't running")
            return
        # Enter separately, a moment later, so it isn't taken as part of a paste.
        self.enter_at, self.entered = now + 0.3, False
        self._set("sending", "typed what you said")

    def on_pattern(self, n, action):
        """A clap pattern (e.g. three claps): music control, Pause, or a command."""
        if self.recording:
            return
        log(f"{n} claps: {action}")
        from wake_clap import media
        if action in media.ACTIONS:
            media.control(action)
        elif action == "pause":
            from wake_clap import tray
            tray.set_paused(not is_paused())
        else:
            spawn(shlex.split(action, posix=not IS_WIN))

    def _barged_in(self, voice, now):
        """You've been talking for a moment while Claude speaks. Short sounds
        (a cough, a word to someone else) fade out of the count."""
        if now - self.speak_start < self.BARGE_GRACE:
            self.barge = 0.0
            return False
        step = FRAME_MS / 1000
        self.barge = self.barge + step if voice else max(0.0, self.barge - step / 2)
        return self.barge >= self.BARGE_SPEECH

    def _progress(self, now):
        """Let you know Claude is still busy (--progress), without chatter."""
        mode = getattr(self.a, "progress", "off")
        if mode == "tick":
            if now - self.work_start >= self.TICK_AFTER and now >= self.next_tick:
                self.next_tick = now + self.TICK_EVERY
                if not os.path.exists(TICK):
                    make_tick()
                play_file(TICK)
            return
        if mode != "speech" or not self.cue or not self.a.speak:
            return
        words, at = self.cue
        if now - at > self.CUE_FRESH:
            self.cue = None
            return
        last_words, last_at = self.last_cue
        if (now - self.work_start < self.CUE_AFTER or now - last_at < self.CUE_GAP
                or (words == last_words and now - last_at < self.CUE_REPEAT)
                or (self.voice_proc is not None and self.voice_proc.poll() is None)):
            return
        self.voice_proc = start_speaking("-t", words)
        self.last_cue, self.cue = (words, now), None

    def _start_switch(self, now):
        try:
            with open(SWITCH_TO, encoding="utf-8") as f:
                name, folder = f.read().split("\n", 1)
        except (OSError, ValueError):
            return
        self._hush()
        self.entrance.stop()
        if self.a.speak:
            self.voice_proc = start_speaking("-t", f"Opening {name}.")
        type_keys(b"\x15/exit\r")       # close this Claude; its window closes too
        self.switch_to, self.deadline = (name, folder.strip()), now + self.SWITCH_TIMEOUT
        self._set("switching", f"to {name}")

    def _switching(self, now):
        """Wait for the old Claude to close, then open one in the new folder."""
        if session_alive() and now < self.deadline:
            return
        name, folder = self.switch_to
        self.switch_to = None
        self._launch(folder)
        self.deadline = now + self.START_TIMEOUT
        self._set("starting", f"opening Claude in {folder}")

    def _on_event(self, ev, now):
        if ev == "ready" and self.state == "starting":
            self._listen_soon(now, self.SETTLE, with_chime=False)
        elif ev == "submitted" and self.state in ("listen", "recording", "sending", "speaking"):
            self._hush()
            self.work_start, self.cue = now, None
            self.next_tick = now + self.TICK_AFTER
            self._set("working", "prompt sent")
        elif ev == "progress" and self.state == "working":
            words = read_progress()
            if words:
                self.cue = (words, now)
        elif ev == "turn-done" and self.state == "working":
            self._hush()                  # a progress cue still talking
            self.voice_proc = start_speaking(LAST_ANSWER) if self.a.speak else None
            if self.voice_proc:
                self.speak_start, self.barge = now, 0.0
                self._set("speaking")
            else:
                self._listen_soon(now, self.CHIME_GAP)
        elif ev == "switch" and self.state not in ("off", "switching"):
            self._start_switch(now)
        elif ev == "bye":
            self._hush()
            self.entrance.stop()
            if self.a.speak:
                start_speaking("-t", "Goodbye. Clap twice when you need me.")
            self._set("off", "chat ended")
            notify("Voice chat ended", "Mic is off for Claude. Clap twice to talk again.")
        elif ev == "ended" and self.state not in ("off", "switching"):
            self._stop_all("Claude was closed")
        elif ev == "sleep":
            self._hush()
            self.entrance.stop()
            self._set("off", "voice paused")
            notify("Voice paused", "Clap twice to talk again.")


def frames_pipewire(device):
    """10 ms frames of int16 audio from pw-record, until the stream ends."""
    cmd = ["pw-record", "--rate", str(RATE), "--channels", "1",
           "--format", "s16", "--latency", f"{FRAME_MS}ms"]
    if device:
        cmd += ["--target", device]
    cmd.append("-")
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            bufsize=0)
    nbytes = RATE * FRAME_MS // 1000 * 2
    try:
        while True:
            buf = b""
            while len(buf) < nbytes:
                chunk = proc.stdout.read(nbytes - len(buf))
                if not chunk:
                    return
                buf += chunk
            yield np.frombuffer(buf, dtype=np.int16)
    finally:
        proc.terminate()


def _sd_device(device):
    if device is None:
        return None
    return int(device) if str(device).isdigit() else device


def frames_portaudio(device):
    """10 ms frames of int16 audio through PortAudio (sounddevice)."""
    import sounddevice as sd
    dev = _sd_device(device)
    rate = int(sd.query_devices(dev, "input")["default_samplerate"])
    q = queue.Queue(maxsize=500)

    def callback(indata, frames, time_info, status):
        try:
            q.put_nowait(indata[:, 0].copy())
        except queue.Full:
            pass

    with sd.InputStream(samplerate=rate, blocksize=rate * FRAME_MS // 1000,
                        channels=1, dtype="int16", device=dev, callback=callback):
        while True:
            try:
                yield q.get(timeout=5)
            except queue.Empty:
                return            # stream stalled: reopen it


def audio_frames(device):
    if IS_LINUX and shutil.which("pw-record"):
        return frames_pipewire(device)
    return frames_portaudio(device)


def list_devices():
    if IS_LINUX and shutil.which("pw-record"):
        subprocess.run(["pw-record", "--list-targets"])
        return
    import sounddevice as sd
    for i, d in enumerate(sd.query_devices()):
        if d["max_input_channels"] > 0:
            mark = " (default)" if i == sd.default.device[0] else ""
            print(f"[{i}] {d['name']}{mark}")


class ClapDetector:
    """A clap is a sudden peak far above the background that dies away fast.

    Speech and music rise slowly and stay loud; a clap jumps up within one
    frame and is mostly gone ~60 ms later. Checking both the attack and the
    decay is what keeps talking, typing and music from triggering it.

    feed() returns how many claps were heard in a row (0 for nothing). With
    no clap patterns, a double clap counts at once (2). With patterns (e.g.
    three claps to pause music), a burst counts once no clap has followed it
    for max_gap: 2, 3, ... up to the longest pattern; longer is applause.
    """

    def __init__(self, args, patterns=()):
        self.a = args
        self.patterns = set(patterns)
        self.burst = 0               # claps in the current burst (pattern mode)
        self.burst_last = 0.0
        self.noise = 0.01            # running background RMS
        self.prev_rms = 0.0
        self.pending = None          # (time, peak_rms) of a candidate clap
        self.claps = deque(maxlen=4)
        self.last_trigger = 0.0
        self.refractory_until = 0.0

    def feed(self, samples, now):
        """Process one frame. Returns the clap count when one completes, else 0."""
        x = samples.astype(np.float32) / 32768.0
        rms = float(np.sqrt(np.mean(x * x)) + 1e-9)
        peak = float(np.max(np.abs(x)))
        fired = 0

        # Confirm a pending candidate once ~60 ms have passed: it must have decayed.
        if self.pending and now - self.pending[0] >= 0.06:
            t0, r0 = self.pending
            self.pending = None
            if rms < r0 * 0.35:
                fired = self._on_clap(t0)

        is_onset = (
            now >= self.refractory_until
            and peak >= self.a.min_peak
            and rms > self.noise * self.a.ratio
            and rms > self.prev_rms * 3.0     # sharp attack
        )
        if is_onset and not self.pending:
            self.pending = (now, rms)
            self.refractory_until = now + 0.08

        # Track background level only from quiet-ish frames.
        if rms < self.noise * 3:
            self.noise = 0.995 * self.noise + 0.005 * rms
        self.noise = max(self.noise, 0.002)
        self.prev_rms = rms
        if self.patterns and not fired and self.burst and \
                now - self.burst_last > self.a.max_gap and not self.pending:
            fired = self._burst_over()
        return fired

    def _burst_over(self):
        n, self.burst = self.burst, 0
        if n < 2 or n > max(self.patterns | {2}) or \
                self.burst_last - self.last_trigger < self.a.cooldown:
            return 0
        if n != 2 and n not in self.patterns:
            return 0
        self.last_trigger = self.burst_last
        return n

    def _on_clap(self, t):
        if self.patterns:
            gap = t - self.burst_last
            if self.burst and gap < self.a.min_gap:
                return 0                           # an echo of the last clap
            self.burst = self.burst + 1 if self.burst and gap <= self.a.max_gap else 1
            self.burst_last = t
            return 0
        self.claps.append(t)
        if t - self.last_trigger < self.a.cooldown:
            return 0
        if len(self.claps) >= 2:
            gap = self.claps[-1] - self.claps[-2]
            # Exactly two: ignore if a third clap came right before (applause).
            third_ok = len(self.claps) < 3 or self.claps[-2] - self.claps[-3] > self.a.max_gap
            if self.a.min_gap <= gap <= self.a.max_gap and third_ok:
                self.last_trigger = t
                self.claps.clear()
                return 2
        return 0


def load_wake_word(args):
    """The wake word detector, or None (clap only, or openWakeWord missing)."""
    if args.wake == "clap":
        return None
    from wake_clap import wakeword
    if not wakeword.available():
        log("--wake needs openwakeword (see wakeword.py --help); using claps only")
        args.wake = "clap"
        return None
    try:
        return wakeword.WakeWord(args.wake_word, args.wake_threshold)
    except Exception as e:              # noqa: BLE001 - no model, no network, ...
        log(f"wake word unavailable ({e}); using claps only")
        args.wake = "clap"
        return None


def main(argv=None):
    log_to_file_if_no_console()
    args = parse_args(argv)
    if args.list_devices:
        list_devices()
        return
    from wake_clap import config
    patterns = config.clap_patterns()
    det = ClapDetector(args, patterns)
    ww = load_wake_word(args)
    sender = None if args.calibrate else VoiceDriver(args)
    if sender:
        sender.paused = is_paused()
        write_state("off", sender.paused)
        if args.tray:
            spawn([*script("tray"), "--pid", str(os.getpid())])
    while True:
        print({"clap": "listening for double claps...",
               "word": f"listening for the wake word ({args.wake_word})...",
               "both": f"listening for double claps and the wake word ({args.wake_word})..."}
              [args.wake], flush=True)
        n = 0
        try:
            for frame in audio_frames(args.device):
                now = time.monotonic()
                x = frame.astype(np.float32) / 32768.0
                rms = float(np.sqrt(np.mean(x * x)))
                if args.calibrate:
                    peak = float(np.max(np.abs(x)))
                    n += 1
                    if peak >= args.min_peak or n % 50 == 0:
                        print(f"rms={rms:.4f} peak={peak:.3f} noise={det.noise:.4f}"
                              f" ratio={rms / det.noise:5.1f}", flush=True)
                claps = det.feed(frame, now) if args.wake != "word" else 0
                fired = claps == 2
                if claps > 2:
                    if args.calibrate:
                        print(f">>> {claps} CLAPS", flush=True)
                    elif sender:
                        sender.on_pattern(claps, patterns[claps])
                said = ww is not None and ww.feed(frame, len(frame) * 1000 // FRAME_MS, now)
                if said:
                    log(f"wake word (score {ww.last_score:.2f})")
                fired = fired or said
                if sender:
                    sender.feed(rms, now, frame)
                    if sender.recording:
                        fired = False    # don't re-trigger while you're dictating
                if fired:
                    if args.calibrate:
                        print(">>> WAKE WORD" if said else ">>> DOUBLE CLAP detected",
                              flush=True)
                    else:
                        if not said:
                            log("double clap")
                        sender.on_clap(now)
        except KeyboardInterrupt:
            if sender:
                sender.entrance.stop()
            sys.exit(0)
        except Exception as e:          # mic unplugged, PortAudio error, ...
            print(f"audio error: {e}", file=sys.stderr, flush=True)
        print("audio stream ended, restarting in 2s", file=sys.stderr, flush=True)
        time.sleep(2)


if __name__ == "__main__":
    main()
