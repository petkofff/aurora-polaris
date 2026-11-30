#!/usr/bin/env python3
"""Copy the shared files into every tutor that has a tutor.json (and the test tutor in tests/tutor/):
launcher.py as vocab.py and notebook.py, and vocab.md and notebook.md for its CLAUDE.md to import.

Run it after changing any of them. The copies are files, not imports or symlinks: Claude Code only
loads CLAUDE.md imports from outside the tutor's folder after a one-time approval.

  sync.py           write the copies that differ
  sync.py --check   only list them (exit 1 if there are any)
"""
import shutil
import sys
from pathlib import Path

SHARED = Path(__file__).resolve().parent
ROOT = SHARED.parent
COPIES = {"vocab.py": "launcher.py", "notebook.py": "launcher.py", "vocab.md": "vocab.md", "notebook.md": "notebook.md"}


def tutors():
    return [SHARED / "tests" / "tutor", *sorted(p.parent for p in ROOT.glob("*/tutor.json"))]


def stale():
    """(source, copy) for every copy that's missing or differs from its source."""
    return [(SHARED / src, t / name) for t in tutors() for name, src in COPIES.items()
            if not (t / name).exists() or (t / name).read_bytes() != (SHARED / src).read_bytes()]


def main(argv):
    if argv not in ([], ["--check"]):
        sys.exit(__doc__)
    todo = stale()
    for src, dst in todo:
        if argv:
            print(f"differs: {dst.relative_to(ROOT)}")
        else:
            shutil.copyfile(src, dst)
            dst.chmod(0o755 if dst.suffix == ".py" else 0o644)
            print(f"copied: {src.relative_to(ROOT)} → {dst.relative_to(ROOT)}")
    if not todo:
        print("All copies are up to date.")
    return 1 if argv and todo else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
