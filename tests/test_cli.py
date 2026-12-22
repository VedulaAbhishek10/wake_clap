"""The wake-clap command: dispatch and the service files it writes."""

import plistlib

from wake_clap import __version__, cli


def test_version_and_help(capsys):
    assert cli.main(["--version"]) == 0
    assert capsys.readouterr().out.strip() == __version__
    assert cli.main([]) == 0
    assert "install-service" in capsys.readouterr().out


def test_unknown_command(capsys):
    assert cli.main(["frobnicate"]) == 2
    assert "unknown command" in capsys.readouterr().err


def test_commands_reach_their_modules(monkeypatch):
    from wake_clap import clap_detector, doctor
    seen = []
    monkeypatch.setattr(clap_detector, "main", lambda argv: seen.append(("run", argv)) or 0)
    monkeypatch.setattr(doctor, "main", lambda argv: seen.append(("doctor", argv)) or 0)
    cli.main(["run", "--wake", "both"])
    cli.main(["calibrate"])
    cli.main(["doctor", "--quiet"])
    assert seen == [("run", ["--wake", "both"]), ("run", ["--calibrate"]),
                    ("doctor", ["--quiet"])]


def test_systemd_unit_runs_this_python_and_the_listener():
    unit = cli.systemd_unit(["--wake", "both"])
    line = next(ln for ln in unit.splitlines() if ln.startswith("ExecStart="))
    assert cli.PYTHON in line and "clap_detector.py" in line and line.endswith("--wake both")
    assert "WantedBy=graphical-session.target" in unit


def test_launchd_plist_is_valid():
    d = plistlib.loads(cli.launchd_plist(["--stt", "local"]).encode())
    assert d["Label"] == "com.wakeclap" and d["KeepAlive"] is True
    assert d["ProgramArguments"][0] == cli.PYTHON
    assert d["ProgramArguments"][-2:] == ["--stt", "local"]
