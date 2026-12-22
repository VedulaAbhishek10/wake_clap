"""Wake Clap's config file: ~/.config/wake-clap/config.toml (Linux),
~/Library/Application Support/wake-clap/config.toml (macOS),
%APPDATA%\\wake-clap\\config.toml (Windows). WAKE_CLAP_CONFIG overrides the path.

    [projects]                      # say "open the wake clap project"
    "wake clap" = "~/code/wake_clap"
    work = "~/work/main-repo"
"""

import difflib
import os
import re

from wake_clap.common import IS_MAC, IS_WIN, log


def path():
    if os.environ.get("WAKE_CLAP_CONFIG"):
        return os.environ["WAKE_CLAP_CONFIG"]
    if IS_WIN:
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    elif IS_MAC:
        base = os.path.expanduser("~/Library/Application Support")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, "wake-clap", "config.toml")


def load(file=None):
    """The config as a dict; {} when there's none or it can't be read."""
    file = file or path()
    try:
        import tomllib
    except ImportError:                        # Python < 3.11
        return {}
    try:
        with open(file, "rb") as f:
            return tomllib.load(f)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as e:
        log(f"config: can't read {file}: {e}")
        return {}


def _norm(s):
    s = s.lower().replace("'", "").replace("\u2019", "").replace("_", " ").replace("-", " ")
    s = re.sub(r"[^\w\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def projects(cfg=None):
    """Spoken name (normalized) -> absolute folder."""
    cfg = load() if cfg is None else cfg
    out = {}
    for name, folder in (cfg.get("projects") or {}).items():
        if isinstance(folder, str):
            out[_norm(name)] = os.path.abspath(os.path.expanduser(folder))
    return out


def clap_patterns(cfg=None):
    """[clap-patterns]: {claps: action}, for 3 to 6 claps (2 opens Claude)."""
    cfg = load() if cfg is None else cfg
    out = {}
    for key, action in (cfg.get("clap-patterns") or {}).items():
        try:
            n = int(key)
        except ValueError:
            n = 0
        if not 3 <= n <= 6 or not isinstance(action, str) or not action.strip():
            log(f"config: clap-patterns: '{key}' should be 3 to 6 claps with an action")
            continue
        out[n] = action.strip()
    return out


SWITCH = re.compile(
    r"^(?:(?:ok(?:ay)?|hey|so|now|please|can you|could you|let'?s)\s+)*"
    r"(?:open|switch(?: over)? to|go to|change to|move to|work on|load|jump to)\s+"
    r"(?:(?:the|my)\s+)?(?P<name>.+?)"
    r"(?:\s+(?:project|folder|repo|repository|directory|codebase))?(?:\s+please)?$")


def match_project(said, known):
    """(name, folder) if `said` asks to open a configured project, else None.
    Only configured names count, so "open the readme" still goes to Claude."""
    m = SWITCH.match(_norm(said))
    if not m or not known:
        return None
    name = m.group("name")
    if name in known:
        return name, known[name]
    close = difflib.get_close_matches(name, list(known), n=1, cutoff=0.8)
    return (close[0], known[close[0]]) if close else None
