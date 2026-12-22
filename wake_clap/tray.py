#!/usr/bin/env python3
"""Tray / menu bar icon showing what Wake Clap is doing.

    off (idle, clap to start) · starting · listening · recording · thinking ·
    speaking · paused · stopped (the listener isn't running)

Menu: Pause / Resume (claps are ignored while paused), Open log, Quit
(stops Wake Clap). clap_detector.py starts this by itself; it reads the
state the listener writes to RUN/state.json, so it can never disagree with it
for longer than a fraction of a second.

Needs pystray and Pillow. Linux: a desktop with a tray (KDE, Cinnamon, XFCE,
...); on GNOME, install the "AppIndicator and KStatusNotifierItem Support"
extension. If there's no tray, this exits quietly and the rest works as before.

    tray.py            run the icon
    tray.py --pid N    exit when process N (the listener) exits
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import threading
import time

if __package__ in (None, ""):     # run as a file: make the package importable
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from wake_clap.common import IS_LINUX, IS_MAC, IS_WIN, RUN, log

STATE = os.path.join(RUN, "state.json")
PAUSED = os.path.join(RUN, "paused")

# state -> (label, fill colour)
LOOK = {
    "off": ("Clap twice to start", (120, 120, 120)),
    "starting": ("Opening Claude", (150, 110, 220)),
    "switching": ("Switching project", (150, 110, 220)),
    "listen": ("Listening", (40, 120, 230)),
    "recording": ("Recording: speak now", (220, 50, 50)),
    "transcribing": ("Writing down what you said", (230, 160, 20)),
    "sending": ("Thinking", (230, 160, 20)),
    "working": ("Thinking", (230, 160, 20)),
    "speaking": ("Speaking", (40, 170, 90)),
    "paused": ("Paused: claps are ignored", (120, 120, 120)),
    "stopped": ("Wake Clap isn't running", (60, 60, 60)),
}


def pid_alive(pid):
    if not pid:
        return False
    if IS_WIN:
        import ctypes
        h = ctypes.windll.kernel32.OpenProcess(0x1000, False, int(pid))  # QUERY_LIMITED
        if not h:
            return False
        code = ctypes.c_ulong()
        ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(code))
        ctypes.windll.kernel32.CloseHandle(h)
        return code.value == 259                                         # STILL_ACTIVE
    try:
        os.kill(int(pid), 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def read_state(path=STATE, alive=pid_alive):
    """What to show: one of LOOK's keys."""
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return "stopped"
    if not alive(d.get("pid")):
        return "stopped"
    if d.get("paused"):
        return "paused"
    return d.get("state") if d.get("state") in LOOK else "off"


def icon_image(state, size=64):
    """A filled circle in the state's colour; hollow when paused or stopped."""
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    colour = LOOK[state][1]
    pad = size // 8
    box = (pad, pad, size - pad, size - pad)
    if state in ("paused", "stopped"):
        d.ellipse(box, outline=colour + (255,), width=max(2, size // 10))
        if state == "paused":
            w, h = size // 10, size // 3
            for x in (size // 2 - w * 3 // 2, size // 2 + w // 2):
                d.rectangle((x, size // 2 - h // 2, x + w, size // 2 + h // 2),
                            fill=colour + (255,))
    else:
        d.ellipse(box, fill=colour + (255,))
    return img


def set_paused(on):
    if on:
        os.makedirs(RUN, exist_ok=True)
        open(PAUSED, "w").close()
    else:
        try:
            os.remove(PAUSED)
        except FileNotFoundError:
            pass


def open_log():
    if IS_LINUX:
        from wake_clap.wake_claude import open_terminal
        open_terminal(["journalctl", "--user", "-u", "wake-clap", "-f", "-n", "200"])
    elif IS_MAC:
        subprocess.Popen(["open", "-a", "Console",
                          os.path.expanduser("~/Library/Logs/wake-clap.log")])
    else:
        path = os.path.join(RUN, "wake-clap.log")
        if os.path.exists(path):
            os.startfile(path)                                   # noqa: S606


def stop_service(pid=None):
    """Quit: stop the listener so it doesn't come straight back."""
    if IS_LINUX and shutil.which("systemctl"):
        r = subprocess.run(["systemctl", "--user", "stop", "wake-clap"], capture_output=True)
        if r.returncode == 0:
            return
    if IS_MAC:
        plist = os.path.expanduser("~/Library/LaunchAgents/com.wakeclap.plist")
        if os.path.exists(plist):
            subprocess.run(["launchctl", "unload", plist], capture_output=True)
            return
    if pid and pid_alive(pid):
        if IS_WIN:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True)
        else:
            os.kill(int(pid), 15)


def _sni_watcher():
    """A StatusNotifierItem host (KDE, GNOME's AppIndicator extension, ...)."""
    if not shutil.which("gdbus"):
        return False
    r = subprocess.run(["gdbus", "call", "--session", "--dest", "org.freedesktop.DBus",
                        "--object-path", "/org/freedesktop/DBus", "--method",
                        "org.freedesktop.DBus.NameHasOwner", "org.kde.StatusNotifierWatcher"],
                       capture_output=True, text=True, timeout=5)
    return "true" in r.stdout


def _x_tray():
    """An old-style X system tray (XFCE, MATE, ...)."""
    try:
        from Xlib import display
        d = display.Display()
        try:
            atom = d.intern_atom(f"_NET_SYSTEM_TRAY_S{d.get_default_screen()}")
            return d.get_selection_owner(atom) != 0
        finally:
            d.close()
    except Exception:                            # noqa: BLE001 - no X, no tray
        return False


def linux_tray_missing(backend):
    """Why pystray's backend can't show an icon here, or None if it can."""
    try:
        if "appindicator" in backend:
            ok = _sni_watcher()
        else:                                    # xorg and gtk dock into an X tray
            ok = _x_tray()
    except (OSError, subprocess.TimeoutExpired):
        ok = False
    if ok:
        return None
    return ("no tray on this desktop (on GNOME: install the 'AppIndicator and "
            "KStatusNotifierItem Support' extension, plus PyGObject)")


def run(watch_pid=None):
    try:
        import pystray
    except Exception as e:                       # noqa: BLE001 - no tray: not an error
        log(f"tray: not available ({e})")
        return 0
    if IS_LINUX:
        why = linux_tray_missing(pystray.Icon.__module__)
        if why:
            log(f"tray: {why}")
            return 0

    shown = {"state": None}

    def pid_from_state():
        try:
            with open(STATE, encoding="utf-8") as f:
                return json.load(f).get("pid")
        except (OSError, ValueError):
            return None

    menu = pystray.Menu(
        pystray.MenuItem(lambda _: LOOK[shown["state"] or "off"][0], None, enabled=False),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Pause", lambda: set_paused(not os.path.exists(PAUSED)),
                         checked=lambda _: os.path.exists(PAUSED)),
        pystray.MenuItem("Open log", lambda: open_log()),
        pystray.MenuItem("Quit Wake Clap", lambda icon: (stop_service(pid_from_state()),
                                                          icon.stop())),
    )
    icon = pystray.Icon("wake-clap", icon_image("off"), "Wake Clap", menu)

    def follow(icon):
        icon.visible = True
        while True:
            state = read_state()
            if state != shown["state"]:
                shown["state"] = state
                icon.icon = icon_image(state)
                icon.title = f"Wake Clap: {LOOK[state][0]}"
                try:
                    icon.update_menu()
                except Exception:                # noqa: BLE001 - some backends lack it
                    pass
            if watch_pid and not pid_alive(watch_pid):
                icon.stop()
                return
            time.sleep(0.25)

    try:
        icon.run(setup=lambda i: threading.Thread(target=follow, args=(i,), daemon=True).start())
    except Exception as e:                       # noqa: BLE001 - no tray to show it in
        log(f"tray: can't show the icon ({e})")
    return 0


def main():
    p = argparse.ArgumentParser(description="Tray icon for Wake Clap.")
    p.add_argument("--pid", type=int, default=None,
                   help="exit when this process (the listener) exits")
    a = p.parse_args()
    return run(a.pid)


if __name__ == "__main__":
    sys.exit(main())
