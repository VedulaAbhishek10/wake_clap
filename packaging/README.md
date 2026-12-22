# Releasing Wake Clap

## PyPI (`pipx install wake-clap`)

1. Bump `__version__` in `wake_clap/__init__.py`, add a CHANGELOG entry, tag `vX.Y.Z`.
2. `uv build` (or `python -m build`): makes `dist/*.whl` and `dist/*.tar.gz`.
3. `uvx twine upload dist/*` (needs a PyPI account and API token).

Then on any platform:

```bash
pipx install wake-clap
wake-clap download-voice
wake-clap install-service
```

## Homebrew (macOS)

`homebrew/wake-clap.rb` is a formula template for a tap. It needs the PyPI
release (its URL and sha256) and `brew update-python-resources` to fill in
the dependencies; the steps are at the top of the file.

## winget (Windows)

winget installs programs from an installer (`.exe`, `.msi` or a portable
`.zip`), not from PyPI. Until Wake Clap ships one (for example built with
PyInstaller), Windows users install it with `pipx install wake-clap`, or
with `install.ps1` from a clone. When there is an installer, a manifest is
generated with `wingetcreate new <installer URL>` and submitted to
github.com/microsoft/winget-pkgs.
