#!/usr/bin/env python3
"""The entrance: when a double clap opens Claude, play AC/DC's "Back In
Black" and say "Welcome back sir. Initializing all systems."

The music plays while Claude starts up, then stops before the mic starts
listening (music would ruin dictation). Where it comes from, first that works:

    1. --music FILE      a local audio file
    2. Spotify           the desktop app, if it's installed (account needed)
    3. YouTube, hidden   mpv (or yt-dlp + ffplay) plays just the audio
    4. YouTube, browser  opens a tab; can't be stopped automatically, so pause
                         it yourself before talking

Try it on its own:
    entrance.py                     # whole thing, 12 s of music
    entrance.py --source youtube    # one source only
    entrance.py --no-music          # just the greeting
"""

import argparse
import datetime
import os
import random
import shutil
import subprocess
import sys
import threading
import time
import webbrowser

if __package__ in (None, ""):     # run as a file: make the package importable
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from wake_clap.common import (DATA, IS_LINUX, IS_MAC, IS_WIN, PYTHON, RUN, applescript_str,
                    kill, log, play_file, run_quiet, script, spawn)

MUSIC_LOG = os.path.join(RUN, "music.log")   # what the YouTube player said

SPOTIFY_TRACK = "spotify:track:08mG3Y1vljYA6bvDt4Wqkj"   # AC/DC - Back In Black
YOUTUBE_ID = "pAgnJDJN4VA"                              # official video
START_AT = 6            # seconds into the song: straight to the riff
GREETING = "Welcome back sir. Initializing all systems."
SOURCES = ("auto", "file", "spotify", "youtube", "browser")
# Used when it exists: made by `entrance.py --download`, or put your own here.
LOCAL_SONG = os.path.join(DATA, "music", "back-in-black.mp3")
CLIP_SECONDS = 60


# ─── Spotify desktop app ─────────────────────────────────────────────────────

MPRIS = ["dbus-send", "--session", "--type=method_call", "--print-reply",
         "--dest=org.mpris.MediaPlayer2.spotify", "/org/mpris/MediaPlayer2"]


def _spotify_running_linux():
    try:
        out = subprocess.run(
            ["dbus-send", "--session", "--print-reply", "--dest=org.freedesktop.DBus",
             "/org/freedesktop/DBus", "org.freedesktop.DBus.NameHasOwner",
             "string:org.mpris.MediaPlayer2.spotify"],
            capture_output=True, text=True, timeout=3).stdout
        return "boolean true" in out
    except (OSError, subprocess.TimeoutExpired):
        return False


def _spotify_launcher_linux():
    if shutil.which("spotify"):
        return ["spotify"]
    if shutil.which("flatpak") and run_quiet(["flatpak", "info", "com.spotify.Client"]):
        return ["flatpak", "run", "com.spotify.Client"]
    return None


def _spotify_mac_app():
    for d in ("/Applications", os.path.expanduser("~/Applications")):
        if os.path.isdir(os.path.join(d, "Spotify.app")):
            return True
    return False


def _spotify_win_exe():
    for p in (os.path.expandvars(r"%APPDATA%\Spotify\Spotify.exe"),
              os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WindowsApps\Spotify.exe")):
        if os.path.exists(p):
            return p
    return None


def spotify_installed():
    if IS_LINUX:
        return shutil.which("dbus-send") and (_spotify_running_linux()
                                              or _spotify_launcher_linux())
    if IS_MAC:
        return _spotify_mac_app()
    if IS_WIN:
        return _spotify_win_exe() is not None
    return False


def _win_media_key(vk):
    import ctypes
    ctypes.windll.user32.keybd_event(vk, 0, 0, 0)
    ctypes.windll.user32.keybd_event(vk, 0, 2, 0)   # KEYEVENTF_KEYUP


def spotify_play():
    """Start Back In Black in the Spotify app. Blocks a few seconds if
    Spotify has to start first. Returns True if it's playing."""
    if IS_LINUX:
        if not _spotify_running_linux():
            launcher = _spotify_launcher_linux()
            if not launcher:
                return False
            spawn(launcher)
            for _ in range(40):            # up to ~10 s to start
                time.sleep(0.25)
                if _spotify_running_linux():
                    break
            else:
                return False
            time.sleep(1.0)                # let it finish loading
        if not run_quiet(MPRIS + ["org.mpris.MediaPlayer2.Player.OpenUri",
                                  f"string:{SPOTIFY_TRACK}"]):
            return False
        time.sleep(0.8)
        run_quiet(MPRIS + ["org.mpris.MediaPlayer2.Player.Seek",
                           f"int64:{START_AT * 1_000_000}"])
        return True
    if IS_MAC:
        return run_quiet(["osascript", "-e",
                          f'tell application "Spotify"\n'
                          f'  play track {applescript_str(SPOTIFY_TRACK)}\n'
                          f'  delay 1\n'
                          f'  set player position to {START_AT}\n'
                          f'end tell'], timeout=15)
    if IS_WIN:
        # Opening the track's link shows it in Spotify; the media key plays it.
        # (Untested on Windows.)
        if not _spotify_win_exe():
            return False
        try:
            running = "spotify.exe" in subprocess.run(
                ["tasklist", "/FI", "IMAGENAME eq Spotify.exe", "/NH"],
                capture_output=True, text=True, timeout=5,
                creationflags=0x08000000).stdout.lower()
        except (OSError, subprocess.TimeoutExpired):
            running = False
        os.startfile(SPOTIFY_TRACK)
        time.sleep(2.0 if running else 6.0)
        _win_media_key(0xB3)               # VK_MEDIA_PLAY_PAUSE
        return True
    return False


def spotify_pause():
    if IS_LINUX:
        run_quiet(MPRIS + ["org.mpris.MediaPlayer2.Player.Pause"])
    elif IS_MAC:
        run_quiet(["osascript", "-e",
                   'if application "Spotify" is running then tell application "Spotify" to pause'])
    elif IS_WIN:
        _win_media_key(0xB2)               # VK_MEDIA_STOP: Spotify pauses


# ─── YouTube ─────────────────────────────────────────────────────────────────

YOUTUBE_URL = f"https://www.youtube.com/watch?v={YOUTUBE_ID}"


def _yt_dlp():
    """The yt-dlp in .venv (kept current by the installer; YouTube changes
    often and old versions get refused), else the system's."""
    venv = os.path.join(os.path.dirname(PYTHON), "yt-dlp.exe" if IS_WIN else "yt-dlp")
    return venv if os.path.exists(venv) else shutil.which("yt-dlp")


def youtube_hidden_possible():
    return bool(shutil.which("mpv") or (_yt_dlp() and shutil.which("ffplay")))


def youtube_hidden_play():
    """Play the audio only, no window. Returns the player process, or None."""
    os.makedirs(RUN, exist_ok=True)
    out = open(MUSIC_LOG, "w")
    if shutil.which("mpv"):
        ytdl = [f"--script-opts=ytdl_hook-ytdl_path={_yt_dlp()}"] if _yt_dlp() else []
        return spawn(["mpv", *ytdl, "--no-video", "--input-terminal=no", "--term-osd=no",
                      "--msg-level=all=warn,cplayer=info", f"--start={START_AT}",
                      YOUTUBE_URL], stdout=out, stderr=out)
    if _yt_dlp() and shutil.which("ffplay"):
        try:
            url = subprocess.run([_yt_dlp(), "-f", "bestaudio", "-g", YOUTUBE_URL],
                                 capture_output=True, text=True, timeout=20,
                                 creationflags=0x08000000 if IS_WIN else 0
                                 ).stdout.strip().splitlines()
        except (OSError, subprocess.TimeoutExpired):
            return None
        if url:
            return spawn(["ffplay", "-nodisp", "-autoexit", "-loglevel", "warning",
                          "-ss", str(START_AT), url[0]], stdout=out, stderr=out)
    return None


# ─── Greeting ────────────────────────────────────────────────────────────────

def say(text, voice="system"):
    """Say text out loud. "system": the computer's own voice; "piper": the
    voice Claude's answers are read in. Returns the process (or None)."""
    if voice == "piper":
        return spawn([*script("speak"), "-t", text])
    if IS_MAC:
        return spawn(["say", "-v", "Daniel", "-r", "180", text])
    if IS_WIN:
        t = text.replace("'", "''")
        return spawn(["powershell", "-NoProfile", "-Command",
                      "Add-Type -AssemblyName System.Speech; "
                      "(New-Object System.Speech.Synthesis.SpeechSynthesizer)"
                      f".Speak('{t}')"])
    if shutil.which("spd-say"):
        return spawn(["spd-say", "-w", "-l", "en", text])
    for tts in ("espeak-ng", "espeak"):
        if shutil.which(tts):
            return spawn([tts, "-v", "en-gb", "-s", "160", text])
    return None


# ─── The whole thing ─────────────────────────────────────────────────────────

class Entrance:
    """start() returns at once; music and greeting run in the background.
    Call stop() before listening; done() tells you when it's safe to."""

    def __init__(self, source="auto", music_file=None, seconds=12.0,
                 music=True, greeting=True, voice="system", chooser=None):
        self.source = source
        self.chooser = chooser         # picks a song each time ([entrance] in the config)
        self.fixed_file = music_file
        self.music_file = self._song()
        self.seconds = seconds
        self.music = music
        self.greeting = greeting
        self.voice = voice
        self.started = 0.0
        self.playing = None        # "file" | "spotify" | "youtube" | "browser" | None
        self.player = None         # process for file / hidden YouTube
        self.speaker = None
        self.lock = threading.Lock()
        self.stopped = True

    def _song(self):
        song = self.fixed_file or (self.chooser() if self.chooser else None)
        if not song and os.path.exists(LOCAL_SONG):
            song = LOCAL_SONG          # already starts at the riff
        return song

    def start(self):
        self.music_file = self._song()
        if self.music_file and self.music_file != LOCAL_SONG:
            log(f"entrance song: {os.path.basename(self.music_file)}")
        self.started = time.monotonic()
        self.stopped = False
        self.playing = None
        if self.music:
            threading.Thread(target=self._music, daemon=True).start()
        if self.greeting:
            threading.Thread(target=self._greet, daemon=True).start()

    def _greet(self):
        time.sleep(1.5 if self.music else 0)   # let the riff kick in first
        if not self.stopped:
            self.speaker = say(GREETING, self.voice)

    def _music(self):
        order = ["file", "spotify", "youtube", "browser"] if self.source == "auto" \
            else [self.source]
        for src in order:
            if self.stopped:
                return
            proc, ok = None, False
            if src == "file":
                if self.music_file:
                    proc = play_file(self.music_file)
                    ok = proc is not None or IS_WIN
            elif src == "spotify":
                ok = bool(spotify_installed()) and spotify_play()
            elif src == "youtube":
                # YouTube sometimes refuses the stream (403): try again.
                for _ in range(3 if youtube_hidden_possible() else 0):
                    proc = youtube_hidden_play()
                    ok = proc is not None and self._keeps_playing(proc)
                    if ok or proc is None or self.stopped:
                        break
                    time.sleep(1.5)
            elif src == "browser":
                ok = webbrowser.open(f"{YOUTUBE_URL}&t={START_AT}s")
            if ok:
                with self.lock:
                    self.player, self.playing = proc, src
                    late = self.stopped
                log(f"entrance music: {src}")
                if late:               # stop() came while we were starting it
                    self._stop_music()
                return
        log("entrance music: no source worked")

    def _keeps_playing(self, proc):
        """The player needs a few seconds to find the song. If it gives up
        (YouTube changed, no network), try the next source instead."""
        end = time.monotonic() + 8
        while time.monotonic() < end and not self.stopped:
            if proc.poll() is not None:
                log(f"YouTube player quit (exit {proc.returncode}), see {MUSIC_LOG}")
                return False
            time.sleep(0.2)
        return True

    def until(self):
        """When the music should stop (monotonic time)."""
        return self.started + (self.seconds if self.music else 0)

    def busy(self, now):
        """Still in the entrance: music time not up, or still greeting."""
        if self.stopped:
            return False
        if self.music and now < self.until():
            return True
        return self.speaker is not None and self.speaker.poll() is None

    def stop(self):
        self.stopped = True
        self._stop_music()

    def _stop_music(self):
        with self.lock:
            src, proc = self.playing, self.player
            self.playing, self.player = None, None
        if src == "spotify":
            spotify_pause()
        elif src == "file" and IS_WIN and proc is None:
            import winsound
            winsound.PlaySound(None, 0)
        elif proc is not None:
            kill(proc)
        elif src == "browser":
            log("entrance music is in a browser tab: pause it yourself")


def add_args(p):
    """The entrance options, shared with clap_detector.py."""
    g = p.add_argument_group("entrance (when a clap opens Claude)")
    g.add_argument("--no-music", dest="music", action="store_false",
                   help="don't play Back In Black")
    g.add_argument("--no-greeting", dest="greeting", action="store_false",
                   help="don't say 'Welcome back sir'")
    g.add_argument("--music-source", choices=SOURCES, default="auto",
                   help="where the music comes from (default: auto, first that works: "
                        "--music file, Spotify app, YouTube hidden, YouTube in browser)")
    g.add_argument("--music-file", default=None, help="play this audio file instead")
    g.add_argument("--music-seconds", type=float, default=12.0,
                   help="how long the music plays before the mic listens (default 12)")
    g.add_argument("--greeting-voice", choices=("system", "piper"), default="system",
                   help="system: the computer's own voice (default); "
                        "piper: the voice answers are read in")


def from_args(a):
    def chooser():
        from wake_clap import config
        return choose_song(config.load().get("entrance"))
    return Entrance(source=a.music_source, music_file=a.music_file, seconds=a.music_seconds,
                    music=a.music, greeting=a.greeting, voice=a.greeting_voice, chooser=chooser)


AUDIO = (".mp3", ".m4a", ".ogg", ".opus", ".flac", ".wav", ".aac")
SLOTS = (("night", 0, 5), ("morning", 5, 12), ("afternoon", 12, 17),
         ("evening", 17, 22), ("night", 22, 24))


def time_slot(hour):
    return next(name for name, lo, hi in SLOTS if lo <= hour < hi)


def _files(entry):
    """A file, a folder of songs, or a list of either -> existing audio files."""
    entries = entry if isinstance(entry, list) else [entry]
    out = []
    for e in entries:
        if not isinstance(e, str):
            continue
        p = os.path.abspath(os.path.expanduser(e))
        if os.path.isdir(p):
            out += sorted(os.path.join(p, f) for f in os.listdir(p) if f.lower().endswith(AUDIO))
        elif os.path.isfile(p):
            out.append(p)
        else:
            log(f"entrance: no such song: {e}")
    return out


def choose_song(cfg, now=None, rng=random):
    """The song for this entrance from [entrance]: the time of day's choice if
    set (morning 5-12, afternoon 12-17, evening 17-22, night 22-5), else one
    of `songs`. None: the default (Back In Black)."""
    if not isinstance(cfg, dict):
        return None
    now = now or datetime.datetime.now()
    for key in (time_slot(now.hour), "songs"):
        files = _files(cfg[key]) if key in cfg else []
        if files:
            return rng.choice(files)
    return None


def download():
    """Save the first minute from the riff on as music/back-in-black.mp3, so
    the music starts at once and doesn't depend on YouTube. Needs yt-dlp and
    ffmpeg. For your own use: YouTube's terms don't allow downloading."""
    ytdlp = _yt_dlp()
    if not ytdlp or not shutil.which("ffmpeg"):
        raise SystemExit("needs yt-dlp and ffmpeg")
    os.makedirs(os.path.dirname(LOCAL_SONG), exist_ok=True)
    base = os.path.splitext(LOCAL_SONG)[0]
    for _attempt in range(3):             # YouTube sometimes refuses (403)
        r = subprocess.run([ytdlp, "-q", "--no-warnings", "-f", "bestaudio",
                            "--download-sections", f"*{START_AT}-{START_AT + CLIP_SECONDS}",
                            "-x", "--audio-format", "mp3", "--audio-quality", "2",
                            "--force-overwrites", "-o", base + ".%(ext)s", YOUTUBE_URL])
        if r.returncode == 0 and os.path.exists(LOCAL_SONG):
            print(f"saved {LOCAL_SONG}")
            return
        time.sleep(2)
    raise SystemExit("download failed (YouTube refused it); try again in a minute")


def main():
    p = argparse.ArgumentParser(description="Play the entrance on its own, to try it.")
    add_args(p)
    p.add_argument("--download", action="store_true",
                   help=f"save the song to {LOCAL_SONG} and exit")
    a = p.parse_args()
    if a.download:
        download()
        return
    e = from_args(a)
    e.start()
    try:
        while e.busy(time.monotonic()):
            time.sleep(0.1)
    except KeyboardInterrupt:
        pass
    e.stop()


if __name__ == "__main__":
    main()
