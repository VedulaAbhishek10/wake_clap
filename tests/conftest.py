"""Shared test setup: import paths, and the clap score at the end of a run."""

import os
import shutil
import sys
import tempfile

# Never touch the live service's run folder (events, relay socket): point
# common.RUN at a throwaway folder before any project module is imported.
os.environ["WAKE_CLAP_RUN"] = tempfile.mkdtemp(prefix="wake-clap-test-")
# ...and never read the user's real config file.
os.environ["WAKE_CLAP_CONFIG"] = os.path.join(os.environ["WAKE_CLAP_RUN"], "config.toml")

TESTS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TESTS)
for p in (ROOT, TESTS):
    if p not in sys.path:
        sys.path.insert(0, p)

import clap_eval  # noqa: E402

# Filled in by test_clap_audio.py so the score is printed once, at the end.
CLAP_RESULTS = []


def pytest_sessionfinish():
    shutil.rmtree(os.environ["WAKE_CLAP_RUN"], ignore_errors=True)


def pytest_terminal_summary(terminalreporter):
    if not CLAP_RESULTS:
        return
    terminalreporter.section("clap detector on recorded clips")
    for line in clap_eval.report(CLAP_RESULTS):
        terminalreporter.write_line(line)
