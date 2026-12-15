"""Old project names stay out of the tracked tree.

The project moved to open-experiments/open-telco-harness. These checks fail
if any tracked text file still names the old owner or the old repository, or
uses the old title outside a naming note that says it is the former name.

Every needle is built from fragments, so this file never matches itself.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from tools.tests.conftest import REPO_ROOT

OLD_OWNER = "ravi" + "sharma5"
OLD_REPO = "otel-telco-" + "blueprints"
OLD_TITLE = "production " + "blueprints"
NOTE_WORD = "former" + "ly"


def _tracked():
    out = subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return [p for p in out.split("\0") if p]


def _texts():
    for path in _tracked():
        full = REPO_ROOT / path
        if not full.is_file():
            continue
        data = full.read_bytes()
        if b"\0" in data:
            continue
        yield path, data.decode("utf-8", errors="ignore")


def test_no_old_owner_or_repo_name():
    hits = []
    for path, text in _texts():
        for lineno, line in enumerate(text.splitlines(), 1):
            if OLD_OWNER in line or OLD_REPO in line:
                hits.append(f"{path}:{lineno}")
    assert not hits, f"old owner or repo name in tracked files: {hits[:20]}"


def test_old_title_only_in_naming_notes():
    hits = []
    for path, text in _texts():
        for lineno, line in enumerate(text.splitlines(), 1):
            lower = line.lower()
            if OLD_TITLE in lower and NOTE_WORD not in lower:
                hits.append(f"{path}:{lineno}")
    assert not hits, f"old title outside a naming note: {hits[:20]}"


def test_this_file_holds_no_whole_needle():
    own = Path(__file__).read_text(encoding="utf-8")
    for needle in (OLD_OWNER, OLD_REPO, OLD_TITLE, NOTE_WORD):
        assert needle not in own.lower()
