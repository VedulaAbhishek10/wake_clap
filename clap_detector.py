#!/usr/bin/env python3
"""The code now lives in wake_clap/. This stub keeps service files written by
older installers (ExecStart=... clap_detector.py) working; run install.sh
again to switch to the new one."""

import os
import runpy
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
runpy.run_module("wake_clap.clap_detector", run_name="__main__")
