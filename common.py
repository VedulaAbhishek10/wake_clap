"""What differs between Linux, macOS and Windows, in one place.

Everything else (clap detection, the voice loop, hooks) is the same on all
three; it calls these helpers instead of platform tools directly.
"""

import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
IS_WIN = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"
IS_LINUX = sys.platform.startswith("linux")


def _run_dir():
    if os.environ.get("WAKE_CLAP_RUN"):
        return os.environ["WAKE_CLAP_RUN"]
    if IS_LINUX and os.environ.get("XDG_RUNTIME_DIR"):
        return os.path.join(os.environ["XDG_RUNTIME_DIR"], "wake-clap")
    return os.path.join(tempfile.gettempdir(), "wake-clap")


RUN = _run_dir()
EVENTS = os.path.join(RUN, "events")
LAST_ANSWER = os.path.join(RUN, "last-answer.txt")
FRESH_NEXT = os.path.join(RUN, "fresh-next")   # next clap starts a new conversation
# Unix: a socket file. Windows has no Unix sockets in Python: the relay listens
# on localhost and writes "port token" here; clients must send the token first.
RELAY_SOCK = os.path.join(RUN, "relay.sock")
RELAY_PORT = os.path.join(RUN, "relay.port")

if IS_WIN:
    VENV_PY = os.path.join(HERE, ".venv", "Scripts", "python.exe")
else:
    VENV_PY = os.path.join(HERE, ".venv", "bin", "python")
PYTHON = VENV_PY if os.path.exists(VENV_PY) else sys.executable


def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def log_to_file_if_no_console():
    """pythonw (Windows autostart) has no stdout: write logs to a file instead."""
    if sys.stdout is None or sys.stderr is None:
        os.makedirs(RUN, exist_ok=True)
        f = open(os.path.join(RUN, "wake-clap.log"), "a", buffering=1, encoding="utf-8")
        sys.stdout = sys.stdout or f
        sys.stderr = sys.stderr or f


# ─── Processes ───────────────────────────────────────────────────────────────

_NO_WINDOW = 0x08000000 if IS_WIN else 0   # CREATE_NO_WINDOW


def spawn(cmd, **kw):
    """Start a background process with no window, in its own process group."""
    kw.setdefault("stdout", subprocess.DEVNULL)
    kw.setdefault("stderr", subprocess.DEVNULL)
    if IS_WIN:
        kw["creationflags"] = kw.get("creationflags", 0) | _NO_WINDOW
    else:
        kw["start_new_session"] = True
    return subprocess.Popen(cmd, **kw)


def kill(proc):
    """Stop a process started with spawn(), and anything it started."""
    if proc is None or proc.poll() is not None:
        return
    try:
        if IS_WIN:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                           capture_output=True, creationflags=_NO_WINDOW)
        else:
            os.killpg(proc.pid, 15)
        proc.wait(timeout=2)
    except (ProcessLookupError, OSError, subprocess.TimeoutExpired):
        pass


def run_quiet(cmd, timeout=5):
    """Run a command, return True if it succeeded."""
    try:
        return subprocess.run(cmd, capture_output=True, timeout=timeout,
                              creationflags=_NO_WINDOW).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def applescript_str(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


# ─── Notifications and sounds ────────────────────────────────────────────────

def notify(title, body=""):
    if IS_LINUX and shutil.which("notify-send"):
        spawn(["notify-send", "-a", "Wake Clap", "-i", "audio-input-microphone", title, body])
    elif IS_MAC:
        spawn(["osascript", "-e", f"display notification {applescript_str(body)} "
                                  f"with title {applescript_str('Wake Clap')} "
                                  f"subtitle {applescript_str(title)}"])
    else:
        log(f"{title}: {body}")   # Windows: in the log only


def play_file(path):
    """Play a sound file in the background. Returns the process (or None)."""
    if not os.path.exists(path):
        return None
    if IS_MAC:
        return spawn(["afplay", path])
    if IS_WIN:
        if path.lower().endswith(".wav"):
            import winsound
            winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC)
            return None
        for p in ("mpv", "ffplay"):
            if shutil.which(p):
                return spawn([p, "--no-video", path] if p == "mpv"
                             else [p, "-nodisp", "-autoexit", path])
        return None
    for p in ("pw-play", "paplay"):
        if shutil.which(p):
            return spawn([p, path])
    return None


def chime():
    if IS_WIN:
        import winsound
        winsound.MessageBeep(winsound.MB_ICONASTERISK)
    elif IS_MAC:
        play_file("/System/Library/Sounds/Glass.aiff")
    else:
        play_file("/usr/share/sounds/freedesktop/stereo/message.oga")


# ─── The relay (types keys into Claude) ──────────────────────────────────────

def type_keys(data):
    """Type bytes into Claude through claude_relay.py. False if it isn't running.
    Empty data just checks that it's running."""
    try:
        if IS_WIN:
            with open(RELAY_PORT) as f:
                port, token = f.read().split()
            with socket.create_connection(("127.0.0.1", int(port)), timeout=2) as s:
                s.sendall(token.encode() + b"\n" + data)
        else:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
                s.settimeout(2)
                s.connect(RELAY_SOCK)
                s.sendall(data)
        return True
    except (OSError, ValueError):
        return False


def session_alive():
    return os.path.exists(RELAY_PORT if IS_WIN else RELAY_SOCK) and type_keys(b"")
