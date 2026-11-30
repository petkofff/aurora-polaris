#!/usr/bin/env python3
"""Runs a shared tool (shared/aurora/<this file's name>) for the tutor in this folder.

Every tutor's vocab.py and notebook.py is a copy of shared/launcher.py, set up by the tutor's
tutor.json. Edit shared/launcher.py and run shared/sync.py; a test fails when a copy differs.
"""
import sys
from pathlib import Path

here = Path(__file__).resolve()
root = next((p for p in here.parents if (p / "shared" / "aurora").is_dir()), None)
if root is None:
    sys.exit("error: can't find shared/aurora in a parent folder of this tutor")
sys.path.insert(0, str(root / "shared"))
from aurora.tutor import run  # noqa: E402

sys.exit(run(here))
