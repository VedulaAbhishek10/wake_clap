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
