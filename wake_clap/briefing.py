#!/usr/bin/env python3
"""Morning briefing: on the first clap of the day, after the entrance, a few
spoken sentences about your day. Opt-in, in the config file:

    [briefing]
    repos = ["~/code"]            # git repos with uncommitted changes (folders to scan)
    weather = "London"            # wttr.in place name (sends the place to wttr.in)
    calendar = "~/cal.ics"        # an .ics file or URL (Google: "secret address in iCal format")

    briefing.py            print today's briefing (to try it)
"""

import datetime as dt
import os
import re
import subprocess
import sys
import urllib.parse
import urllib.request

if __package__ in (None, ""):     # run as a file: make the package importable
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from wake_clap.common import DATA

STAMP = os.path.join(DATA, "last-briefing")
TIMEOUT = 4


# ─── Once a day ──────────────────────────────────────────────────────────────

def due(today=None, stamp=STAMP):
    today = (today or dt.date.today()).isoformat()
    try:
        with open(stamp, encoding="utf-8") as f:
            return f.read().strip() != today
    except OSError:
        return True


def mark_done(today=None, stamp=STAMP):
    os.makedirs(os.path.dirname(stamp), exist_ok=True)
    with open(stamp, "w", encoding="utf-8") as f:
        f.write((today or dt.date.today()).isoformat())


# ─── Parts ───────────────────────────────────────────────────────────────────

def spoken_list(items):
    items = list(items)
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


def find_repos(roots, depth=2):
    """Git repositories at, or up to `depth` folders below, each root."""
    found = []
    for root in roots:
        root = os.path.abspath(os.path.expanduser(root))
        base = root.count(os.sep)
        for path, dirs, _ in os.walk(root):
            if ".git" in dirs:
                found.append(path)
                dirs[:] = []                       # don't look inside a repo
                continue
            dirs[:] = [d for d in dirs if not d.startswith(".")
                       and d not in ("node_modules", "venv", ".venv", "__pycache__")]
            if path.count(os.sep) - base >= depth:
                dirs[:] = []
    return sorted(set(found))


def dirty_repos(roots):
    names = []
    for repo in find_repos(roots):
        try:
            r = subprocess.run(["git", "-C", repo, "status", "--porcelain"],
                               capture_output=True, text=True, timeout=TIMEOUT)
        except (OSError, subprocess.TimeoutExpired):
            continue
        if r.returncode == 0 and r.stdout.strip():
            names.append(re.sub(r"[_-]+", " ", os.path.basename(repo)))
    return names


def repos_part(roots):
    names = dirty_repos(roots)
    if not names:
        return None
    if len(names) == 1:
        return f"{names[0]} has uncommitted changes."
    shown = names[:4] + (["others"] if len(names) > 4 else [])
    return f"{len(names)} repos have uncommitted changes: {spoken_list(shown)}."


def _fetch(source):
    if re.match(r"https?://", source):
        req = urllib.request.Request(source, headers={"User-Agent": "wake-clap"})
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:     # noqa: S310
            return r.read().decode("utf-8", "replace")
    with open(os.path.expanduser(source), encoding="utf-8", errors="replace") as f:
        return f.read()


def weather_text(raw, place):
    """wttr.in's '%C|%t' ('Light rain|+7°C') as a sentence."""
    m = re.match(r"\s*([^|]+)\|\s*([+-]?\d+)", raw or "")
    if not m:
        return None
    temp = int(m.group(2))
    return (f"Weather in {place}: {m.group(1).strip().lower()}, "
            f"{temp} degree{'' if abs(temp) == 1 else 's'}.")


def weather_part(place):
    url = f"https://wttr.in/{urllib.parse.quote(place)}?format=%C|%t"
    try:
        return weather_text(_fetch(url), place)
    except (OSError, ValueError):
        return None


def _unfold(ics):
    return re.sub(r"\r?\n[ \t]", "", ics)


def _when(value, params):
    """An ICS date or date-time as a local datetime (all-day: None time)."""
    if "VALUE=DATE" in params or re.fullmatch(r"\d{8}", value):
        return dt.datetime.strptime(value[:8], "%Y%m%d"), True
    t = dt.datetime.strptime(value[:15], "%Y%m%dT%H%M%S")
    if value.endswith("Z"):
        t = t.replace(tzinfo=dt.timezone.utc).astimezone().replace(tzinfo=None)
    return t, False                               # TZID or floating: as written


def events_on(ics, day):
    """(time or None for all-day, title) of the day's events, by time.
    Recurring events (RRULE) count only on their first date."""
    out = []
    for block in re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", _unfold(ics), re.S):
        start = re.search(r"^DTSTART([^:\n]*):(\S+)", block, re.M)
        title = re.search(r"^SUMMARY[^:\n]*:(.*)$", block, re.M)
        if not start:
            continue
        try:
            when, all_day = _when(start.group(2), start.group(1))
        except ValueError:
            continue
        if when.date() == day:
            name = (title.group(1).strip() if title else "an event").replace("\\,", ",")
            out.append((None if all_day else when.time(), name))
    return sorted(out, key=lambda e: (e[0] is not None, e[0] or dt.time()))


def say_time(t):
    h = t.hour % 12 or 12
    ampm = "AM" if t.hour < 12 else "PM"
    return f"{h} {ampm}" if t.minute == 0 else f"{h}:{t.minute:02d} {ampm}"


def calendar_part(source, day):
    try:
        events = events_on(_fetch(source), day)
    except (OSError, ValueError):
        return None
    if not events:
        return "No meetings today."
    said = [name if t is None else f"{name} at {say_time(t)}" for t, name in events[:5]]
    n = len(events)
    return f"You have {n} meeting{'s' if n > 1 else ''} today: {spoken_list(said)}."


# ─── The briefing ────────────────────────────────────────────────────────────

def greeting(now):
    return ("Good morning." if now.hour < 12 else
            "Good afternoon." if now.hour < 18 else "Good evening.")


def build(cfg, now=None):
    """The briefing text, or None when it's not configured."""
    if not isinstance(cfg, dict) or not cfg:
        return None
    now = now or dt.datetime.now()
    parts = []
    if cfg.get("calendar"):
        parts.append(calendar_part(str(cfg["calendar"]), now.date()))
    if cfg.get("weather"):
        parts.append(weather_part(str(cfg["weather"])))
    repos = cfg.get("repos")
    if repos:
        parts.append(repos_part([repos] if isinstance(repos, str) else list(repos)))
    parts = [p for p in parts if p]
    return " ".join([greeting(now), *parts]) if parts else None


def main():
    from wake_clap import config
    cfg = config.load().get("briefing")
    if not cfg:
        print(__doc__.strip())
        return 0
    print(build(cfg) or "(nothing to say)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
