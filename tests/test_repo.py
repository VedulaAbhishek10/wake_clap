"""Repository hygiene: docs links resolve, and no media or models are committed."""

import glob
import os
import re
import subprocess

import pytest

from conftest import ROOT

DOCS = ["README.md", "CONTRIBUTING.md", "CHANGELOG.md", "packaging/README.md",
        *[os.path.relpath(p, ROOT) for p in glob.glob(os.path.join(ROOT, "docs", "*.md"))]]


@pytest.mark.parametrize("doc", DOCS)
def test_local_links_resolve(doc):
    text = open(os.path.join(ROOT, doc), encoding="utf-8").read()
    broken = []
    for link in re.findall(r"\]\(([^)#\s]+)(?:#[^)]*)?\)", text):
        if re.match(r"[a-z]+:", link):
            continue
        if not os.path.exists(os.path.join(ROOT, os.path.dirname(doc), link)):
            broken.append(link)
    assert not broken, f"{doc}: broken links {broken}"


def test_no_audio_or_models_committed():
    try:
        files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True,
                               text=True, check=True).stdout.split()
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("not a git checkout")
    bad = [f for f in files if re.search(r"\.(mp3|m4a|ogg|opus|flac|onnx|tflite|bin)$", f)
           and not f.startswith("tests/audio/")]
    assert not bad, f"media or model files in git: {bad}"
