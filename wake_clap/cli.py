#!/usr/bin/env python3
"""wake-clap: double clap (or say a wake word) to talk to Claude Code by voice.

    wake-clap run [OPTIONS]        listen in this terminal (options: run --help)
    wake-clap start | stop         start / stop the background service
    wake-clap status               is it running, and what is it doing
    wake-clap install-service      start it at login (systemd, launchd, Startup)
    wake-clap uninstall-service    stop starting it at login
    wake-clap config               edit the settings file (--path, --show)
    wake-clap doctor [--quiet]     check everything, with a fix for each problem
    wake-clap calibrate            print mic levels to tune clap detection
    wake-clap voices               list voices; download-voice NAME gets another
    wake-clap download-voice       get the Piper voice answers are read in
    wake-clap download-music       save the entrance song locally
"""

import os
import shlex
import shutil
import subprocess
import sys

if __package__ in (None, ""):     # run as a file: make the package importable
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from wake_clap import __version__
from wake_clap.common import DATA, IS_LINUX, IS_MAC, IS_WIN, PYTHON, RUN, script

SERVICE = "wake-clap"
VOICE = os.environ.get("WAKE_CLAP_VOICE_NAME", "en_GB-alan-medium")
UNIT = os.path.expanduser("~/.config/systemd/user/wake-clap.service")
PLIST = os.path.expanduser("~/Library/LaunchAgents/com.wakeclap.plist")
MAC_LOG = os.path.expanduser("~/Library/Logs/wake-clap.log")


def _startup_link():
    return os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Start Menu",
                        "Programs", "Startup", "Wake Clap.lnk")


def _pythonw():
    w = os.path.join(os.path.dirname(PYTHON), "pythonw.exe")
    return w if os.path.exists(w) else PYTHON


def _run(cmd, check=False):
    return subprocess.run(cmd, capture_output=True, text=True, check=check)


# ─── Service files ───────────────────────────────────────────────────────────

def systemd_unit(args=()):
    cmd = shlex.join([PYTHON, "-u", *script("clap_detector")[1:], *args])
    return f"""[Unit]
Description=Wake Clap: double clap to talk to Claude Code by voice
After=pipewire.service pipewire-pulse.service graphical-session.target
PartOf=graphical-session.target

[Service]
ExecStart={cmd}
Restart=on-failure
RestartSec=3
Environment=PATH=%h/.local/bin:/usr/local/bin:/usr/bin

[Install]
WantedBy=graphical-session.target
"""


def launchd_plist(args=()):
    from xml.sax.saxutils import escape
    argv = "".join(f"\n        <string>{escape(a)}</string>"
                   for a in [PYTHON, "-u", *script("clap_detector")[1:], *args])
    home = os.path.expanduser("~")
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.wakeclap</string>
    <key>ProgramArguments</key>
    <array>{argv}
    </array>
    <key>EnvironmentVariables</key>
    <dict>
        <key>PATH</key>
        <string>{escape(home)}/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin</string>
    </dict>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <true/>
    <key>StandardOutPath</key>
    <string>{escape(MAC_LOG)}</string>
    <key>StandardErrorPath</key>
    <string>{escape(MAC_LOG)}</string>
</dict>
</plist>
"""


def _ps(command):
    return _run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command])


def install_service(args=()):
    if IS_LINUX:
        os.makedirs(os.path.dirname(UNIT), exist_ok=True)
        with open(UNIT, "w") as f:
            f.write(systemd_unit(args))
        _run(["systemctl", "--user", "daemon-reload"])
        _run(["systemctl", "--user", "enable", SERVICE])
        _run(["systemctl", "--user", "restart", SERVICE])
        print(f"Installed {UNIT}. Logs: journalctl --user -u wake-clap -f")
    elif IS_MAC:
        os.makedirs(os.path.dirname(PLIST), exist_ok=True)
        _run(["launchctl", "unload", PLIST])
        with open(PLIST, "w") as f:
            f.write(launchd_plist(args))
        _run(["launchctl", "load", PLIST])
        print(f"Installed {PLIST}. Logs: tail -f {MAC_LOG}")
        print("macOS asks for Microphone access (and Automation access to Terminal "
              "when Claude first opens): allow both.")
    else:
        target = script("clap_detector")[1]
        arg_str = subprocess.list2cmdline([target, *args]).replace("'", "''")
        _ps(f"$s = New-Object -ComObject WScript.Shell; "
            f"$l = $s.CreateShortcut('{_startup_link()}'); "
            f"$l.TargetPath = '{_pythonw()}'; $l.Arguments = '{arg_str}'; $l.Save()")
        stop()
        start()
        print(f"Added to Startup: {_startup_link()}. Logs: {os.path.join(RUN, 'wake-clap.log')}")
    return 0


def uninstall_service():
    stop()
    if IS_LINUX:
        _run(["systemctl", "--user", "disable", SERVICE])
        path = UNIT
    elif IS_MAC:
        path = PLIST
    else:
        path = _startup_link()
    if os.path.exists(path):
        os.remove(path)
        print(f"Removed {path}")
    return 0


def start():
    if IS_LINUX:
        r = _run(["systemctl", "--user", "start", SERVICE])
    elif IS_MAC:
        r = _run(["launchctl", "load", PLIST])
    else:
        subprocess.Popen([_pythonw(), script("clap_detector")[1]],
                         creationflags=0x08000000)               # CREATE_NO_WINDOW
        return 0
    if r.returncode != 0:
        print(r.stderr.strip() or "couldn't start it: run wake-clap install-service first")
    return r.returncode


def stop():
    from wake_clap import tray
    if IS_LINUX:
        _run(["systemctl", "--user", "stop", SERVICE])
    elif IS_MAC:
        _run(["launchctl", "unload", PLIST])
    else:
        pid = _listener_pid()
        if pid and tray.pid_alive(pid):
            _run(["taskkill", "/F", "/T", "/PID", str(pid)])
    return 0


def _listener_pid():
    import json
    try:
        with open(os.path.join(RUN, "state.json"), encoding="utf-8") as f:
            return json.load(f).get("pid")
    except (OSError, ValueError):
        return None


def service_active():
    if IS_LINUX:
        return _run(["systemctl", "--user", "is-active", SERVICE]).stdout.strip() == "active"
    if IS_MAC:
        return _run(["launchctl", "list", "com.wakeclap"]).returncode == 0
    return False


def status():
    from wake_clap import tray
    state = tray.read_state()
    if state == "stopped" and service_active():
        print(f"Wake Clap {__version__}: running (an older version that doesn't report "
              "its state: run wake-clap install-service to update it)")
        return 0
    print(f"Wake Clap {__version__}: {tray.LOOK[state][0]}")
    if state != "stopped":
        print(f"  listener pid {_listener_pid()}")
    installed = UNIT if IS_LINUX else PLIST if IS_MAC else _startup_link()
    print(f"  starts at login: {'yes' if os.path.exists(installed) else 'no'} ({installed})")
    print(f"  voice and music: {DATA}")
    return 0 if state != "stopped" else 3


def _editor():
    for var in ("VISUAL", "EDITOR"):
        if os.environ.get(var):
            return shlex.split(os.environ[var], posix=not IS_WIN)
    if IS_WIN:
        return ["notepad"]
    if IS_MAC:
        return ["open", "-W", "-t"]
    for ed in ("nano", "vi"):
        if shutil.which(ed):
            return [ed]
    return ["xdg-open"]


def config_cmd(args):
    from wake_clap import clap_detector, config
    path = config.path()
    if "--path" in args:
        print(path)
        return 0
    if "--show" in args:
        cfg = config.load()
        opts = vars(clap_detector.parse_args([], cfg=cfg))
        defaults = vars(clap_detector.parse_args([], cfg={}))
        print(f"# {path}" + ("" if os.path.exists(path) else " (not created yet)"))
        for k in sorted(opts):
            if k in clap_detector.NOT_SETTINGS:
                continue
            mark = "" if opts[k] == defaults[k] else "   # from the config file"
            print(f"{k.replace('_', '-')} = {opts[k]!r}{mark}")
        for name, folder in sorted(config.projects(cfg).items()):
            print(f'project "{name}" = {folder}')
        return 0
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(clap_detector.config_template())
        print(f"Created {path}")
    subprocess.call([*_editor(), path])
    clap_detector.parse_args([], cfg=config.load())      # logs any problems
    print("Saved. Restart to use it: wake-clap stop && wake-clap start")
    return 0


# A few voices to try (their licenses differ: read each voice's MODEL_CARD
# at huggingface.co/rhasspy/piper-voices before using one for anything public).
SUGGESTED = ["en_GB-alan-medium", "en_GB-northern_english_male-medium", "en_GB-cori-high",
             "en_US-ryan-high", "en_US-lessac-medium", "en_US-amy-medium"]


def voices():
    from wake_clap import speak
    folder = speak.VOICES
    have = sorted(f[:-5] for f in os.listdir(folder) if f.endswith(".onnx")) \
        if os.path.isdir(folder) else []
    print(f"Voices in {folder}:")
    for name in have:
        mark = "  (in use)" if speak.voice_path(name) == speak.VOICE else ""
        print(f"  {name}{mark}")
    if speak.VOICE not in [speak.voice_path(n) for n in have]:
        print(f"  in use: {speak.VOICE}" + ("" if os.path.exists(speak.VOICE) else " (missing!)"))
    more = [n for n in SUGGESTED if n not in have]
    if more:
        print("\nOthers to try (wake-clap download-voice NAME, then set voice = \"NAME\"):")
        for n in more:
            print(f"  {n}")
        print("All voices: https://huggingface.co/rhasspy/piper-voices "
              "(licenses differ: check each MODEL_CARD)")
    return 0


def download_voice(name=None):
    name = name or VOICE
    folder = os.path.join(DATA, "voices")
    os.makedirs(folder, exist_ok=True)
    if os.path.exists(os.path.join(folder, name + ".onnx")):
        print(f"{name} is already in {folder}")
        return 0
    try:
        import piper_tts  # noqa: F401
        mod = "piper_tts"
    except ImportError:
        mod = "piper"
    return subprocess.call([PYTHON, "-m", f"{mod}.download_voices", name, "--data-dir", folder])


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    cmd, rest = (argv[0], argv[1:]) if argv else ("--help", [])
    if cmd in ("-h", "--help", "help"):
        print(__doc__.strip())
        return 0
    if cmd in ("-V", "--version"):
        print(__version__)
        return 0
    if cmd == "run":
        from wake_clap import clap_detector
        return clap_detector.main(rest)
    if cmd == "calibrate":
        from wake_clap import clap_detector
        return clap_detector.main(["--calibrate", *rest])
    if cmd == "doctor":
        from wake_clap import doctor
        return doctor.main(rest)
    if cmd == "download-music":
        from wake_clap import entrance
        entrance.download()
        return 0
    if cmd == "download-voice":
        return download_voice(rest[0] if rest else None)
    simple = {"start": start, "stop": stop, "status": status, "voices": voices,
              "uninstall-service": uninstall_service}
    if cmd in simple:
        return simple[cmd]()
    if cmd == "config":
        return config_cmd(rest)
    if cmd == "install-service":
        return install_service(rest[1:] if rest[:1] == ["--"] else rest)
    print(f"unknown command: {cmd}\n\n{__doc__.strip()}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
