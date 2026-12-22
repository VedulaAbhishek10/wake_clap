# Contributing

Thanks for helping. Wake Clap is small and the bar is simple: it must keep
working hands-free, on Linux, macOS and Windows, without surprising anyone.

## Getting set up

```bash
git clone https://github.com/VedulaAbhishek10/wake_clap.git
cd wake_clap
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt     # the package (editable) + pytest, ruff
.venv/bin/python -m pytest
.venv/bin/ruff check .
```

The tests need no microphone or speaker and run in a few seconds. CI runs
them on Linux, macOS and Windows for every push and pull request.

## Making a change

- One topic per pull request, with tests. The voice loop (`VoiceDriver`) is
  tested against a fake clock, fake key presses and fake hook events: see
  `tests/test_voice_driver.py` for the pattern.
- Changing clap detection? Run the recorded clips before and after
  (`tests/clap_eval.py`, see [development](docs/development.md)) and put both
  scores in the pull request.
- Keep anything that leaves the machine out, unless it's opt-in and
  documented in [privacy](docs/privacy.md).
- Update the docs and `CHANGELOG.md` under "Unreleased".

## Reporting bugs

Use the bug report template, and include the output of `wake-clap doctor` and
the last lines of the log (the template says where to find it).

## Code layout

`wake_clap/` is the package (see [how it works](docs/architecture.md));
`tests/` has the tests and the clip tools; `docs/` the documentation;
`packaging/` release templates.
