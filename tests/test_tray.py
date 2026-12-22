"""tray.py: what the icon shows, without a display."""

import json
import os

import pytest

from wake_clap import tray


def write(path, **d):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(d, f)


def test_states(tmp_path):
    p = str(tmp_path / "state.json")
    alive = lambda pid: pid == 42                       # noqa: E731
    assert tray.read_state(p, alive) == "stopped"       # no file yet
    write(p, state="recording", paused=False, pid=42)
    assert tray.read_state(p, alive) == "recording"
    write(p, state="working", paused=True, pid=42)
    assert tray.read_state(p, alive) == "paused"
    write(p, state="speaking", paused=False, pid=7)     # listener died
    assert tray.read_state(p, alive) == "stopped"
    write(p, state="nonsense", pid=42)
    assert tray.read_state(p, alive) == "off"
    with open(p, "w") as f:
        f.write("{half a fi")
    assert tray.read_state(p, alive) == "stopped"


def test_this_process_is_alive_and_a_dead_one_is_not():
    assert tray.pid_alive(os.getpid())
    assert not tray.pid_alive(None)
    assert not tray.pid_alive(2 ** 22 + 12345)


@pytest.mark.parametrize("state", list(tray.LOOK))
def test_every_state_has_an_icon(state):
    img = tray.icon_image(state)
    assert img.size == (64, 64)
    opaque = sum(1 for a in img.getchannel("A").tobytes() if a > 0)
    assert 200 < opaque < 64 * 64


def test_states_look_different():
    shades = {tray.LOOK[s][1] for s in ("off", "listen", "recording", "working", "speaking")}
    assert len(shades) == 5


def test_pause_flag(tmp_path, monkeypatch):
    monkeypatch.setattr(tray, "RUN", str(tmp_path))
    monkeypatch.setattr(tray, "PAUSED", str(tmp_path / "paused"))
    tray.set_paused(True)
    assert os.path.exists(tmp_path / "paused")
    tray.set_paused(False)
    tray.set_paused(False)
    assert not os.path.exists(tmp_path / "paused")


def test_tray_and_listener_agree_on_files():
    from wake_clap import clap_detector
    assert tray.STATE == clap_detector.STATE
    assert tray.PAUSED == clap_detector.PAUSED


def test_linux_tray_detection_follows_the_backend(monkeypatch):
    monkeypatch.setattr(tray, "_sni_watcher", lambda: True)
    monkeypatch.setattr(tray, "_x_tray", lambda: False)
    assert tray.linux_tray_missing("pystray._appindicator") is None
    assert "GNOME" in tray.linux_tray_missing("pystray._xorg")
    monkeypatch.setattr(tray, "_x_tray", lambda: True)
    assert tray.linux_tray_missing("pystray._gtk") is None
