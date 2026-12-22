#!/usr/bin/env python3
"""Check that everything Wake Clap needs is in place, and say how to fix what isn't.

    doctor.py           every check (records 1 s from the mic, plays a short tone)
    doctor.py --quiet   skip the mic and speaker checks (no sound in or out)

Each check prints a tick or a cross, and for a cross a one-line fix. Exits
with 1 if anything needed is missing.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import wave
from dataclasses import dataclass

import numpy as np

if __package__ in (None, ""):     # run as a file: make the package importable
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from wake_clap.common import IS_LINUX, IS_MAC, IS_WIN, PYTHON, RUN, play_file

OK, BAD, NOTE = "ok", "bad", "note"     # NOTE: optional, not needed to work


@dataclass
class Check:
    name: str
    status: str
    detail: str = ""
    fix: str = ""


# ─── Individual checks ───────────────────────────────────────────────────────

def check_packages():
    import importlib.util
    need = {"numpy": ["numpy"], "piper-tts": ["piper_tts", "piper"]}
    if not IS_LINUX:
        need["sounddevice"] = ["sounddevice"]
    if IS_WIN:
        need["pywinpty"] = ["winpty"]
    missing = [pkg for pkg, mods in need.items()
               if not any(importlib.util.find_spec(m) for m in mods)]
    if missing:
        return Check("Python packages", BAD, "missing: " + ", ".join(missing),
                     f'"{PYTHON}" -m pip install -e .  (in the wake_clap folder), '
                     'or reinstall wake-clap')
    return Check("Python packages", OK, "installed")


def mic_level(seconds=1.0, device=None, timeout=6.0):
    """Record from the detector's microphone. Returns (peak, rms) or raises."""
    from wake_clap import clap_detector
    got, err = [], []

    def rec():
        frames = clap_detector.audio_frames(device)
        try:
            n = 0
            for f in frames:
                got.append(f)
                n += len(f)
                if n >= seconds * len(f) * 1000 / clap_detector.FRAME_MS:
                    break
        except Exception as e:                 # noqa: BLE001 - report anything
            err.append(e)
        finally:
            frames.close()

    t = threading.Thread(target=rec, daemon=True)
    t.start()
    t.join(timeout)
    if err:
        raise err[0]
    if not got:
        raise RuntimeError("no audio arrived")
    x = np.concatenate(got).astype(np.float32) / 32768
    return float(np.max(np.abs(x))), float(np.sqrt(np.mean(x * x)))


def check_mic(device=None):
    if IS_LINUX and not shutil.which("pw-record"):
        return Check("Microphone", BAD, "pw-record not found",
                     "install PipeWire's tools (pipewire-utils / pipewire-bin)")
    try:
        peak, rms = mic_level(device=device)
    except Exception as e:                     # noqa: BLE001 - report anything
        fix = ("allow microphone access: System Settings > Privacy & Security > "
               "Microphone" if IS_MAC else
               "Settings > Privacy > Microphone > let desktop apps use it" if IS_WIN else
               "check the input device in your sound settings")
        return Check("Microphone", BAD, f"can't record: {e}", fix)
    if peak == 0.0:
        return Check("Microphone", BAD, "recorded pure silence (muted or blocked?)",
                     "unmute the mic, or pick another with clap_detector.py --list-devices")
    detail = f"level {rms:.4f} rms, peak {peak:.3f}"
    if peak > 0.9:
        return Check("Microphone", BAD, detail + ": very loud, claps may clip",
                     "turn the input volume down in your sound settings")
    return Check("Microphone", OK, detail)


def tone_wav(path, seconds=0.35, freq=660, rate=22050):
    t = np.arange(int(seconds * rate)) / rate
    fade = np.minimum(1, np.minimum(t, seconds - t) / 0.03)
    x = (0.3 * np.sin(2 * np.pi * freq * t) * fade * 32767).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(x.tobytes())


def check_speaker():
    path = os.path.join(tempfile.mkdtemp(prefix="wake-clap-doctor-"), "tone.wav")
    tone_wav(path)
    try:
        proc = play_file(path)
        if proc is None and not IS_WIN:
            return Check("Speaker", BAD, "no audio player found",
                         "install PipeWire's tools (pw-play)" if IS_LINUX else "")
        if proc is not None and proc.wait(timeout=10) != 0:
            return Check("Speaker", BAD, f"the player failed (exit {proc.returncode})",
                         "check the output device in your sound settings")
    except subprocess.TimeoutExpired:
        return Check("Speaker", BAD, "the player hung", "check your sound settings")
    finally:
        if IS_WIN:
            import time
            time.sleep(0.5)                    # winsound plays asynchronously
        shutil.rmtree(os.path.dirname(path), ignore_errors=True)
    return Check("Speaker", OK, "played a short tone (did you hear it?)")


def parse_auth(text):
    """claude auth status JSON -> (logged_in, method). (None, None) if unreadable."""
    try:
        d = json.loads(text)
    except ValueError:
        return None, None
    return bool(d.get("loggedIn")), d.get("authMethod")


def check_claude():
    from wake_clap.wake_claude import find_claude
    exe = find_claude()
    if not (os.path.exists(exe) or shutil.which(exe)):
        return [Check("Claude Code", BAD, "claude not found",
                      "install it: https://claude.com/claude-code (or set CLAUDE_BIN)")]
    try:
        v = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=20)
        version = (v.stdout or v.stderr).strip().splitlines()[0] if v.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired, IndexError):
        version = ""
    if not version:
        return [Check("Claude Code", BAD, f"{exe} doesn't run",
                      "reinstall Claude Code, or set CLAUDE_BIN to a working claude")]
    out = [Check("Claude Code", OK, version)]
    try:
        a = subprocess.run([exe, "auth", "status"], capture_output=True, text=True, timeout=20)
        logged_in, method = parse_auth(a.stdout)
    except (OSError, subprocess.TimeoutExpired):
        logged_in, method = None, None
    if logged_in is None:
        out.append(Check("Signed in", NOTE, "couldn't tell (claude auth status failed)",
                         "run: claude auth status"))
    elif not logged_in:
        out.append(Check("Signed in", BAD, "not signed in", "run: claude auth login"))
    elif method != "claude.ai":
        out.append(Check("Signed in", BAD,
                         f"signed in with {method}; voice dictation needs a claude.ai login",
                         "run: claude auth login (and choose your claude.ai account)"))
    else:
        out.append(Check("Signed in", OK, "claude.ai account"))
    return out


def check_voice():
    from wake_clap import speak
    if not os.path.exists(speak.VOICE):
        return Check("Piper voice", BAD, f"missing: {speak.VOICE}",
                     "wake-clap download-voice")
    if not os.path.exists(speak.VOICE + ".json"):
        return Check("Piper voice", BAD, "the voice's .onnx.json file is missing",
                     "wake-clap download-voice")
    return Check("Piper voice", OK, os.path.basename(speak.VOICE))


def check_song():
    from wake_clap import entrance
    if os.path.exists(entrance.LOCAL_SONG):
        return Check("Entrance song", OK, entrance.LOCAL_SONG)
    src = "Spotify" if entrance.spotify_installed() else "YouTube or the browser"
    return Check("Entrance song", NOTE, f"no local file: it will come from {src}",
                 'for a faster, more reliable start: wake-clap download-music')


def check_terminal():
    if not IS_LINUX:
        return None                            # macOS Terminal / Windows console
    for term in ("ptyxis", "gnome-terminal", "konsole", "xfce4-terminal", "xterm"):
        if shutil.which(term):
            return Check("Terminal", OK, term)
    return Check("Terminal", BAD, "no supported terminal found",
                 "install one of: gnome-terminal, ptyxis, konsole, xfce4-terminal, xterm")


def check_tray():
    try:
        import pystray
    except Exception as e:                     # noqa: BLE001 - report anything
        return Check("Tray icon", NOTE, f"not available ({e})",
                     f'"{PYTHON}" -m pip install pystray Pillow')
    if IS_LINUX:
        from wake_clap import tray
        why = tray.linux_tray_missing(pystray.Icon.__module__)
        if why:
            return Check("Tray icon", NOTE, why.split(" (")[0],
                         "GNOME: install gnome-shell-extension-appindicator and "
                         "PyGObject; other desktops show it as is")
    return Check("Tray icon", OK, "available")


def check_extras():
    """Optional: local speech-to-text and the wake word."""
    from wake_clap import stt
    from wake_clap import wakeword
    have = [n for n, ok in (("local speech-to-text", stt.available()),
                            ("wake word", wakeword.available())) if ok]
    missing = [n for n in ("local speech-to-text", "wake word") if n not in have]
    if not missing:
        return Check("Extras", OK, "local speech-to-text and wake word installed")
    return Check("Extras", NOTE, "not installed: " + ", ".join(missing),
                 "optional; see the README (--stt local, --wake)")


def _run(cmd, timeout=10):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None


def check_service():
    if IS_LINUX:
        r = _run(["systemctl", "--user", "is-active", "wake-clap"])
        state = r.stdout.strip() if r else "unknown"
        if state == "active":
            return Check("Background service", OK, "running (systemd)")
        return Check("Background service", BAD, f"not running ({state})",
                     "wake-clap start   (or wake-clap install-service)")
    if IS_MAC:
        r = _run(["launchctl", "list", "com.wakeclap"])
        pid = re.search(r'"PID"\s*=\s*(\d+)', r.stdout) if r and r.returncode == 0 else None
        if pid:
            return Check("Background service", OK, f"running (launchd, pid {pid.group(1)})")
        return Check("Background service", BAD, "not running",
                     "wake-clap start   (or wake-clap install-service)")
    r = _run(["powershell", "-NoProfile", "-Command",
              "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like "
              "'*clap_detector.py*' } | Select-Object -ExpandProperty ProcessId"], timeout=20)
    pids = [p for p in (r.stdout.split() if r else []) if p.isdigit() and int(p) != os.getpid()]
    if pids:
        return Check("Background service", OK, f"running (pid {pids[0]})")
    return Check("Background service", BAD, "not running",
                 "wake-clap start   (or wake-clap install-service)")


# Log lines worth showing: crashes, audio trouble, Claude or music failing.
PROBLEM = re.compile(
    r"Traceback|Error\b|error:|Failed with result|didn't start|no terminal found|"
    r"no source worked|player quit|HTTP Error \d+|\b403\b|isn't running", re.I)


def find_problems(lines, limit=5):
    """The last few lines that look like trouble, without repeats."""
    seen, found = set(), []
    for line in reversed(lines):
        line = line.rstrip()
        key = re.sub(r"^\S+\s+", "", line)     # ignore the timestamp for repeats
        if PROBLEM.search(line) and key not in seen:
            seen.add(key)
            found.append(line)
            if len(found) == limit:
                break
    return found[::-1]


def read_tail(path, n=2000):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.readlines()[-n:]
    except OSError:
        return []


def log_lines():
    if IS_LINUX:
        r = _run(["journalctl", "--user", "-u", "wake-clap", "--since", "24 hours ago",
                  "-o", "short-iso", "--no-pager"], timeout=15)
        lines = r.stdout.splitlines() if r else []
    elif IS_MAC:
        lines = read_tail(os.path.expanduser("~/Library/Logs/wake-clap.log"))
    else:
        lines = read_tail(os.path.join(RUN, "wake-clap.log"))
    from wake_clap import entrance
    return lines + ["music: " + line for line in read_tail(entrance.MUSIC_LOG, 200)]


def check_log():
    problems = find_problems(log_lines())
    if not problems:
        return Check("Recent errors", OK, "none in the log")
    where = ("journalctl --user -u wake-clap -e" if IS_LINUX else
             "~/Library/Logs/wake-clap.log" if IS_MAC else
             os.path.join(RUN, "wake-clap.log"))
    return Check("Recent errors", NOTE, "\n" + "\n".join("      " + p for p in problems),
                 f"full log: {where}")


# ─── Report ──────────────────────────────────────────────────────────────────

def marks():
    enc = (getattr(sys.stdout, "encoding", "") or "").lower()
    try:
        "✓✗–".encode(enc or "ascii")
        return {OK: "✓", BAD: "✗", NOTE: "–"}
    except (UnicodeEncodeError, LookupError):
        return {OK: "+", BAD: "x", NOTE: "-"}


def show(check, mark):
    print(f"{mark[check.status]} {check.name}: {check.detail}")
    if check.fix and check.status != OK:
        print(f"    fix: {check.fix}")


def run_checks(quiet=False, device=None):
    steps = [check_packages, check_claude, check_voice, check_song, check_terminal,
             check_tray, check_extras, check_service, check_log]
    if not quiet:
        steps[1:1] = [lambda: check_mic(device), check_speaker]
    for step in steps:
        try:
            result = step()
        except Exception as e:                 # noqa: BLE001 - one broken check
            name = getattr(step, "__name__", "check").replace("check_", "").title()
            result = Check(name, BAD, f"the check itself failed: {e}")
        for c in result if isinstance(result, list) else [result]:
            if c is not None:
                yield c


def main(argv=None):
    import argparse
    p = argparse.ArgumentParser(description="Check that Wake Clap can work.")
    p.add_argument("--quiet", action="store_true",
                   help="skip the mic and speaker checks (no sound in or out)")
    p.add_argument("--device", default=None, help="microphone to test (as for clap_detector.py)")
    a = p.parse_args(argv)
    mark = marks()
    bad = 0
    for c in run_checks(a.quiet, a.device):
        show(c, mark)
        bad += c.status == BAD
    print()
    print("All good." if not bad else f"{bad} problem{'s' if bad > 1 else ''} to fix.")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
