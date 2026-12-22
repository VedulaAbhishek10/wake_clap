"""briefing.py: the morning briefing's parts, without network."""

import datetime as dt
import subprocess

import pytest

from wake_clap import briefing

DAY = dt.date(2026, 12, 23)


def test_once_a_day(tmp_path):
    stamp = str(tmp_path / "sub" / "last")
    assert briefing.due(DAY, stamp)
    briefing.mark_done(DAY, stamp)
    assert not briefing.due(DAY, stamp)
    assert briefing.due(DAY + dt.timedelta(days=1), stamp)


def git(*args, cwd):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def test_dirty_repos(tmp_path):
    for name in ("clean_repo", "wake-clap", "group/api", "too/deep/down"):
        d = tmp_path / name
        d.mkdir(parents=True)
        git("init", "-q", cwd=d)
    (tmp_path / "wake-clap" / "x.txt").write_text("x")
    (tmp_path / "group" / "api" / "y.txt").write_text("y")
    (tmp_path / "too" / "deep" / "down" / "z.txt").write_text("z")   # 3 levels: not scanned
    (tmp_path / "plain").mkdir()
    assert briefing.dirty_repos([str(tmp_path)]) == ["api", "wake clap"]
    assert briefing.repos_part([str(tmp_path)]) == \
        "2 repos have uncommitted changes: api and wake clap."
    assert briefing.repos_part([str(tmp_path / "clean_repo")]) is None


def test_spoken_list():
    assert briefing.spoken_list(["a"]) == "a"
    assert briefing.spoken_list(["a", "b", "c"]) == "a, b and c"


@pytest.mark.parametrize("raw,said", [
    ("Light rain|+7°C", "Weather in London: light rain, 7 degrees."),
    ("Sunny|-1°C", "Weather in London: sunny, -1 degree."),
    ("Unknown location; please try ~51.5,-0.1", None),
    ("", None),
])
def test_weather_text(raw, said):
    assert briefing.weather_text(raw, "London") == said


ICS = """BEGIN:VCALENDAR
BEGIN:VEVENT
DTSTART:20261223T093000
SUMMARY:Standup
END:VEVENT
BEGIN:VEVENT
DTSTART;TZID=Europe/London:20261223T140000
SUMMARY:Design review\\, part 2
END:VEVENT
BEGIN:VEVENT
DTSTART;VALUE=DATE:20261223
SUMMARY:Team offsite
END:VEVENT
BEGIN:VEVENT
DTSTART:20261224T100000
SUMMARY:Tomorrow
END:VEVENT
BEGIN:VEVENT
DTSTART:20261223T16
 3000
SUMMARY:Folded
END:VEVENT
END:VCALENDAR
"""


def test_events_on():
    events = briefing.events_on(ICS, DAY)
    assert [name for _, name in events] == ["Team offsite", "Standup", "Design review, part 2",
                                            "Folded"]
    assert events[0][0] is None and events[1][0] == dt.time(9, 30)


def test_calendar_part(tmp_path):
    f = tmp_path / "cal.ics"
    f.write_text(ICS)
    assert briefing.calendar_part(str(f), DAY) == (
        "You have 4 meetings today: Team offsite, Standup at 9:30 AM, "
        "Design review, part 2 at 2 PM and Folded at 4:30 PM.")
    assert briefing.calendar_part(str(f), DAY + dt.timedelta(days=5)) == "No meetings today."
    assert briefing.calendar_part(str(tmp_path / "missing.ics"), DAY) is None


def test_build(monkeypatch):
    monkeypatch.setattr(briefing, "weather_part", lambda place: f"Weather in {place}: fog.")
    monkeypatch.setattr(briefing, "repos_part", lambda roots: None)
    morning = dt.datetime(2026, 12, 23, 8, 0)
    assert briefing.build({"weather": "Pune", "repos": "~/x"}, morning) == \
        "Good morning. Weather in Pune: fog."
    assert briefing.build({}, morning) is None
    assert briefing.build({"repos": ["~/x"]}, morning) is None     # nothing to say
