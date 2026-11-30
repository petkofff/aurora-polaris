#!/usr/bin/env python3
"""Copy the shared files into every tutor that has a tutor.json (and the test tutor in tests/tutor/):
launcher.py as vocab.py and notebook.py and, for a tutor with a CLAUDE.md, vocab.md and notebook.md
for its CLAUDE.md to import.

Run it after changing any of them. The copies are files, not imports or symlinks: Claude Code only
loads CLAUDE.md imports from outside the tutor's folder after a one-time approval.

A copy that matches no version of its source in git was edited by hand. sync.py leaves those
alone and stops: move the edit into shared/, then run it again (or use --force to overwrite).

  sync.py           write the copies that differ
  sync.py --check   only list them (exit 1 if there are any)
  sync.py --force   also overwrite copies that were edited by hand
"""
import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

SHARED = Path(__file__).resolve().parent
ROOT = SHARED.parent
LAUNCHERS = {"vocab.py": "launcher.py", "notebook.py": "launcher.py"}
GUIDES = {"vocab.md": "vocab.md", "notebook.md": "notebook.md"}   # only for tutors with a CLAUDE.md


def tutors():
    return [SHARED / "tests" / "tutor", *sorted(p.parent for p in ROOT.glob("*/tutor.json"))]


def copies(tutor):
    """{copy name: source name} for one tutor."""
    return {**LAUNCHERS, **(GUIDES if (tutor / "CLAUDE.md").exists() else {})}


def stale():
    """(source, copy) for every copy that's missing or differs from its source."""
    return [(SHARED / src, t / name) for t in tutors() for name, src in copies(t).items()
            if not (t / name).exists() or (t / name).read_bytes() != (SHARED / src).read_bytes()]


def blob(data: bytes) -> str:
    """The git blob id of some content."""
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def versions(src: Path) -> set:
    """Blob ids of every committed version of a source file (empty outside a git checkout)."""
    try:
        out = subprocess.run(["git", "log", "--all", "--format=", "--raw", "--no-abbrev", "--",
                              str(src.relative_to(ROOT))], cwd=ROOT, capture_output=True, text=True,
                             timeout=60, check=True).stdout
    except (OSError, subprocess.SubprocessError):
        return set()
    # Lines look like ":100644 100644 <old blob> <new blob> M\t<path>".
    return {b for line in out.splitlines() if line.startswith(":") for b in line.split()[2:4]}


def edited_by_hand(src: Path, dst: Path) -> bool:
    """True if an existing copy matches neither its source now nor any committed version of it."""
    if not dst.exists():
        return False
    return blob(dst.read_bytes()) not in versions(src) | {blob(src.read_bytes())}


def main(argv):
    if argv not in ([], ["--check"], ["--force"]):
        sys.exit(__doc__)
    todo = stale()
    if argv == ["--check"]:
        for _, dst in todo:
            print(f"differs: {dst.relative_to(ROOT)}")
        if not todo:
            print("All copies are up to date.")
        return 1 if todo else 0
    edited = [] if argv == ["--force"] else [(s, d) for s, d in todo if edited_by_hand(s, d)]
    for src, dst in todo:
        if (src, dst) in edited:
            continue
        shutil.copyfile(src, dst)
        dst.chmod(0o755 if dst.suffix == ".py" else 0o644)
        print(f"copied: {src.relative_to(ROOT)} → {dst.relative_to(ROOT)}")
    for src, dst in edited:
        print(f"edited by hand, left alone: {dst.relative_to(ROOT)} "
              f"(move the edit into {src.relative_to(ROOT)}, or use --force)", file=sys.stderr)
    if not todo:
        print("All copies are up to date.")
    return 1 if edited else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
