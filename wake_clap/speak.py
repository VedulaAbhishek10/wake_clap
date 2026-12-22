#!/usr/bin/env python3
"""Read text aloud with Piper (local neural text-to-speech).

    speak.py FILE        speak the text in FILE (Claude's answer)
    speak.py -t "text"   speak the given text
    speak.py --voice en_US-ryan-high -t "text"   try another voice

The voice: WAKE_CLAP_VOICE, else `voice` in the config file (a name in the
voices folder or a path to a Piper .onnx), else en_GB-alan-medium.

If the answer ends with a "🔊 ..." line (voice_hooks.py asks Claude for one),
only that line is read. Otherwise markdown is turned into something sensible
to hear: code blocks and tables aren't read out (they're on screen), links
read as their text, and long answers are cut short with "the rest is on screen".

Runs with the project's .venv python (piper-tts is installed there).
"""

import os
import re
import shutil
import subprocess
import sys
import warnings

if __package__ in (None, ""):     # run as a file: make the package importable
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from wake_clap.common import DATA  # noqa: E402


warnings.filterwarnings("ignore", category=DeprecationWarning)

DEFAULT_VOICE = "en_GB-alan-medium"
VOICES = os.path.join(DATA, "voices")


def voice_path(name):
    """A voice name (in the voices folder) or a path to a Piper .onnx file."""
    if name.endswith(".onnx") or os.sep in name or "/" in name:
        return os.path.abspath(os.path.expanduser(name))
    return os.path.join(VOICES, name + ".onnx")


def chosen_voice():
    """WAKE_CLAP_VOICE, else `voice` in the config file, else the default."""
    if os.environ.get("WAKE_CLAP_VOICE"):
        return voice_path(os.environ["WAKE_CLAP_VOICE"])
    try:
        from wake_clap import config
        name = config.load().get("voice")
    except Exception:                          # noqa: BLE001 - never stop speech over config
        name = None
    return voice_path(name if isinstance(name, str) and name else DEFAULT_VOICE)


VOICE = chosen_voice()
MAX_CHARS = int(os.environ.get("WAKE_CLAP_SPEAK_MAX", "1200"))


SPOKEN_LINE = re.compile(r"^[ \t>*_]*🔊\uFE0F?[ \t*_:]*(.*)$", re.M)


def spoken_part(md):
    """The text of the last "🔊 ..." line (and the rest of its paragraph), or
    None if the answer has none."""
    matches = list(SPOKEN_LINE.finditer(md))
    if not matches:
        return None
    found = matches[-1]
    rest = md[found.end():].split("\n\n", 1)[0]
    text = re.sub(r"\*\*|__|(?<!\w)[*_]|[*_](?!\w)", "", found.group(1) + " " + rest)
    return text.strip() or None


def for_speech(md):
    t = md.replace("\r", "")
    t = re.sub(r"```.*?(```|$)", "\n(The code is on screen.)\n", t, flags=re.S)
    # Links first, so a line ending in one still gets its pause below.
    t = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", t)       # images
    t = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", t)        # links
    lines, in_table = [], False
    for line in t.split("\n"):
        s = line.strip()
        if s.startswith("|"):
            if not in_table:
                lines.append("(There's a table on screen.)")
            in_table = True
            continue
        in_table = False
        s = re.sub(r"^#{1,6}\s*", "", s)                  # headings
        s = re.sub(r"^[-*+]\s+", "", s)                   # bullets
        s = re.sub(r"^(\d+)[.)]\s+", r"\1: ", s)          # "1. Red" -> "1: Red"
        s = re.sub(r"^>\s?", "", s)                       # quotes
        if re.fullmatch(r"[-*_=]{3,}", s):
            continue
        if s and not re.search(r"[.!?:;,)]$", s):
            s += "."                                      # pause at line ends
        lines.append(s)
    t = " ".join(line for line in lines if line)
    t = re.sub(r"https?://\S+", "a link", t)
    t = re.sub(r"`([^`]*)`", r"\1", t)                    # inline code
    t = re.sub(r"(\*\*|__|\*|_)(?=\S)(.+?)(?<=\S)\1", r"\2", t)  # bold/italic
    # Paths read as their file name: /a/b.py, ~/x/y, ./z/w, src/app/main.py.
    # A bare a/b (and/or, TCP/IP) is left alone.
    t = re.sub(r"(?<![\w./])(?:(?:~|\.{1,2})?/(?:[\w.@-]+/)*|[A-Za-z_.][\w.@-]*/(?:[\w.@-]+/)+)"
               r"([\w.@-]+)", r"\1", t)
    t = re.sub(r"\s+", " ", t).strip()
    if len(t) > MAX_CHARS:
        cut = t[:MAX_CHARS]
        end = max(cut.rfind(". "), cut.rfind("? "), cut.rfind("! "))
        t = (cut[:end + 1] if end > MAX_CHARS // 2 else cut) + " The rest is on screen."
    return t


def speak(text, voice_file=None):
    text = for_speech(spoken_part(text) or text)
    if not text:
        return
    try:
        from piper_tts import PiperVoice     # piper-tts 1.9+
    except ImportError:
        from piper import PiperVoice         # older piper-tts
    voice = PiperVoice.load(voice_file or VOICE)
    rate = voice.config.sample_rate
    if shutil.which("pw-play"):
        player = subprocess.Popen(
            ["pw-play", "--raw", "--rate", str(rate), "--channels", "1",
             "--format", "s16", "-"],
            stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
        try:
            for chunk in voice.synthesize(text):
                player.stdin.write(chunk.audio_int16_bytes)
            player.stdin.close()
            player.wait()
        except (BrokenPipeError, KeyboardInterrupt):
            player.kill()
        return
    # macOS / Windows (and Linux without PipeWire): play through PortAudio.
    import sounddevice as sd
    try:
        with sd.RawOutputStream(samplerate=rate, channels=1, dtype="int16") as out:
            for chunk in voice.synthesize(text):
                out.write(chunk.audio_int16_bytes)
    except KeyboardInterrupt:
        pass


def main():
    argv = sys.argv[1:]
    if argv[:1] in (["-h"], ["--help"]):
        print(__doc__.strip())
        return
    voice = None
    if argv[:1] == ["--voice"] and len(argv) >= 2:
        voice, argv = voice_path(argv[1]), argv[2:]
    if len(argv) >= 2 and argv[0] == "-t":
        text = " ".join(argv[1:])
    elif len(argv) == 1:
        with open(argv[0], encoding="utf-8") as f:
            text = f.read()
    else:
        sys.exit(__doc__)
    speak(text, voice)


if __name__ == "__main__":
    main()
