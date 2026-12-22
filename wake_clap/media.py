"""Control whatever is playing: play-pause, next, previous (clap patterns)."""

import re
import shutil
import subprocess

from wake_clap.common import IS_LINUX, IS_MAC, IS_WIN, log, run_quiet

ACTIONS = ("play-pause", "next", "previous")
_MPRIS = {"play-pause": "PlayPause", "next": "Next", "previous": "Previous"}
_MAC = {"play-pause": "playpause", "next": "next track", "previous": "previous track"}
_WIN_VK = {"play-pause": 0xB3, "next": 0xB0, "previous": 0xB1}


def _mpris_players():
    try:
        out = subprocess.run(
            ["dbus-send", "--session", "--print-reply", "--dest=org.freedesktop.DBus",
             "/org/freedesktop/DBus", "org.freedesktop.DBus.ListNames"],
            capture_output=True, text=True, timeout=3).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []
    return re.findall(r'"(org\.mpris\.MediaPlayer2\.[^"]+)"', out)


def control(action):
    """True if a player was told to do it."""
    if action not in ACTIONS:
        raise ValueError(action)
    if IS_LINUX:
        if shutil.which("playerctl"):
            return run_quiet(["playerctl", action])
        players = _mpris_players()
        if not players:
            log("media: nothing is playing")
            return False
        return run_quiet(["dbus-send", "--session", "--type=method_call",
                          f"--dest={players[0]}", "/org/mpris/MediaPlayer2",
                          f"org.mpris.MediaPlayer2.Player.{_MPRIS[action]}"])
    if IS_MAC:
        script = "\n".join(
            f'if application "{app}" is running then tell application "{app}" to {_MAC[action]}'
            for app in ("Spotify", "Music"))
        return run_quiet(["osascript", "-e", script])
    if IS_WIN:
        import ctypes
        vk = _WIN_VK[action]
        ctypes.windll.user32.keybd_event(vk, 0, 0, 0)
        ctypes.windll.user32.keybd_event(vk, 0, 2, 0)            # KEYEVENTF_KEYUP
        return True
    return False
