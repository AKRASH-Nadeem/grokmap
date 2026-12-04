"""Collect the numbers behind site/study/data.json: how many commits in popular repositories carry an
AI agent's marker, per commit and per merged change.

    python scripts/collect_study.py            # all repositories in site/study/data.json
    python scripts/collect_study.py --repo modelcontextprotocol/servers

Each repository is cloned without file contents (`git clone --bare --filter=tree:0`, commits only)
into a cache folder, and detected with this checkout's grokmap.detect. For every repository it
records the exact git commands, the HEAD it measured, that dates are author dates, and the grokmap
commit that did the detecting, so anyone can rerun it and compare.

Two shares are reported because they answer different questions:
- per commit: non-merge commits on the default branch (`git log --no-merges`). Repositories that
  merge without squashing count every commit of a long branch, so one person's branch can dominate.
- per merged change: each commit on the default branch's own line (`git log --first-parent`) once. A
  merge commit stands for the whole branch it merged and counts as AI-marked if any commit on that
  branch is. This is closer to "how many changes involved an agent" (`grokmap trend --commits
  --first-parent` counts the same way).
Line shares (how much of the current code was last changed by such commits) come from an earlier,
full-history run with `grokmap status` and are kept as they were, labelled with that run.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from grokmap import __version__  # noqa: E402
from grokmap.detect import Detector  # noqa: E402
from grokmap.gitutil import CommitInfo  # noqa: E402

DATA = ROOT / "site" / "study" / "data.json"
SINCE = "2025-01-01"
RECENT = ("2026-08-01", "2026-11-01")  # August to October 2026, author dates, UTC
FMT = "%H%x00%an%x00%ae%x00%at%x00%B%x1e"


def git(*args: str, cwd: Path | None = None) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True, errors="replace").stdout


def clone(repo: str, cache: Path) -> Path:
    dest = cache / (repo.replace("/", "__") + ".git")
    if dest.exists():
        git("fetch", "-q", "--filter=tree:0", "origin", "+HEAD:HEAD", cwd=dest)
    else:
        git("clone", "-q", "--bare", "--filter=tree:0", "--single-branch", f"https://github.com/{repo}", str(dest))
    return dest


def parse(out: str) -> list[CommitInfo]:
    result = []
    for rec in out.split("\x1e"):
        rec = rec.lstrip("\n")
        if not rec:
            continue
        sha, name, email, ts, message = rec.split("\x00", 4)
        result.append(CommitInfo(sha, name, email, int(ts), message))
    return result


def commits(path: Path) -> list[CommitInfo]:
    return parse(git("log", "--no-merges", f"--since={SINCE}", f"--format={FMT}", "HEAD", cwd=path))


def changes(path: Path, detector: Detector) -> list[tuple[int, bool]]:
    """(author time, AI-marked) per merged change on the default branch's own line."""
    out = []
    for line in git("log", "--first-parent", f"--since={SINCE}", "--format=%H %at %P", "HEAD", cwd=path).splitlines():
        sha, ts, *parents = line.split()
        if len(parents) < 2:
            info = parse(git("log", "-1", f"--format={FMT}", sha, cwd=path))[0]
            out.append((int(ts), bool(detector.tool_for(info))))
        else:
            branch = parse(git("log", "--no-merges", f"--format={FMT}", f"{parents[0]}..{parents[1]}", cwd=path))
            out.append((int(ts), any(detector.tool_for(c) for c in branch)))
    return out


def month(ts: int) -> str:
    return datetime.fromtimestamp(ts, UTC).strftime("%Y-%m")


def in_recent(ts: int) -> bool:
    d = datetime.fromtimestamp(ts, UTC).strftime("%Y-%m-%d")
    return RECENT[0] <= d < RECENT[1]


def share(part: int, whole: int) -> float | None:
    return round(100 * part / whole, 1) if whole else None


def measure(repo: str, path: Path, detector: Detector, detector_sha: str) -> dict:
    head = git("rev-parse", "HEAD", cwd=path).strip()
    every = commits(path)
    merged = changes(path, detector)
    tool = {c.sha: detector.tool_for(c) for c in every}

    tools = Counter(t for t in tool.values() if t)
    monthly: dict[str, list[int]] = {}
    for c in every:
        m = monthly.setdefault(month(c.time), [0, 0])
        m[0] += 1
        m[1] += bool(tool[c.sha])

    def window(cs, pick):
        chosen = [c for c in cs if pick(c)]
        return len(chosen), sum(1 for c in chosen if tool[c.sha])

    in2025 = lambda c: month(c.time).startswith("2025")  # noqa: E731
    n25, ai25 = window(every, in2025)
    n_recent, ai_recent = window(every, lambda c: in_recent(c.time))
    recent_changes = [ai for ts, ai in merged if in_recent(ts)]
    nc_recent, aic_recent = len(recent_changes), sum(recent_changes)
    authors = Counter(c.author_email.lower() for c in every if in_recent(c.time) and tool[c.sha])
    top_share = share(authors.most_common(1)[0][1], ai_recent) if authors else None

    return {
        "repo": repo,
        "head": head,
        "commits": len(every),
        "ai_commits": sum(1 for c in every if tool[c.sha]),
        "tools": dict(tools.most_common()),
        "share_2025": share(ai25, n25),
        "share_recent": share(ai_recent, n_recent),
        "commits_recent": n_recent,
        "changes_recent": nc_recent,
        "share_recent_changes": share(aic_recent, nc_recent),
        "top_author_share_of_ai_recent": top_share,
        "monthly": [{"m": m, "all": v[0], "ai": v[1]} for m, v in sorted(monthly.items())],
        "method": {
            "commits": f"git log --no-merges --since={SINCE} HEAD",
            "changes": f"git log --first-parent --since={SINCE} HEAD; a merge counts as AI if any commit in "
            "git log --no-merges <merge>^1..<merge>^2 is",
            "dates": "author date (%at), UTC; recent = " + " to ".join(RECENT) + " (end exclusive)",
            "detector": f"grokmap {__version__} at {detector_sha}",
            "clone": f"git clone --bare --filter=tree:0 --single-branch https://github.com/{repo}",
        },
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repo", action="append", help="only these repositories (owner/name)")
    ap.add_argument("--cache", default=str(Path.home() / ".cache" / "grokmap-study"))
    ap.add_argument("--dry-run", action="store_true", help="print the results instead of writing data.json")
    args = ap.parse_args()

    data = json.loads(DATA.read_text(encoding="utf-8"))
    cache = Path(args.cache)
    cache.mkdir(parents=True, exist_ok=True)
    detector = Detector.build()
    try:
        detector_sha = git("rev-parse", "HEAD", cwd=ROOT).strip()
    except subprocess.CalledProcessError:
        detector_sha = "unknown"
    wanted = set(args.repo or [r["repo"] for r in data["repos"]])
    for i, old in enumerate(data["repos"]):
        if old["repo"] not in wanted:
            continue
        print(f"{old['repo']}…", file=sys.stderr)
        new = measure(old["repo"], clone(old["repo"], cache), detector, detector_sha)
        for key in ("lines", "lines_monthly"):  # from the earlier full-history run, kept as they were
            if key in old:
                new[key] = old[key]
        if "lines" in old:
            new["lines_source"] = old.get("lines_source", f"grokmap status, full clone, {data.get('generated')}")
        data["repos"][i] = new
    data.update(
        generated=datetime.now(UTC).strftime("%Y-%m-%d"),
        grokmap=__version__,
        detector_commit=detector_sha,
        recent=list(RECENT),
    )
    data.pop("claude_trailer_commits_on_github", None)  # a search hit count, not a measurement
    if args.dry_run:
        print(json.dumps(data, indent=2))
    else:
        DATA.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
        print(f"wrote {DATA.relative_to(ROOT)}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
