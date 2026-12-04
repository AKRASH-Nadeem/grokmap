"""How much of the code added over time was written by AI agents (from `git log --numstat`)."""

from __future__ import annotations

import json
import os
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from grokmap import gitutil
from grokmap.config import Config
from grokmap.detect import Detector
from grokmap.fsutil import UnsafePathError, safe_write

_BRACE_RENAME = re.compile(r"\{([^{}]*) => ([^{}]*)\}")


def renamed_path(path: str) -> str:
    """numstat shows renames as `src/{old => new}/f.py` or `old.py => new.py`; keep the new path."""
    if "=>" not in path:
        return path
    if "{" in path:
        return re.sub(r"//+", "/", _BRACE_RENAME.sub(lambda m: m.group(2), path))
    return path.split(" => ", 1)[1]


@dataclass
class Bucket:
    start: date
    human: int = 0
    tools: Counter = field(default_factory=Counter)

    @property
    def ai(self) -> int:
        return sum(self.tools.values())

    @property
    def total(self) -> int:
        return self.human + self.ai


def bucket_start(d: date, by: str) -> date:
    if by == "month":
        return d.replace(day=1)
    return d - timedelta(days=d.weekday())  # Monday


def _next(d: date, by: str) -> date:
    if by == "month":
        return date(d.year + (d.month == 12), d.month % 12 + 1, 1)
    return d + timedelta(days=7)


_SINCE = re.compile(r"^\d+\s*(second|minute|hour|day|week|month|year)s?(\s+ago)?$", re.IGNORECASE)


def check_since(since: str) -> str:
    """`since` as git understands it: an ISO date (2026-01-31) or "N days/weeks/months/years ago"."""
    text = since.strip()
    if _SINCE.match(text):
        return text
    try:
        datetime.fromisoformat(text.replace("Z", "+00:00"))
        return text
    except ValueError:
        pass
    raise ValueError(f"since must be an ISO date (2026-01-31) or like '6 months ago', not {since!r}")


TREND_CACHE_VERSION = 1
_UNITS = {"second": 1 / 86400, "minute": 1 / 1440, "hour": 1 / 24, "day": 1, "week": 7, "month": 30, "year": 365}


def since_date(since: str, now: datetime | None = None) -> date:
    text = check_since(since)
    m = _SINCE.match(text)
    if m:
        n = int(re.match(r"\d+", text).group())  # type: ignore[union-attr]
        return ((now or datetime.now(UTC)) - timedelta(days=n * _UNITS[m.group(1).lower()])).date()
    t = datetime.fromisoformat(text.replace("Z", "+00:00"))
    return (t if t.tzinfo else t.replace(tzinfo=UTC)).astimezone(UTC).date()


def _cache_file(root: Path) -> Path:
    out = gitutil.run_git(["rev-parse", "--git-path", "grokmap/trend-cache.json"], root, check=False).strip()
    p = Path(out) if out else Path(".git/grokmap/trend-cache.json")
    return p if p.is_absolute() else root / p


def _parse_log(out: str) -> dict[str, list]:
    """Rows from `git log -z --numstat`: sha -> [author time, name, email, message, {path: added}]."""
    rows: dict[str, list] = {}
    for record in out.split("\x1e"):
        if not record.strip("\0\n"):
            continue
        head, _, stats = record.partition("\x1f")
        parts = head.split("\x00")
        if len(parts) < 5:
            continue
        sha, name, email, ts, message = parts[0], parts[1], parts[2], parts[3], "\x00".join(parts[4:])
        try:
            t = int(ts)
        except ValueError:
            continue
        added: dict[str, int] = {}
        tokens = stats.lstrip("\n").split("\0")
        i = 0
        while i < len(tokens):
            cols = tokens[i].lstrip("\n").split("\t")
            i += 1
            if len(cols) != 3:
                continue
            path = cols[2]
            if not path:  # a rename: the old and new paths follow as their own fields
                if i + 1 >= len(tokens):
                    break
                path = tokens[i + 1]
                i += 2
            if cols[0] == "-" or not cols[0].isdigit():
                continue  # binary
            added[path] = added.get(path, 0) + int(cols[0])
        rows[sha] = [t, name, email, message[:6000], added]
    return rows


def _log(root: Path, rev: str) -> dict[str, list]:
    fmt = "%x1e%H%x00%an%x00%ae%x00%at%x00%B%x1f"
    args = ["log", "-z", "--no-ext-diff", "--no-textconv", "--no-merges", "--numstat", "-M", f"--format={fmt}", rev]
    return _parse_log(gitutil.run_git(args, root))


def commit_rows(root: Path, head: str, use_cache: bool = True) -> dict[str, list]:
    """Per-commit rows for HEAD's history, read incrementally: only commits since the cached head.

    The cache is thrown away when its head is no longer an ancestor (a rebase or a reset).
    """
    path = _cache_file(root)
    cached: dict = {}
    if use_cache:
        try:
            if not path.is_symlink() and path.is_file():
                cached = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            cached = {}
    base = cached.get("head") if cached.get("version") == TREND_CACHE_VERSION else None
    rows: dict[str, list] = {}
    if base == head:
        return cached.get("rows", {})
    if base and _is_ancestor(root, base, head):
        rows = dict(cached.get("rows", {}))
        rows.update(_log(root, f"{base}..{head}"))
    if not rows:
        rows = _log(root, head)
    try:
        safe_write(
            path,
            json.dumps({"version": TREND_CACHE_VERSION, "head": head, "rows": rows}, separators=(",", ":")),
            path.parent.parent,
        )
    except (OSError, UnsafePathError):
        pass
    return rows


def _is_ancestor(root: Path, a: str, b: str) -> bool:
    import subprocess

    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
    proc = subprocess.run(
        ["git", *gitutil.SAFE_CONFIG, "merge-base", "--is-ancestor", a, b], cwd=root, capture_output=True, env=env
    )
    return proc.returncode == 0


def collect(
    root: Path,
    cfg: Config,
    by: str = "auto",
    since: str | None = None,
    use_cache: bool = True,
    commits: bool = False,
    first_parent: bool = False,
) -> tuple[str, list[Bucket]]:
    """Lines added per period (UTC, by author date), split into human and per-agent. Merges are skipped.

    With `commits`, each bucket counts commits instead of lines (every non-merge commit, whatever it
    touched). With `first_parent` too, it counts merged changes: each commit on the branch's own line
    (`git log --first-parent`) once, where a merge commit stands for the whole branch it merged and
    counts as AI if any commit on that branch does. One long unsquashed branch then counts once.
    """
    cutoff = since_date(since) if since else None
    head = gitutil.head_sha(root)
    if head is None:
        return "week", []
    detector = Detector.build(cfg.ai_patterns, cfg.ai_commits)

    all_rows = commit_rows(root, head, use_cache)
    on_line = None
    rows: list[tuple[date, str | None, int]] = []
    if first_parent:
        on_line = set(gitutil.run_git(["rev-list", "--first-parent", "--no-merges", head], root, check=False).split())
        merges = gitutil.run_git(["log", "--first-parent", "--merges", "--format=%H %at %P", head], root, check=False)
        for line in merges.splitlines():
            parts = line.split()
            if len(parts) < 4:
                continue
            when = datetime.fromtimestamp(int(parts[1]), UTC).date()
            if cutoff and when < cutoff:
                continue
            branch = gitutil.run_git(["rev-list", "--no-merges", f"{parts[2]}..{parts[3]}"], root, check=False).split()
            tools = Counter()
            for sha in branch:
                if sha in all_rows:
                    ts, name, email, message, _ = all_rows[sha]
                    tool = detector.tool_for(gitutil.CommitInfo(sha, name, email, ts, message))
                    if tool:
                        tools[tool] += 1
            rows.append((when, tools.most_common(1)[0][0] if tools else None, 1))
    for sha, (ts, name, email, message, added_by_path) in all_rows.items():
        when = datetime.fromtimestamp(ts, UTC).date()
        if cutoff and when < cutoff:
            continue
        if on_line is not None and sha not in on_line:
            continue
        added = 1 if commits else sum(n for path, n in added_by_path.items() if cfg.is_included(path))
        if added:
            tool = detector.tool_for(gitutil.CommitInfo(sha, name, email, ts, message))
            rows.append((when, tool, added))

    if not rows:
        return ("week" if by == "auto" else by), []
    first, last = min(r[0] for r in rows), max(r[0] for r in rows)
    if by == "auto":
        by = "week" if (last - first).days <= 26 * 7 else "month"

    buckets: dict[date, Bucket] = {}
    cur = bucket_start(first, by)
    while cur <= last:
        buckets[cur] = Bucket(cur)
        cur = _next(cur, by)
    for when, tool, added in rows:
        b = buckets[bucket_start(when, by)]
        if tool:
            b.tools[tool] += added
        else:
            b.human += added
    return by, [buckets[k] for k in sorted(buckets)]


def summarize(buckets: list[Bucket]) -> dict:
    tools: Counter = Counter()
    human = 0
    for b in buckets:
        tools.update(b.tools)
        human += b.human
    ai = sum(tools.values())
    return {
        "human": human,
        "ai": ai,
        "tools": dict(tools.most_common()),
        "ai_pct": round(100 * ai / (ai + human), 1) if ai + human else 0.0,
    }


def to_json(by: str, buckets: list[Bucket]) -> dict:
    return {
        "by": by,
        "summary": summarize(buckets),
        "periods": [{"start": b.start.isoformat(), "human": b.human, "tools": dict(b.tools)} for b in buckets],
    }


def render_text(by: str, buckets: list[Bucket], width: int = 40, unit: str = "lines") -> str:
    if not buckets:
        return f"grokmap trend: no {'commits' if unit != 'lines' else 'commits with added lines'} in range."
    s = summarize(buckets)
    peak = max(b.total for b in buckets) or 1
    label = "Week of" if by == "week" else "Month"
    head = f"Lines added per {by}: {s['ai']:,} by AI ({s['ai_pct']:.0f}%), {s['human']:,} by people"
    if unit != "lines":
        head = f"{unit.capitalize()} per {by}: {s['ai']:,} marked as AI ({s['ai_pct']:.0f}%), {s['human']:,} not"
    lines = [
        head,
        "",
        f"{label:<11} {'AI %':>5}  {'total' if unit != 'lines' else 'added':>7}  █ AI  ░ {'other' if unit != 'lines' else 'people'}",
    ]
    for b in buckets:
        n_ai = round(width * b.ai / peak)
        n_h = round(width * b.human / peak)
        pct = f"{100 * b.ai / b.total:.0f}%" if b.total else "–"
        stamp = b.start.isoformat() if by == "week" else b.start.strftime("%Y-%m")
        lines.append(f"{stamp:<11} {pct:>5}  {b.total:>7,}  {'█' * n_ai}{'░' * n_h}")
    if s["tools"]:
        lines += ["", "By agent: " + ", ".join(f"{k} {v:,}" for k, v in s["tools"].items())]
    return "\n".join(lines)
