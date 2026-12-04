"""Quiz briefs handed to coding agents, so a recorded result can be checked against what was asked.

`quiz_brief` stores the line ranges it chose under a `quiz_id`; `record_understanding` with method
quiz or explain must name that id and may only record lines from that brief. Briefs live in git's own
directory (like the blame cache: never committed, nothing a clone can plant) and expire after a day.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path

from grokmap import gitutil
from grokmap.fsutil import safe_write

TTL_SECONDS = 24 * 3600


def _dir(root: Path) -> Path:
    out = gitutil.run_git(["rev-parse", "--git-path", "grokmap/briefs"], root, check=False).strip()
    p = Path(out) if out else Path(".git/grokmap/briefs")
    return p if p.is_absolute() else root / p


def quiz_id(who: str, head: str | None, ranges: dict[str, list[tuple[int, int]]], lines: dict[str, dict[int, str]]) -> str:
    """A deterministic id for a brief: the same person, commit, ranges and code give the same id."""
    h = hashlib.sha256()
    h.update(f"{who}\n{head or ''}\n".encode())
    for path in sorted(ranges):
        h.update(f"{path}:{ranges[path]}\n".encode())
        for n in sorted(lines.get(path, {})):
            h.update(lines[path][n].encode("utf-8", "replace") + b"\n")
    return h.hexdigest()[:16]


def save(
    root: Path,
    qid: str,
    who: str,
    head: str | None,
    ranges: dict[str, list[tuple[int, int]]],
    keys: dict[str, dict[int, str]] | None = None,
) -> None:
    """Store a brief: its ranges, and the ledger key of every line it showed, so the result is
    recorded for exactly the code the person saw even if the file changes before it's recorded."""
    d = _dir(root)
    data = {
        "who": who,
        "head": head,
        "created": time.time(),
        "ranges": {p: [list(r) for r in rs] for p, rs in ranges.items()},
        "keys": {p: {str(n): k for n, k in ks.items()} for p, ks in (keys or {}).items()},
    }
    safe_write(d / f"{qid}.json", json.dumps(data), d.parent.parent)
    _prune(d)


def _prune(d: Path) -> None:
    now = time.time()
    try:
        for f in d.glob("*.json"):
            if not f.is_symlink() and now - f.stat().st_mtime > TTL_SECONDS:
                f.unlink(missing_ok=True)
    except OSError:
        pass


def load(root: Path, qid: str) -> dict:
    """The brief with this id, or ValueError if it doesn't exist or has expired."""
    if not qid or not all(c in "0123456789abcdef" for c in qid) or len(qid) != 16:
        raise ValueError(f"not a quiz_id: {qid!r}. Call quiz_brief first and pass the quiz_id it returns.")
    p = _dir(root) / f"{qid}.json"
    try:
        if os.path.islink(p) or not p.is_file():
            raise FileNotFoundError
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise ValueError(f"unknown quiz_id {qid}: call quiz_brief first, quiz the person, then pass its quiz_id") from None
    if time.time() - float(data.get("created", 0)) > TTL_SECONDS:
        raise ValueError(f"quiz_id {qid} has expired (briefs last a day): call quiz_brief again")
    data["ranges"] = {path: [tuple(r) for r in rs] for path, rs in data.get("ranges", {}).items()}
    data["keys"] = {path: {int(n): k for n, k in ks.items()} for path, ks in data.get("keys", {}).items()}
    return data
