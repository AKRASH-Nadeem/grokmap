"""Walk the repository at HEAD and attribute every meaningful line to the commit that wrote it."""

from __future__ import annotations

import hashlib
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from grokmap import gitutil
from grokmap.config import Config
from grokmap.detect import Detector
from grokmap.fsutil import UnsafePathError, safe_write

CACHE_VERSION = 4
STATE_DIR = ".grokmap"
_TRIVIAL = re.compile(r"^[\W_]{0,3}$")
_WS = re.compile(r"\s+")


def normalize(line: str) -> str:
    return _WS.sub(" ", line.strip())


def is_meaningful(norm: str) -> bool:
    """Skip blank lines and lone punctuation such as `}` or `});` — nothing to understand there."""
    return bool(norm) and not _TRIVIAL.match(norm)


def line_hash(norm: str) -> str:
    # a short fingerprint to match lines across edits, not a security measure
    return hashlib.sha1(norm.encode("utf-8", "replace"), usedforsecurity=False).hexdigest()[:8]


def context_keys(norms: list[str]) -> list[str]:
    """One key per meaningful line: the line together with its meaningful neighbours.

    Two identical lines in different places (`return None`, `if y is None:`) get different keys,
    so understanding recorded for one never covers the other, or a copy an agent adds later.
    Whitespace-only edits keep the keys, as with line_hash.
    """
    out = []
    for i, norm in enumerate(norms):
        prev = norms[i - 1] if i else ""
        nxt = norms[i + 1] if i + 1 < len(norms) else ""
        out.append(line_hash(f"{prev}\n{norm}\n{nxt}"))
    return out


def keyed_lines(texts: list[str]) -> list[tuple[int, str, str]]:
    """(lineno, line_hash, context key) for each meaningful line of a whole file, numbered from 1."""
    rows = [(n, norm) for n, raw in enumerate(texts, start=1) if is_meaningful(norm := normalize(raw))]
    keys = context_keys([norm for _, norm in rows])
    return [(n, line_hash(norm), k) for (n, norm), k in zip(rows, keys, strict=True)]


@dataclass
class Line:
    lineno: int
    sha: str
    h: str  # the line's own hash (legacy ledger records match on this)
    k: str  # the line in context (what new ledger records match on)


@dataclass
class FileScan:
    path: str
    lines: list[Line]


@dataclass
class CommitMeta:
    sha: str
    tool: str | None
    author: str
    email: str
    time: int
    summary: str


@dataclass
class Scan:
    root: Path
    head: str | None
    files: dict[str, FileScan] = field(default_factory=dict)
    commits: dict[str, CommitMeta] = field(default_factory=dict)
    skipped: list[str] = field(default_factory=list)
    excluded: int = 0  # tracked files left out by include/exclude


def parse_blame(porcelain: str) -> list[tuple[int, str, str]]:
    """Return (final_lineno, sha, content) for each line of `git blame --line-porcelain` output."""
    out: list[tuple[int, str, str]] = []
    sha = ""
    lineno = 0
    expect_header = True
    for raw in porcelain.split("\n"):
        if raw.startswith("\t"):
            out.append((lineno, sha, raw[1:]))
            expect_header = True
            continue
        if expect_header and raw:
            parts = raw.split(" ")
            if len(parts) >= 3 and len(parts[0]) >= 40:
                sha = parts[0]
                try:
                    lineno = int(parts[2])
                except ValueError:
                    lineno = 0
                expect_header = False
    return out


STATE_GITIGNORE = "# local files, safe to delete\ncache.json\n*.tmp\n"


def _cache_path(root: Path) -> Path:
    """The blame cache lives inside git's own directory, never in the working tree.

    A repository can't plant files or links there by being cloned, and the cache can never be
    committed, so neither a malicious checkout nor a pull request can feed grokmap a forged cache.
    """
    git_path = gitutil.run_git(["rev-parse", "--git-path", "grokmap/cache.json"], root, check=False).strip()
    if not git_path:
        return root / ".git" / "grokmap" / "cache.json"
    p = Path(git_path)
    return p if p.is_absolute() else root / p


def _empty_cache() -> dict:
    return {"version": CACHE_VERSION, "blame": {}, "commits": {}}


def _load_cache(root: Path) -> dict:
    p = _cache_path(root)
    try:
        if os.path.islink(p) or not p.is_file():
            return _empty_cache()
        data = json.loads(p.read_text(encoding="utf-8"))
        if data.get("version") == CACHE_VERSION:
            return data
    except (OSError, ValueError):
        pass
    return _empty_cache()


def _save_cache(root: Path, data: dict) -> None:
    p = _cache_path(root)
    try:
        safe_write(p, json.dumps(data, separators=(",", ":")), p.parent.parent)
    except (OSError, UnsafePathError):
        pass  # read-only checkout, or something odd in .git: caching is best-effort


def _minified(rows: list[tuple[int, str, str]]) -> bool:
    """Minified or generated one-liners (average line over 500 characters): nothing to quiz on."""
    return bool(rows) and sum(len(c) for _, _, c in rows) / len(rows) > 500


def text_files_at_head(root: Path) -> set[str]:
    out = gitutil.run_git(["grep", "--no-textconv", "-I", "-l", "-z", "-e", "", "HEAD", "--"], root, check=False)
    files = set()
    for item in out.split("\0"):
        if item.startswith("HEAD:"):
            files.add(item[5:])
    return files


def scan_repo(root: Path, cfg: Config, use_cache: bool = True, progress=None, only: set[str] | None = None) -> Scan:
    """Blame every included text file at HEAD (or just the paths in `only`)."""
    head = gitutil.head_sha(root)
    scan = Scan(root=root, head=head)
    if head is None:
        return scan

    cache = _load_cache(root) if use_cache else {"version": CACHE_VERSION, "blame": {}, "commits": {}}
    blame_cache: dict = cache["blame"]
    text_files = text_files_at_head(root)

    todo = []
    for tf in gitutil.tracked_files(root):
        if only is not None and tf.path not in only:
            continue
        if not cfg.is_included(tf.path):
            scan.excluded += 1
            continue
        if tf.path not in text_files:
            scan.skipped.append(tf.path)
            continue
        todo.append(tf)

    def work(tf: gitutil.TrackedFile):
        cached = blame_cache.get(tf.path)
        if cached and cached.get("blob") == tf.blob:
            return tf, cached["lines"], True
        try:
            porcelain = gitutil.blame_porcelain(root, tf.path)
        except gitutil.GitError:
            return tf, None, False
        rows = parse_blame(porcelain)
        if len(rows) > cfg.max_file_lines or _minified(rows):
            return tf, None, False
        keyed = keyed_lines([content for _, _, content in rows])
        lines = [[rows[n - 1][0], rows[n - 1][1], h, k] for n, h, k in keyed]
        return tf, lines, False

    workers = max(2, min(8, (os.cpu_count() or 4)))
    new_blame: dict = {}
    done = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for tf, lines, _hit in pool.map(work, todo):
            done += 1
            if progress:
                progress(done, len(todo))
            if lines is None:
                scan.skipped.append(tf.path)
                continue
            new_blame[tf.path] = {"blob": tf.blob, "lines": lines}
            if lines:
                scan.files[tf.path] = FileScan(tf.path, [Line(*row) for row in lines])

    # commit metadata (cached raw, AI detection re-run every time so config changes apply)
    shas = sorted({ln.sha for f in scan.files.values() for ln in f.lines})
    commit_cache: dict = cache["commits"]
    missing = [s for s in shas if s not in commit_cache]
    for i in range(0, len(missing), 500):
        infos = gitutil.commit_infos(root, missing[i : i + 500])
        for sha, info in infos.items():
            commit_cache[sha] = [info.author_name, info.author_email, info.time, info.message[:6000]]
    detector = Detector.build(cfg.ai_patterns, cfg.ai_commits)
    for sha in shas:
        raw = commit_cache.get(sha)
        if raw is None:
            # uncommitted or unknown: treat as human so we never over-claim AI authorship
            scan.commits[sha] = CommitMeta(sha, None, "unknown", "", 0, "")
            continue
        info = gitutil.CommitInfo(sha, raw[0], raw[1], raw[2], raw[3])
        summary = raw[3].strip().splitlines()[0] if raw[3].strip() else ""
        scan.commits[sha] = CommitMeta(sha, detector.tool_for(info), raw[0], raw[1], raw[2], summary[:120])

    if use_cache:
        keep_commits = {s: commit_cache[s] for s in shas if s in commit_cache}
        if only is not None:
            # partial scan: keep everything else we already knew
            blame = {**blame_cache, **new_blame}
            keep_commits = {**cache["commits"], **keep_commits}
        else:
            blame = new_blame
        _save_cache(root, {"version": CACHE_VERSION, "blame": blame, "commits": keep_commits})
    return scan
