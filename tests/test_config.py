"""config.py: the config file and spoken project names."""

import os

import pytest

from wake_clap import config


def test_missing_and_broken_files(tmp_path):
    assert config.load(str(tmp_path / "nope.toml")) == {}
    bad = tmp_path / "bad.toml"
    bad.write_text("[projects\nx = ")
    assert config.load(str(bad)) == {}


def test_projects_expand_paths(tmp_path):
    f = tmp_path / "c.toml"
    f.write_text('[projects]\n"Wake Clap" = "~/code/wake_clap"\nwork = "/srv/work"\n'
                 'bad = 3\n')
    p = config.projects(config.load(str(f)))
    assert p == {"wake clap": os.path.join(os.path.expanduser("~"), "code", "wake_clap"),
                 "work": os.path.abspath("/srv/work")}


def test_path_override(monkeypatch, tmp_path):
    monkeypatch.setenv("WAKE_CLAP_CONFIG", str(tmp_path / "x.toml"))
    assert config.path() == str(tmp_path / "x.toml")


KNOWN = {"wake clap": "/p/wake_clap", "work": "/p/work", "home lab": "/p/lab"}


@pytest.mark.parametrize("said,name", [
    ("open the wake clap project", "wake clap"),
    ("Open the Wake-Clap project.", "wake clap"),
    ("switch to work", "work"),
    ("okay switch over to the work repo please", "work"),
    ("let's work on home lab", "home lab"),
    ("go to my homelab folder", "home lab"),
    ("open wakeclap", "wake clap"),
])
def test_switch_phrases(said, name):
    assert config.match_project(said, KNOWN) == (name, KNOWN[name])


@pytest.mark.parametrize("said", [
    "open the readme", "open the wake clap project and fix the tests",
    "switch to dark mode", "what is the work project about", "work", "",
])
def test_not_switches(said):
    assert config.match_project(said, KNOWN) is None


def test_no_projects_configured():
    assert config.match_project("open the work project", {}) is None


# ─── Settings from the file ──────────────────────────────────────────────────

from wake_clap import clap_detector  # noqa: E402


def opts(cfg, argv=()):
    return clap_detector.parse_args(list(argv), cfg=cfg)


def test_file_settings_become_defaults():
    a = opts({"wake": "both", "silence": 1, "interrupt": True, "speak": False,
              "music-seconds": 5, "projects": {"x": "/x"}})
    assert (a.wake, a.silence, a.interrupt, a.speak, a.music_seconds) == \
        ("both", 1.0, True, False, 5.0)


def test_command_line_wins():
    assert opts({"wake": "both", "silence": 1}, ["--wake", "word"]).wake == "word"
    assert opts({"speak": False}).speak is False
    assert opts({"interrupt": True}, []).interrupt is True


def test_bad_settings_are_skipped_with_a_message(capsys):
    a = opts({"wake": "clapping", "silence": "soon", "interrupt": "yes",
              "nonsense": 1, "folder": "~/code", "action": ""})
    assert (a.wake, a.silence, a.interrupt, a.action) == ("clap", 1.5, False, None)
    out = capsys.readouterr().out
    assert "'wake' must be one of" in out and "'silence' should be a float" in out
    assert "'interrupt' should be true or false" in out and "unknown setting 'nonsense'" in out
    assert "folder" not in out


def test_template_is_valid_toml_and_complete():
    import tomllib
    text = clap_detector.config_template()
    assert tomllib.loads(text) == {"projects": {}}       # all commented out
    import re
    uncommented = "\n".join(line[2:] for line in text.splitlines()
                            if re.match(r"^# [a-z-]+ = ", line))
    assert tomllib.loads(uncommented)                    # each setting parses
    for key in ("wake", "stt", "silence", "speak", "interrupt", "music-seconds", "tray"):
        assert f"# {key} = " in text


def test_clap_patterns(capsys):
    cfg = {"clap-patterns": {"3": "play-pause", "4": "notify-send hi", "2": "x",
                             "9": "next", "five": "next", "5": ""}}
    assert config.clap_patterns(cfg) == {3: "play-pause", 4: "notify-send hi"}
    assert capsys.readouterr().out.count("clap-patterns") == 4
