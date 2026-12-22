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


def test_config_path_and_show(tmp_path, monkeypatch, capsys):
    cfg = tmp_path / "config.toml"
    monkeypatch.setenv("WAKE_CLAP_CONFIG", str(cfg))
    assert cli.main(["config", "--path"]) == 0
    assert capsys.readouterr().out.strip() == str(cfg)
    cfg.write_text('wake = "both"\nsilence = 1\n[projects]\nwork = "/w"\n')
    cli.main(["config", "--show"])
    out = capsys.readouterr().out
    assert "wake = 'both'   # from the config file" in out
    assert "silence = 1.0   # from the config file" in out
    assert "ratio = 8.0\n" in out and 'project "work"' in out


def test_config_creates_the_template_and_opens_it(tmp_path, monkeypatch):
    cfg = tmp_path / "sub" / "config.toml"
    monkeypatch.setenv("WAKE_CLAP_CONFIG", str(cfg))
    opened = []
    monkeypatch.setattr(cli.subprocess, "call", lambda cmd: opened.append(cmd) or 0)
    monkeypatch.setenv("EDITOR", "myeditor --wait")
    assert cli.main(["config"]) == 0
    assert opened == [["myeditor", "--wait", str(cfg)]]
    assert "# wake = \"clap\"" in cfg.read_text()


def test_voices_and_download_voice(monkeypatch, tmp_path, capsys):
    from wake_clap import speak
    monkeypatch.setattr(speak, "VOICES", str(tmp_path))
    monkeypatch.setattr(cli, "DATA", str(tmp_path.parent))
    (tmp_path / "en_GB-alan-medium.onnx").write_bytes(b"x")
    monkeypatch.setattr(speak, "VOICE", str(tmp_path / "en_GB-alan-medium.onnx"))
    cli.main(["voices"])
    out = capsys.readouterr().out
    assert "en_GB-alan-medium  (in use)" in out and "en_US-ryan-high" in out
    calls = []
    monkeypatch.setattr(cli.subprocess, "call", lambda cmd: calls.append(cmd) or 0)
    monkeypatch.setattr(cli.os.path, "exists", lambda p: False)
    cli.main(["download-voice", "en_US-ryan-high"])
    assert calls and calls[0][-3] == "en_US-ryan-high"
