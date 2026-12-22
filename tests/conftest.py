"""Shared test setup: import paths, and the clap score at the end of a run."""

import os
import sys

TESTS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TESTS)
for p in (ROOT, TESTS):
    if p not in sys.path:
        sys.path.insert(0, p)

import clap_eval  # noqa: E402

# Filled in by test_clap_audio.py so the score is printed once, at the end.
CLAP_RESULTS = []


def pytest_terminal_summary(terminalreporter):
    if not CLAP_RESULTS:
        return
    terminalreporter.section("clap detector on recorded clips")
    for line in clap_eval.report(CLAP_RESULTS):
        terminalreporter.write_line(line)
