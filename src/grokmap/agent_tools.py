"""The logic behind grokmap's MCP tools, as plain functions that return JSON-ready dicts.

Kept free of any MCP dependency so it can be tested directly and reused by other integrations.
Every function takes `repo`, a path anywhere inside a git repository (default: current directory).
"""

from __future__ import annotations

import json
import threading
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

from grokmap import briefs, gitutil, prdiff, trend
from grokmap.config import Config, load_config, parse_score
from grokmap.detect import check_person
from grokmap.ledger import METHODS, Record, append_records, load_ledger
from grokmap.quiz import (
    build_targets,
    check_paths,
    empty_reason,
    format_ranges,
    mark,
    parse_ranges,
    read_lines,
    render_markdown,
    truncate,
)
from grokmap.scan import keyed_lines, scan_repo
from grokmap.score import Stats, evaluate

RISK_LEVELS = ("none", "low", "medium", "high", "very high")

ADVICE = {
    "none": "Written by people (or no AI-agent commits detected). Edit normally.",
    "low": "Most AI-written code here has been understood by someone. Edit normally, and mention what you changed.",
    "medium": "Some AI-written code here has not been checked by anyone. Keep changes focused and explain them clearly.",
    "high": (
        "Much of this is AI-written code nobody on the team has shown they understand. Prefer small, reviewable "
        "changes, explain the existing behavior before changing it, and offer the user a short grokmap quiz afterwards."
    ),
    "very high": (
        "Almost nobody understands this AI-written code. Before changing it, summarize how it works for the user and "
        "confirm the plan. Avoid broad refactors. Afterwards, offer a short grokmap quiz so the change does not add more debt."
    ),
}


SHALLOW_WARNING = (
    "Shallow clone: git can't see who wrote the older lines, so these numbers are incomplete. Suggest git fetch --unshallow."
)


def _shallow(root: Path, out: dict) -> dict:
    """Mark a result from a shallow clone, so the agent doesn't present partial numbers as fact."""
    if gitutil.is_shallow(root):
        out.update(shallow=True, warning=SHALLOW_WARNING)
    return out


# One scan per repository at a time. An agent that times out and retries waits on the scan that is
# already running instead of starting another (each retry used to add another set of git blames).
_scan_lock = threading.Lock()
_scans: dict[str, Future] = {}
_progress: dict[str, tuple[int, int]] = {}
_listeners: dict[str, list] = {}
_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="grokmap-scan")


def shared_scan(root: Path, cfg: Config, only: set[str] | None = None):
    """scan_repo, shared between concurrent callers. Partial scans (`only`) aren't shared."""
    key = str(root)
    if only is not None:
        return scan_repo(root, cfg, only=only, progress=lambda d, t: _report(key, d, t))
    with _scan_lock:
        fut = _scans.get(key)
        if fut is None or fut.done():
            fut = _pool.submit(scan_repo, root, cfg, True, lambda d, t: _report(key, d, t))
            _scans[key] = fut
    return fut.result()


def _report(key: str, done: int, total: int) -> None:
    _progress[key] = (done, total)
    for listener in list(_listeners.get(key, [])):
        try:
            listener(done, total)
        except Exception:  # a progress listener must never break the scan
            pass


def scan_progress(root: Path) -> tuple[int, int] | None:
    """(files done, files in total) of the scan of this repository, if one has run in this process."""
    return _progress.get(str(root))


def listen(root: Path, listener) -> None:
    _listeners.setdefault(str(root), []).append(listener)


def unlisten(root: Path, listener) -> None:
    try:
        _listeners.get(str(root), []).remove(listener)
    except ValueError:
        pass


def warm(path: Path) -> None:
    """Scan in the background when the server starts, so the first question is answered from the cache."""
    try:
        root = gitutil.repo_root(path)
        shared_scan(root, load_config(root))
    except Exception:  # best effort: the real call reports any problem
        pass


def _root(repo: str | None) -> tuple[Path, Config]:
    root = gitutil.repo_root(Path(repo or ".").resolve())
    return root, load_config(root)


def _norm(path: str, root: Path) -> str:
    p = path.replace("\\", "/").strip()
    full = Path(p)
    if full.is_absolute():
        try:
            p = full.resolve().relative_to(root).as_posix()
        except ValueError:
            pass
    return p.removeprefix("./").rstrip("/")


def risk_level(st: Stats, critical: bool = False) -> str:
    if st.ai == 0:
        return "none"
    pct = st.debt_pct
    level = 1 if pct < 10 else 2 if pct < 35 else 3 if pct < 60 else 4
    if critical and level >= 2:
        level = min(level + 1, 4)
    return RISK_LEVELS[level]


def _stats_dict(st: Stats) -> dict:
    d = st.to_dict()
    d["understood_by"] = d.pop("people")
    d["agents"] = d.pop("tools")
    return d


def repo_status(repo: str | None = None, top: int = 10) -> dict:
    """Whole-repository summary: debt, AI share, who understands what, riskiest files."""
    root, cfg = _root(repo)
    scan = shared_scan(root, cfg)
    res = evaluate(scan, load_ledger(root), cfg)
    risky = sorted(((p, s) for p, s in res.files.items() if s.debt > 0), key=lambda x: -x[1].debt)[:top]
    return _shallow(
        root,
        {
            "repo": root.name,
            "head": (scan.head or "")[:12],
            "total": _stats_dict(res.total),
            "risk": risk_level(res.total),
            "critical_paths": _stats_dict(res.critical) if res.critical_files else None,
            "riskiest_files": [
                {
                    "path": p,
                    "lines": s.lines,
                    "ai_lines": s.ai,
                    "unread": s.unread,
                    "debt_pct": round(s.debt_pct, 1),
                    "critical": p in res.critical_files,
                }
                for p, s in risky
            ],
        },
    )


def comprehension_risk(paths: list[str], repo: str | None = None) -> dict:
    """Per-path risk before an edit: how much is AI-written, how much nobody has verified, and what to do about it."""
    root, cfg = _root(repo)
    tracked = [tf.path for tf in gitutil.tracked_files(root)]
    wanted: dict[str, list[str]] = {}
    for raw in paths:
        p = _norm(raw, root)
        if p in ("", "."):
            wanted[raw] = [t for t in tracked if cfg.is_included(t)]
        else:
            wanted[raw] = [t for t in tracked if (t == p or t.startswith(p + "/")) and cfg.is_included(t)]
    every = {f for files in wanted.values() for f in files}
    scan = shared_scan(root, cfg, only=every)
    res = evaluate(scan, load_ledger(root), cfg)

    from grokmap import owners

    owner_rules = owners.rules(root, cfg)
    results = []
    for raw, files in wanted.items():
        if not files:
            results.append({"path": raw, "found": False, "note": "Not a tracked file or folder (new files have no history yet)."})
            continue
        agg = Stats()
        crit = False
        for f in files:
            if f in res.files:
                agg.add(res.files[f])
                crit = crit or f in res.critical_files
        level = risk_level(agg, crit)
        entry = {
            "path": raw,
            "found": True,
            "files": len(files),
            "risk": level,
            "critical_path": crit,
            **{
                k: v
                for k, v in _stats_dict(agg).items()
                if k
                in ("lines", "ai", "understood", "skimmed", "fading", "unread", "debt_pct", "ai_pct", "agents", "understood_by")
            },
            "advice": ADVICE[level],
        }
        owned_by = owners.owners_of(files, owner_rules)
        if owned_by:
            entry["owners"] = owned_by
            entry["owners_not_checked"] = [o for o in owned_by if not owners.checked(o, entry.get("understood_by", {}))]
        if len(files) > 1:
            worst = sorted((f for f in files if f in res.files and res.files[f].unread), key=lambda f: -res.files[f].unread)[:5]
            entry["most_unread_files"] = [{"path": f, "unread": res.files[f].unread} for f in worst]
        results.append(entry)
    return _shallow(root, {"repo": root.name, "results": results})


def who_understands(path: str, repo: str | None = None) -> dict:
    """Who has shown they understand the AI-written code at a path, plus who has been changing it lately."""
    root, cfg = _root(repo)
    p = _norm(path, root)
    risk = comprehension_risk([p], str(root))["results"][0]
    recent = gitutil.run_git(["log", "-n", "200", "--format=%an <%ae>", "--", p or "."], root, check=False).splitlines()
    authors: dict[str, int] = {}
    for a in recent:
        authors[a] = authors.get(a, 0) + 1
    top_authors = sorted(authors.items(), key=lambda kv: -kv[1])[:5]
    return {
        "path": p or ".",
        "found": risk["found"],
        "understood_by": risk.get("understood_by", {}),
        "owners": risk.get("owners", []),
        "ai_lines": risk.get("ai", 0),
        "unread": risk.get("unread", 0),
        "recent_committers": [{"name": a, "commits": n} for a, n in top_authors],
        "note": (
            "understood_by counts AI-written lines each person passed a grokmap quiz on. "
            "recent_committers is plain git history: committing code is not evidence of understanding it, "
            "especially when an agent wrote the change."
        ),
    }


def quiz_brief(
    paths: list[str] | None = None,
    uncommitted: bool = False,
    diff_base: str | None = None,
    who: str | None = None,
    max_lines: int = 200,
    repo: str | None = None,
    level: str = "normal",
) -> dict:
    """The lines a person has not yet shown they understand, plus the rules for running the quiz."""
    if uncommitted and diff_base:
        raise ValueError("pass uncommitted=true or diff_base, not both: uncommitted is your working copy, diff_base a branch")
    root, cfg = _root(repo)
    who = check_person(_clean(who, 200) or gitutil.current_user(root), cfg.ai_patterns)
    diff_mode = bool(uncommitted or diff_base)
    scan = None if diff_mode else shared_scan(root, cfg)
    norm_paths = [_norm(p, root) for p in (paths or [])]
    try:
        check_paths(root, norm_paths, diff_mode, diff_base, False)
    except LookupError as exc:
        raise ValueError(str(exc)) from None
    targets = build_targets(root, cfg, who, scan, norm_paths, diff_base, False, diff_mode)
    targets, cut = truncate(targets, max_lines)
    specs = [f"{t.path}:{format_ranges(t.ranges)}" for t in targets]
    empty = None if targets else empty_reason(root, cfg, who, scan, norm_paths, diff_base, False, diff_mode)
    qid = None
    if targets:
        head = gitutil.head_sha(root)
        rs = {t.path: t.ranges for t in targets}
        qid = briefs.quiz_id(who, head, rs, {t.path: t.lines for t in targets})
        briefs.save(root, qid, who, head, rs, {t.path: t.keys for t in targets})
    return {
        "who": who,
        "quiz_id": qid,
        "nothing_to_quiz": not targets,
        **({"nothing_reason": empty} if empty else {}),
        "truncated": cut,
        "line_count": sum(len(t.lines) for t in targets),
        "record_with": {
            "tool": "record_understanding",
            "quiz_id": qid,
            "paths": specs,
            "method": "quiz",
            "score": "<mean of grades, 0..1>",
        },
        "brief_markdown": render_markdown(targets, who, cut, empty=empty, level=level),
    }


def _clean(text: str | None, limit: int) -> str:
    """Agent-supplied text for the ledger: printable characters only, and a sane length."""
    return "".join(c for c in (text or "") if c.isprintable()).strip()[:limit]


MAX_RECORD_PATHS = 200
MAX_RECORD_LINES = 2000


def _split_spec(raw: str) -> tuple[str, list[tuple[int, int]] | None]:
    if ":" in raw and raw.rsplit(":", 1)[1].replace("-", "").replace(",", "").isdigit():
        p, r = raw.rsplit(":", 1)
        return p, parse_ranges(r)
    return raw, None


def _within(rs: list[tuple[int, int]] | None, allowed: list[tuple[int, int]]) -> bool:
    if rs is None:  # the whole file: only if the brief covered it all, which it never claims to
        return False
    return all(any(alo <= lo and hi <= ahi for alo, ahi in allowed) for lo, hi in rs)


def plan_record(
    paths: list[str] | None,
    score: float,
    method: str = "quiz",
    who: str | None = None,
    note: str = "",
    repo: str | None = None,
    quiz_id: str | None = None,
) -> dict:
    """Check a record_understanding call and work out exactly what it would record, without writing.

    Raises ValueError with an instruction for the agent when the call isn't allowed.
    """
    if method not in METHODS:
        raise ValueError(f"method must be one of {', '.join(METHODS)}")
    root, cfg = _root(repo)
    score = parse_score(score)
    brief = briefs.load(root, quiz_id) if quiz_id else None
    if method in ("quiz", "explain") and brief is None:
        raise ValueError(
            f"method {method} needs the quiz_id from quiz_brief: call quiz_brief, quiz the person on that brief, "
            "then record the result with its quiz_id"
        )
    me = gitutil.current_user(root)
    who = _clean(who, 200)
    if brief is not None:
        if who and who != brief["who"]:
            raise ValueError(f"quiz_id {quiz_id} was a brief for {brief['who']}, not {who}")
        who = brief["who"]
    if method == "pair" and (not who or who == me):
        raise ValueError("method pair needs who: the person you paired with (not the git user running this)")
    who = check_person(who or me, cfg.ai_patterns)

    raw_paths = list(dict.fromkeys(paths or []))  # duplicates count once
    if not raw_paths and brief is not None:
        raw_paths = [f"{p}:{format_ranges(rs)}" for p, rs in brief["ranges"].items()]
    if not raw_paths:
        raise ValueError("paths is empty: pass the paths quiz_brief returned")
    if len(raw_paths) > MAX_RECORD_PATHS:
        raise ValueError(f"too many paths ({len(raw_paths)}); record at most {MAX_RECORD_PATHS} at a time")

    tracked = {tf.path for tf in gitutil.tracked_files(root)}
    jobs: dict[str, list[tuple[int, int]] | None] = {}
    for raw in raw_paths:
        p, rs = _split_spec(raw)
        p = _norm(p, root)
        if p in ("", "."):
            raise ValueError("record_understanding takes files, not the whole repository")
        if p == ".git" or p.startswith(".git/"):
            raise ValueError(f"not a source file: {p}")
        full = root / p
        if full.is_dir():
            raise ValueError(f"{p} is a folder: pass the files (and line ranges) quiz_brief returned")
        in_brief = brief is not None and p in brief["ranges"]
        if p not in tracked and not in_brief:
            raise ValueError(f"{p} is not a tracked file in this repository")
        if brief is not None:
            if not in_brief:
                raise ValueError(f"{p} was not in quiz {quiz_id}: record only the paths that brief gave you")
            rs = rs if rs is not None else brief["ranges"][p]
            if not _within(rs, brief["ranges"][p]):
                raise ValueError(f"{raw} goes beyond the lines quiz {quiz_id} covered ({format_ranges(brief['ranges'][p])})")
        prev = jobs.get(p, [])
        jobs[p] = None if rs is None or prev is None else [*prev, *rs]

    lines = 0
    for p, rs in jobs.items():
        if brief is not None and brief.get("keys", {}).get(p):
            shown = brief["keys"][p]
            lines += sum(1 for n in shown if rs is None or any(lo <= n <= hi for lo, hi in rs))
        else:
            text = read_lines(root, p)
            lines += sum(1 for n, _, _ in keyed_lines(text) if rs is None or any(lo <= n <= hi for lo, hi in rs))
    if lines == 0:
        raise ValueError("nothing to record: those paths have no meaningful lines (check the paths quiz_brief gave you)")
    if lines > MAX_RECORD_LINES:
        raise ValueError(f"that would record {lines} lines at once (the limit is {MAX_RECORD_LINES}); quiz on smaller parts")
    specs = [p if rs is None else f"{p}:{format_ranges(rs)}" for p, rs in jobs.items()]
    state = "skimmed" if method == "review" or score < cfg.pass_score else "understood"
    return {
        "repo": str(root),
        "specs": specs,
        "files": len(specs),
        "lines": lines,
        "who": who,
        "score": score,
        "method": method,
        "note": _clean(note, 500),
        "quiz_id": quiz_id,
        "counts_as": state,
    }


def commit_record(plan: dict, source: str = "mcp", confirmed: bool | None = None) -> dict:
    """Write a planned record (from plan_record) to the ledger."""
    root, cfg = _root(plan["repo"])
    extra: list[tuple[str, object]] = [("source", source)]
    if plan["quiz_id"]:
        extra.append(("quiz_id", plan["quiz_id"]))
    if confirmed is not None:
        extra.append(("confirmed", confirmed))
    brief = briefs.load(root, plan["quiz_id"]) if plan["quiz_id"] else None
    if brief and brief.get("keys"):
        # record the keys of the lines the brief showed, not whatever is at those numbers now
        recs = []
        at = datetime.now(UTC)
        for spec in plan["specs"]:
            path, rs = _split_spec(spec)
            shown = brief["keys"].get(path, {})
            keys = tuple(k for n, k in sorted(shown.items()) if rs is None or any(lo <= n <= hi for lo, hi in rs))
            if keys:
                recs.append(
                    Record(path, plan["who"], plan["score"], plan["method"], at, frozenset(), plan["note"], keys, tuple(extra))
                )
        append_records(root, recs)
    else:
        recs = mark(root, cfg, plan["specs"], plan["score"], plan["method"], plan["who"], None, plan["note"], tuple(extra))
    if not recs:
        raise ValueError("nothing recorded: those paths have no meaningful lines")
    return {
        "recorded": len(recs),
        "who": plan["who"],
        "score": round(recs[0].score, 3),
        "counts_as": plan["counts_as"],
        "lines": sum(r.size for r in recs),
        "files": [r.path for r in recs],
        "ledger": ".grokmap/ledger.jsonl",
        "reminder": "Ask the user to commit .grokmap/ledger.jsonl with their change so the team shares it.",
    }


def record_understanding(
    paths: list[str] | None,
    score: float,
    method: str = "quiz",
    who: str | None = None,
    note: str = "",
    repo: str | None = None,
    quiz_id: str | None = None,
    source: str = "mcp",
) -> dict:
    """Record that a person showed they understand line ranges (path:10-40,55-60) from a quiz brief.

    quiz and explain need the brief's quiz_id and may only record lines from it; review (counts as
    skimmed) and pair (needs who) don't. Files only: no folders, no whole repository.
    """
    return commit_record(plan_record(paths, score, method, who, note, repo, quiz_id), source, None)


def pr_comprehension(base: str = "origin/main", repo: str | None = None) -> dict:
    """AI-written lines the current branch adds compared with `base`, and how many anyone understands."""
    root, cfg = _root(repo)
    try:
        delta = prdiff.compute(root, cfg, base)
    except gitutil.GitError as exc:
        reason = str(exc)
        if base.startswith("-") or "not a valid revision" in reason:
            raise ValueError(f"not a branch or commit: {base!r}") from exc
        raise ValueError(f"cannot compare with '{base}': fetch it first (git fetch origin) or pass another base") from exc
    data = prdiff.to_json(delta)
    data["markdown"] = prdiff.render_markdown(delta)
    return _shallow(root, data)


def ai_trend(by: str = "auto", since: str | None = None, repo: str | None = None) -> dict:
    """AI-written vs human-written lines added per week or month, by agent."""
    root, cfg = _root(repo)
    b, buckets = trend.collect(root, cfg, by, since)
    return _shallow(root, trend.to_json(b, buckets))


def dumps(obj: dict) -> str:
    return json.dumps(obj, indent=2, ensure_ascii=False)
