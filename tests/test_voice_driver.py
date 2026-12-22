"""VoiceDriver: the hands-free conversation loop, with a fake clock, fake key
presses, fake hook events and no microphone or speaker."""

import os

import pytest

import clap_detector
from clap_detector import VoiceDriver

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
        m.setattr(clap_detector, "spawn", lambda cmd: self.spawned.append(cmd))
        m.setattr(clap_detector, "kill", self._kill)
        m.setattr(clap_detector, "chime", self._chime)
        m.setattr(clap_detector, "notify", lambda t, b="": self.notes.append(t))
        m.setattr(clap_detector, "start_speaking", self._speak)

    def _type(self, data):
        if not self.alive:
            return False
        self.keys.append(data)
        return True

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
