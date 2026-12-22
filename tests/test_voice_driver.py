"""VoiceDriver: the hands-free conversation loop, with a fake clock, fake key
presses, fake hook events and no microphone or speaker."""

import os
import time

import numpy as np
import pytest

from wake_clap import clap_detector
from wake_clap.clap_detector import VoiceDriver

FRAME = clap_detector.FRAME_MS / 1000
QUIET, LOUD = 0.0005, 0.05          # rms of silence / of talking


class FakeProc:
    def __init__(self):
        self.done = False

    def poll(self):
        return 0 if self.done else None


class FakeEntrance:
    def __init__(self, seconds=0.0):
        self.seconds = seconds
        self.started_at = None
        self.stopped = True

    def start(self):
        self.started_at = World.now
        self.stopped = False

    def busy(self, now):
        return not self.stopped and now < self.started_at + self.seconds

    def stop(self):
        self.stopped = True


class World:
    """Everything VoiceDriver touches outside itself, faked."""
    now = 1000.0

    def __init__(self, tmp_path, monkeypatch):
        World.now = 1000.0
        self.events = str(tmp_path / "events")
        self.fresh = str(tmp_path / "fresh-next")
        os.makedirs(self.events)
        self.alive = False           # is Claude (the relay) running?
        self.keys = []
        self.spawned = []
        self.spoken = []
        self.chimes = 0
        self.notes = []
        m = monkeypatch
        m.setattr(clap_detector, "EVENTS", self.events)
        m.setattr(clap_detector, "FRESH_NEXT", self.fresh)
        m.setattr(clap_detector, "session_alive", lambda: self.alive)
        m.setattr(clap_detector, "type_keys", self._type)
        self.spawn_env = []
        m.setattr(clap_detector, "spawn", self._spawn)
        self.switch_file = str(tmp_path / "switch-to")
        m.setattr(clap_detector, "SWITCH_TO", self.switch_file)
        m.setattr(clap_detector, "kill", self._kill)
        m.setattr(clap_detector, "chime", self._chime)
        m.setattr(clap_detector, "notify", lambda t, b="": self.notes.append(t))
        m.setattr(clap_detector, "start_speaking", self._speak)
        self.progress = str(tmp_path / "progress.txt")
        self.ticks = []
        m.setattr(clap_detector, "PROGRESS", self.progress)
        m.setattr(clap_detector, "TICK", str(tmp_path / "tick.wav"))
        m.setattr(clap_detector, "play_file", lambda p: self.ticks.append(World.now))
        self.state_file = str(tmp_path / "state.json")
        self.paused_file = str(tmp_path / "paused")
        m.setattr(clap_detector, "STATE", self.state_file)
        m.setattr(clap_detector, "PAUSED", self.paused_file)

    def shown(self):
        import json
        with open(self.state_file, encoding="utf-8") as f:
            return json.load(f)

    def _type(self, data):
        if not self.alive:
            return False
        self.keys.append(data)
        return True

    def _spawn(self, cmd, **kw):
        self.spawned.append(cmd)
        self.spawn_env.append(kw.get("env") or {})

    def _kill(self, proc):
        if proc:
            proc.done = True

    def _chime(self):
        self.chimes += 1

    def _speak(self, *args):
        p = FakeProc()
        self.spoken.append((args, p))
        return p

    def event(self, name):
        open(os.path.join(self.events, name), "w").close()

    def driver(self, *flags, entrance=None):
        d = VoiceDriver(clap_detector.parse_args(list(flags)))
        d.entrance = entrance or FakeEntrance()
        return d

    def run(self, d, seconds, rms=QUIET):
        for _ in range(round(seconds / FRAME)):
            World.now += FRAME
            d.feed(rms, World.now)

    def clap(self, d):
        d.on_clap(World.now)


@pytest.fixture
def w(tmp_path, monkeypatch):
    return World(tmp_path, monkeypatch)


def open_claude(w, d):
    """Clap with Claude closed, Claude starts and reports ready."""
    w.clap(d)
    assert d.state == "starting"
    w.alive = True
    w.event("ready")
    w.run(d, 0.3)
    assert d.state == "listen"


def start_recording(w, d):
    # SETTLE, then (entrance on by default) stop the music, chime, CHIME_GAP.
    w.run(d, VoiceDriver.SETTLE + VoiceDriver.CHIME_GAP + 0.2)
    assert d.state == "recording"


def test_clap_opens_claude_then_starts_dictation(w):
    d = w.driver()
    w.clap(d)
    assert d.state == "starting"
    assert w.spawned and w.spawned[0][-1].endswith("wake_claude.py")
    w.alive = True
    w.event("ready")
    w.run(d, 0.3)
    assert d.state == "listen"
    w.run(d, VoiceDriver.SETTLE + VoiceDriver.CHIME_GAP)
    assert d.state == "recording"
    assert w.keys == [b"\x15", b" "]      # clear the prompt, then start dictation
    assert w.chimes == 1                  # after the entrance, before recording


def test_custom_action_is_spawned(w):
    d = w.driver("--action", "notify-send clap")
    w.clap(d)
    assert w.spawned == [["notify-send", "clap"]]


def test_silence_after_speech_stops_dictation(w):
    d = w.driver()
    open_claude(w, d)
    start_recording(w, d)
    w.keys.clear()
    w.run(d, 1.0, LOUD)                   # you talk for a second
    w.run(d, 1.4)                         # not quite --silence (1.5 s)
    assert d.state == "recording"
    w.run(d, 0.2)
    assert d.state == "sending"
    assert w.keys == [b" "]               # stop recording; Claude sends it


def test_short_answers_get_enter(w):
    d = w.driver()
    open_claude(w, d)
    start_recording(w, d)
    w.run(d, 0.5, LOUD)
    w.run(d, 1.6)
    w.keys.clear()
    w.run(d, VoiceDriver.ENTER_AFTER + 0.1)   # Claude didn't send by itself
    assert w.keys == [b"\r"]


def test_nothing_sent_listens_again(w):
    d = w.driver()
    open_claude(w, d)
    start_recording(w, d)
    w.run(d, 0.5, LOUD)
    w.run(d, 1.6)
    chimes = w.chimes
    w.run(d, VoiceDriver.ENTER_AFTER + 3.2)
    assert d.state in ("listen", "recording")
    assert w.chimes == chimes + 1


def test_a_short_noise_is_not_speech(w):
    d = w.driver()
    open_claude(w, d)
    start_recording(w, d)
    w.run(d, 0.1, LOUD)                   # under MIN_SPEECH
    w.run(d, 3.0)
    assert d.state == "recording"


def test_deaf_right_after_recording_starts(w):
    d = w.driver()
    open_claude(w, d)
    while d.state != "recording":
        w.run(d, FRAME)
    w.run(d, VoiceDriver.DEAF - 0.05, LOUD)   # the chime's echo, inside DEAF
    assert d.speech == 0.0
    w.run(d, 0.1, LOUD)
    assert d.speech > 0


def test_full_turn_reads_answer_then_listens_again(w):
    d = w.driver()
    open_claude(w, d)
    start_recording(w, d)
    w.event("submitted")
    w.run(d, 0.3)
    assert d.state == "working"
    w.event("turn-done")
    w.run(d, 0.3)
    assert d.state == "speaking"
    (args, proc), = w.spoken
    assert args[0].endswith("last-answer.txt")
    chimes = w.chimes
    proc.done = True
    w.run(d, 0.3)
    assert d.state == "listen" and w.chimes == chimes + 1


def test_no_speak_goes_straight_back_to_listening(w):
    d = w.driver("--no-speak")
    open_claude(w, d)
    start_recording(w, d)
    w.event("submitted")
    w.run(d, 0.3)
    w.event("turn-done")
    w.run(d, 0.3)
    assert d.state == "listen" and not w.spoken


def test_clap_while_speaking_cuts_it_short(w):
    d = w.driver()
    open_claude(w, d)
    start_recording(w, d)
    w.event("submitted")
    w.run(d, 0.3)
    w.event("turn-done")
    w.run(d, 0.3)
    (_, proc), = w.spoken
    w.clap(d)
    assert proc.done
    assert d.state == "listen"


def test_clap_while_recording_is_ignored(w):
    d = w.driver()
    open_claude(w, d)
    start_recording(w, d)
    w.clap(d)
    assert d.state == "recording"


def test_goodbye_turns_voice_off(w):
    d = w.driver()
    open_claude(w, d)
    start_recording(w, d)
    w.event("bye")
    w.run(d, 0.3)
    assert d.state == "off"
    assert any("Goodbye" in " ".join(a) for a, _ in w.spoken)


def test_esc_pauses(w):
    d = w.driver()
    open_claude(w, d)
    w.event("sleep")
    w.run(d, 0.3)
    assert d.state == "off"


def test_claude_closed_turns_voice_off(w):
    d = w.driver()
    open_claude(w, d)
    start_recording(w, d)
    w.alive = False
    w.run(d, 0.3)
    assert d.state == "off"
    assert "Voice off" in w.notes


def test_claude_never_starts(w):
    d = w.driver()
    w.clap(d)
    w.run(d, VoiceDriver.START_TIMEOUT + 0.5)
    assert d.state == "off"
    assert "Claude didn't start" in w.notes


def test_a_minute_without_speech_turns_off(w):
    d = w.driver()
    open_claude(w, d)
    start_recording(w, d)
    w.run(d, VoiceDriver.NO_SPEECH + 0.5)
    assert d.state == "off"


def test_clap_with_claude_open_listens_without_relaunching(w):
    d = w.driver()
    w.alive = True
    w.clap(d)
    assert d.state == "listen" and not w.spawned
    w.run(d, VoiceDriver.CHIME_GAP + 0.1)
    assert d.state == "recording"


def test_clap_after_goodbye_clears_the_conversation(w):
    d = w.driver()
    w.alive = True
    open(w.fresh, "w").close()
    w.clap(d)
    assert d.state == "starting"
    assert w.keys == [b"\x15/clear"]
    assert not os.path.exists(w.fresh)
    w.run(d, 0.6)
    assert w.keys[-1] == b"\r"
    w.event("ready")
    w.run(d, 0.3)
    assert d.state == "listen"


def test_entrance_plays_before_listening(w):
    ent = FakeEntrance(seconds=5)
    d = w.driver(entrance=ent)
    w.clap(d)
    assert not ent.stopped                # music and greeting started
    w.clap(d)                             # the drums don't count as a clap
    assert d.state == "starting"
    w.alive = True
    w.event("ready")
    w.run(d, 3.0)
    assert d.state == "listen" and not ent.stopped
    w.run(d, 2.5)                         # music time is up
    assert ent.stopped
    w.run(d, VoiceDriver.CHIME_GAP + 0.1)
    assert d.state == "recording"


def test_no_entrance_when_turned_off(w):
    ent = FakeEntrance(seconds=5)
    d = w.driver("--no-music", "--no-greeting", entrance=ent)
    w.clap(d)
    assert ent.stopped


@pytest.mark.parametrize("floor,rms,voice", [
    (0.001, 0.0025, False), (0.001, 0.0035, True), (0.01, 0.025, False),
])
def test_speech_threshold_follows_the_room(w, floor, rms, voice):
    d = w.driver()
    d.floor = floor
    assert d._is_voice(rms) == voice


def test_fixed_speech_level(w):
    d = w.driver("--speech-level", "0.02")
    assert not d._is_voice(0.019) and d._is_voice(0.021)


# ─── Progress while Claude works ─────────────────────────────────────────────

def working(w, *flags):
    d = w.driver(*flags)
    open_claude(w, d)
    start_recording(w, d)
    w.event("submitted")
    w.run(d, 0.3)
    assert d.state == "working"
    w.spoken.clear()
    return d


def report(w, words):
    with open(w.progress, "w", encoding="utf-8") as f:
        f.write(words)
    w.event("progress")


def cues(w):
    return [a[1] for a, _ in w.spoken if a[0] == "-t"]


def test_quick_answers_get_no_cue(w):
    d = working(w)
    report(w, "Reading the code")
    w.run(d, 3)
    w.event("turn-done")
    w.run(d, 0.3)
    assert cues(w) == []


def test_cue_after_a_while(w):
    d = working(w)
    w.run(d, 6)
    report(w, "Running the tests")
    w.run(d, 1.0)
    assert cues(w) == []                  # under CUE_AFTER
    w.run(d, 1.5)
    assert cues(w) == ["Running the tests"]


def test_cues_are_rate_limited(w):
    d = working(w)
    w.run(d, 8.5)
    report(w, "Reading the code")
    w.run(d, 0.5)
    for _ in range(4):                    # lots of activity
        w.spoken[-1][1].done = True
        report(w, "Making changes")
        w.run(d, 5)
    assert cues(w) == ["Reading the code"]
    report(w, "Making changes")
    w.run(d, 6)                           # 26 s after the first cue
    assert cues(w) == ["Reading the code", "Making changes"]


def test_same_words_wait_longer(w):
    d = working(w)
    w.run(d, 8.5)
    report(w, "Running a command")
    w.run(d, 0.5)
    w.spoken[-1][1].done = True
    w.run(d, 26)
    report(w, "Running a command")
    w.run(d, 0.5)
    assert cues(w) == ["Running a command"]


def test_stale_reports_are_dropped(w):
    d = working(w)
    w.run(d, 8.5)
    report(w, "Reading the code")
    w.run(d, 0.5)
    w.spoken[-1][1].done = True
    report(w, "Making changes")           # held back by CUE_GAP...
    w.run(d, 30)                          # ...and old news by the time it's allowed
    assert cues(w) == ["Reading the code"]


def test_answer_cuts_off_a_cue(w):
    d = working(w)
    w.run(d, 8.5)
    report(w, "Running the tests")
    w.run(d, 0.5)
    (_, cue_proc), = w.spoken
    w.event("turn-done")
    w.run(d, 0.3)
    assert cue_proc.done                  # hushed
    assert d.state == "speaking" and w.spoken[-1][0][0].endswith("last-answer.txt")


@pytest.mark.parametrize("flags", [["--progress", "off"], ["--no-speak"]])
def test_progress_off_and_no_speak(w, flags):
    d = working(w, *flags)
    w.run(d, 8.5)
    report(w, "Running the tests")
    w.run(d, 1)
    assert cues(w) == []


def test_tick_mode(w):
    d = working(w, "--progress", "tick")
    report(w, "Running the tests")
    w.run(d, 2.5)
    assert w.ticks == []
    w.run(d, 5)
    assert len(w.ticks) == 3              # at ~3, 5 and 7 s
    assert cues(w) == []


def test_tick_sound_is_a_valid_wav(tmp_path):
    import wave
    path = clap_detector.make_tick(str(tmp_path / "t.wav"))
    with wave.open(path) as f:
        assert f.getnframes() > 0 and f.getsampwidth() == 2


# ─── State for the tray, and Pause ───────────────────────────────────────────

def test_state_file_follows_the_loop(w):
    d = w.driver()
    w.clap(d)
    assert w.shown()["state"] == "starting"
    w.alive = True
    w.event("ready")
    w.run(d, 0.3)
    assert w.shown()["state"] == "listen"
    assert w.shown()["pid"] == os.getpid() and not w.shown()["paused"]


def test_pause_stops_the_conversation_and_ignores_claps(w):
    d = w.driver()
    open_claude(w, d)
    start_recording(w, d)
    open(w.paused_file, "w").close()
    w.run(d, 0.3)
    assert d.state == "off"
    assert w.shown() | {"since": 0, "pid": 0} == \
        {"state": "off", "paused": True, "since": 0, "pid": 0}
    w.clap(d)
    assert d.state == "off"
    os.remove(w.paused_file)
    w.run(d, 0.3)
    assert not w.shown()["paused"]
    w.clap(d)
    assert d.state == "listen"


# ─── Interrupt by speaking ───────────────────────────────────────────────────

def speaking(w, *flags):
    d = working(w, *flags)
    w.event("turn-done")
    w.run(d, 0.3)
    assert d.state == "speaking"
    return d, w.spoken[-1][1]


def test_talking_over_the_answer_stops_it(w):
    d, proc = speaking(w, "--interrupt")
    w.run(d, 0.4, LOUD)                   # still inside the grace period
    assert not proc.done
    w.run(d, 0.6, LOUD)
    assert proc.done
    assert d.state == "listen"


def test_interrupt_is_off_by_default(w):
    d, proc = speaking(w)
    w.run(d, 2, LOUD)
    assert not proc.done and d.state == "speaking"


def test_short_sounds_do_not_interrupt(w):
    d, proc = speaking(w, "--interrupt")
    for _ in range(5):                    # a cough now and then
        w.run(d, 0.15, LOUD)
        w.run(d, 0.6)
    assert not proc.done and d.state == "speaking"


def test_start_of_the_answer_is_ignored(w):
    d = working(w, "--interrupt")
    w.event("turn-done")
    w.run(d, 0.25, LOUD)                  # Piper's first syllables / a click
    w.run(d, 0.3)
    assert d.state == "speaking"


# ─── --stt local: we record, transcribe and type ─────────────────────────────

class FakeTranscriber:
    def __init__(self, text="fix the typo", error=None):
        self.text, self.error, self.calls = text, error, []

    def transcribe(self, samples, rate):
        self.calls.append((len(samples), rate))
        if self.error:
            raise self.error
        return self.text


class FakeVAD:
    """Speech when the frame is loud: stands in for Silero."""
    ok = True

    def reset(self):
        pass

    def feed(self, frame, rate):
        return int(abs(frame).max()) > 1000


def local_driver(w, monkeypatch, text="fix the typo", error=None):
    tr = FakeTranscriber(text, error)

    def setup(self):
        self.transcriber, self.vad = tr, FakeVAD()
    monkeypatch.setattr(VoiceDriver, "_setup_local", setup)
    d = w.driver("--stt", "local")
    return d, tr


def run_audio(w, d, seconds, loud):
    frame = np.full(160, 8000 if loud else 10, dtype=np.int16)
    for _ in range(round(seconds / FRAME)):
        World.now += FRAME
        d.feed(LOUD if loud else QUIET, World.now, frame)


def wait_for(d, w, state, limit=2.0):
    end = World.now + limit
    while d.state != state and World.now < end:
        time.sleep(0.001)                 # let the transcription thread finish
        run_audio(w, d, FRAME, False)
    assert d.state == state


def test_local_stt_types_what_you_said(w, monkeypatch):
    d, tr = local_driver(w, monkeypatch)
    open_claude(w, d)
    start_recording(w, d)
    assert [k for k in w.keys if k] == []  # no Space: Claude's dictation isn't used
    run_audio(w, d, 1.0, True)
    run_audio(w, d, 1.6, False)
    wait_for(d, w, "sending")
    assert tr.calls and tr.calls[0][1] == 16000
    assert tr.calls[0][0] >= 16000 * 2   # the whole recording went to Whisper
    assert [k for k in w.keys if k] == [b"\x15fix the typo"]
    run_audio(w, d, 0.4, False)
    assert w.keys[-1] == b"\r"
    w.event("submitted")
    run_audio(w, d, 0.3, False)
    assert d.state == "working"


def test_local_stt_hears_nothing(w, monkeypatch):
    d, _ = local_driver(w, monkeypatch, text="")
    open_claude(w, d)
    start_recording(w, d)
    run_audio(w, d, 1.0, True)
    run_audio(w, d, 1.6, False)
    wait_for(d, w, "listen")
    assert [k for k in w.keys if k] == []


def test_local_stt_error_listens_again(w, monkeypatch):
    d, _ = local_driver(w, monkeypatch, error=RuntimeError("model missing"))
    open_claude(w, d)
    start_recording(w, d)
    run_audio(w, d, 1.0, True)
    run_audio(w, d, 1.6, False)
    wait_for(d, w, "listen")
    assert "Couldn't transcribe" in w.notes


def test_local_stt_stops_very_long_recordings(w, monkeypatch):
    d, tr = local_driver(w, monkeypatch)
    open_claude(w, d)
    start_recording(w, d)
    run_audio(w, d, VoiceDriver.MAX_RECORDING + 0.5, True)
    wait_for(d, w, "sending")


def test_local_stt_without_faster_whisper_falls_back(w, monkeypatch):
    from wake_clap import stt
    monkeypatch.setattr(stt, "available", lambda: False)
    d = w.driver("--stt", "local")
    assert not d.local


# ─── Switching projects ──────────────────────────────────────────────────────

def test_switch_project_closes_claude_and_opens_the_new_folder(w):
    d = w.driver()
    open_claude(w, d)
    start_recording(w, d)
    with open(w.switch_file, "w", encoding="utf-8") as f:
        f.write("work\n/p/work")
    w.event("switch")
    w.run(d, 0.3)
    assert d.state == "switching"
    assert w.keys[-1] == b"\x15/exit\r"
    assert any("Opening work." in a for a, _ in w.spoken)
    w.event("ended")                      # the old Claude's SessionEnd: not a stop
    w.run(d, 0.5)
    assert d.state == "switching"
    w.alive = False                       # it closed
    w.run(d, 0.3)
    assert d.state == "starting"
    assert w.spawn_env[-1]["WAKE_CLAP_DIR"] == "/p/work"
    w.alive = True
    w.event("ready")
    w.run(d, 0.3)
    assert d.state == "listen"


def test_switch_gives_up_waiting_for_a_stuck_claude(w):
    d = w.driver()
    open_claude(w, d)
    with open(w.switch_file, "w", encoding="utf-8") as f:
        f.write("work\n/p/work")
    w.event("switch")
    w.run(d, VoiceDriver.SWITCH_TIMEOUT + 0.5)
    assert d.state == "starting"          # opened the new one anyway


# ─── Morning briefing ────────────────────────────────────────────────────────

def with_briefing(monkeypatch, text="Good morning. Two meetings.", due=True):
    from wake_clap import briefing, config
    done = []
    monkeypatch.setattr(config, "load", lambda *a: {"briefing": {"weather": "x"}})
    monkeypatch.setattr(briefing, "due", lambda *a: due)
    monkeypatch.setattr(briefing, "build", lambda cfg: text)
    monkeypatch.setattr(briefing, "mark_done", lambda *a: done.append(1))
    return done


def test_briefing_after_the_entrance(w, monkeypatch):
    done = with_briefing(monkeypatch)
    d = w.driver(entrance=FakeEntrance(seconds=3))
    w.clap(d)
    w.alive = True
    w.event("ready")
    w.run(d, 4)
    assert d.state == "speaking" and done
    assert cues(w) == ["Good morning. Two meetings."]
    w.spoken[-1][1].done = True
    w.run(d, VoiceDriver.CHIME_GAP + 0.4)
    assert d.state == "recording"


def test_briefing_without_an_entrance(w, monkeypatch):
    with_briefing(monkeypatch)
    d = w.driver("--no-music", "--no-greeting")
    open_claude(w, d)
    w.run(d, VoiceDriver.SETTLE + 0.1)
    assert d.state == "speaking"


def test_no_briefing_when_done_today_or_nothing_to_say(w, monkeypatch):
    for kw in ({"due": False}, {"text": None}):
        with_briefing(monkeypatch, **kw)
        d = w.driver(entrance=FakeEntrance(seconds=1))
        w.alive = False
        w.clap(d)
        w.alive = True
        w.event("ready")
        w.run(d, 2.5)
        assert cues(w) == []


def test_clap_pattern_actions(w, monkeypatch):
    from wake_clap import media, tray
    played = []
    monkeypatch.setattr(media, "control", played.append)
    monkeypatch.setattr(tray, "PAUSED", w.paused_file)
    monkeypatch.setattr(tray, "RUN", os.path.dirname(w.paused_file))
    d = w.driver()
    d.on_pattern(3, "play-pause")
    d.on_pattern(4, "pause")
    d.on_pattern(5, "notify-send hello")
    assert played == ["play-pause"]
    assert os.path.exists(w.paused_file)
    assert w.spawned[-1] == ["notify-send", "hello"]
