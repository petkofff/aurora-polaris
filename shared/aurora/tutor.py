"""A tutor's setup: its folder, its launcher and its language, read from tutor.json."""
import importlib
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

LANGUAGES = Path(__file__).resolve().parent.parent / "languages"
TOOLS = ("vocab", "notebook")


@dataclass(frozen=True)
class Tutor:
    dir: Path        # the tutor's folder: learner/ and .notebook-token live here
    launcher: Path   # the script that was run (./vocab.py, ./notebook.py)
    lang: str        # language code, e.g. "es"; names shared/languages/<lang>.json
    language: str    # language name in English, e.g. "Spanish"


def _read(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        sys.exit(f"error: {path} not found")
    except ValueError as e:
        sys.exit(f"error: {path} isn't valid JSON: {e}")
    if not isinstance(data, dict):
        sys.exit(f"error: {path} must hold a JSON object")
    return data


def load(launcher, languages: Path = LANGUAGES) -> Tutor:
    launcher = Path(launcher).resolve()
    config = launcher.parent / "tutor.json"
    lang = _read(config).get("language")
    if not isinstance(lang, str) or not re.fullmatch(r"[a-z]{2,3}", lang):
        sys.exit(f'error: {config} needs "language": a language code like "es"')
    name = _read(languages / f"{lang}.json").get("name")
    if not isinstance(name, str) or not name.strip():
        sys.exit(f'error: {languages / (lang + ".json")} needs "name", e.g. "Spanish"')
    return Tutor(launcher.parent, launcher, lang, name.strip())


def run(launcher) -> int:
    """Run the tool named after the launcher (vocab.py → aurora.vocab) for the tutor in its folder."""
    tool = Path(launcher).stem
    if tool not in TOOLS:
        sys.exit(f"error: no shared tool called '{tool}' (there are: {', '.join(TOOLS)})")
    return importlib.import_module(f"aurora.{tool}").main(load(launcher)) or 0
