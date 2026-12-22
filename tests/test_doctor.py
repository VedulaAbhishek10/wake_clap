"""doctor.py: the parts that don't need real hardware."""

import io
import wave

from wake_clap import doctor
from wake_clap.doctor import BAD, NOTE, OK, Check


def test_find_problems_keeps_the_last_few_without_repeats():
    log = [
        "2026-12-20T10:00:00 listening for double claps...",
        "2026-12-20T10:01:00 audio error: device unplugged",
        "2026-12-20T10:02:00 audio error: device unplugged",
        "2026-12-20T10:03:00 [10:03:00] starting -> off (Claude didn't start)",
        "music: ERROR: unable to download video data: HTTP Error 403: Forbidden",
        "2026-12-20T10:04:00 off -> starting (opening Claude)",
    ]
    found = doctor.find_problems(log)
    assert found == [log[2], log[3], log[4]]


def test_find_problems_limit_and_quiet_log():
    assert doctor.find_problems(["listening for double claps..."]) == []
    lines = [f"t{i} Traceback {i}" for i in range(10)]
    assert doctor.find_problems(lines, limit=3) == lines[-3:]


def test_find_problems_spots_crashes():
    assert doctor.find_problems(["x wake-clap.service: Failed with result 'exit-code'."])
    assert doctor.find_problems(["x Traceback (most recent call last):"])


def test_parse_auth():
    assert doctor.parse_auth('{"loggedIn": true, "authMethod": "claude.ai"}') == \
        (True, "claude.ai")
    assert doctor.parse_auth('{"loggedIn": false}') == (False, None)
    assert doctor.parse_auth("not json") == (None, None)


def test_tone_is_a_short_valid_wav(tmp_path):
    path = str(tmp_path / "t.wav")
    doctor.tone_wav(path)
    with wave.open(path) as w:
        assert w.getnchannels() == 1 and w.getsampwidth() == 2
        assert 0.2 < w.getnframes() / w.getframerate() < 1


def test_a_broken_check_is_reported_not_fatal(monkeypatch):
    def boom():
        raise RuntimeError("kaboom")
    monkeypatch.setattr(doctor, "check_packages", boom)
    for name in ("check_claude", "check_voice", "check_song", "check_terminal",
                 "check_tray", "check_extras", "check_service", "check_log"):
        monkeypatch.setattr(doctor, name, lambda: Check("x", OK))
    results = list(doctor.run_checks(quiet=True))
    assert results[0].status == BAD and "kaboom" in results[0].detail
    assert len(results) == 9


def test_exit_code_counts_only_real_problems(monkeypatch, capsys):
    checks = [Check("a", OK, "fine"), Check("b", NOTE, "optional", "do x")]
    monkeypatch.setattr(doctor, "run_checks", lambda q, d: iter(checks))
    assert doctor.main(["--quiet"]) == 0
    checks.append(Check("c", BAD, "broken", "fix it"))
    assert doctor.main(["--quiet"]) == 1
    out = capsys.readouterr().out
    assert "fix: fix it" in out and "1 problem to fix." in out


def test_marks_fall_back_to_ascii(monkeypatch):
    monkeypatch.setattr(doctor.sys, "stdout", io.TextIOWrapper(io.BytesIO(), encoding="cp1252"))
    assert doctor.marks()[OK] == "+"
    monkeypatch.setattr(doctor.sys, "stdout", io.TextIOWrapper(io.BytesIO(), encoding="utf-8"))
    assert doctor.marks()[OK] == "✓"
