"""`grokmap digest`: what changed over the last week (or N days), as markdown for a team.

Used by the GitHub Action's weekly digest: how much new code AI wrote, how much the team
checked, how the understood share moved, and what is still unverified (with owners).
"""

from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path

from grokmap import owners, trend
from grokmap.config import Config
from grokmap.ledger import load_ledger
from grokmap.prdiff import md_code
from grokmap.scan import scan_repo
from grokmap.score import evaluate
from grokmap.tour import riskiest

MARKER = "<!-- grokmap:digest -->"


def _s(n: int) -> str:
    return "" if n == 1 else "s"


def compute(root: Path, cfg: Config, days: int = 7, now: datetime | None = None) -> dict:
    now = now or datetime.now(UTC)
    start = now - timedelta(days=days)
    scan = scan_repo(root, cfg)
    records = load_ledger(root)
    res_now = evaluate(scan, records, cfg, now=now)
    res_then = evaluate(scan, [r for r in records if r.at <= start], cfg, now=start)

    window = [r for r in records if start < r.at <= now]
    checked_by: Counter = Counter()
    for r in window:
        checked_by[cfg.person(r.who)] += r.size

    added_ai: Counter = Counter()
    added_human = 0
    _, buckets = trend.collect(root, cfg, "week", since=start.strftime("%Y-%m-%dT%H:%M:%SZ"))
    for b in buckets:
        added_ai.update(b.tools)
        added_human += b.human

    owner_rules = owners.rules(root, cfg)
    t, t0 = res_now.total, res_then.total
    return {
        "repo": root.name,
        "days": days,
        "from": start.date().isoformat(),
        "to": now.date().isoformat(),
        "debt_pct": t.debt_pct,
        "understood_pct": round(100 * t.understood / t.ai, 1) if t.ai else 0.0,
        "understood_pct_before": round(100 * t0.understood / t0.ai, 1) if t0.ai else 0.0,
        "ai": t.ai,
        "unread": t.unread,
        "added_ai": dict(added_ai.most_common()),
        "added_human": added_human,
        "checked_lines": sum(checked_by.values()),
        "checked_by": dict(checked_by.most_common()),
        "still_unchecked": [
            {
                "path": p,
                "unread": res_now.files[p].unread,
                "critical": p in res_now.critical_files,
                "owners": owners.owners_for(p, owner_rules),
            }
            for p in riskiest(res_now, 5)
        ],
    }


def render_markdown(d: dict) -> str:
    out = [MARKER, f"### Grok-map weekly · {md_code(d['repo'])} · {d['from']} to {d['to']}", ""]
    if not d["ai"]:
        out.append("No AI-written code detected in this repository. Comprehension debt: **0%**.")
        return "\n".join(out)
    before, now = d["understood_pct_before"], d["understood_pct"]
    move = "up" if now > before else "down" if now < before else "unchanged"
    arrow = f" ({before:.0f}% → {now:.0f}%, {move})" if move != "unchanged" else f" ({now:.0f}%, unchanged)"
    ai_added = sum(d["added_ai"].values())
    agents = ", ".join(f"{md_code(k)} {v:,}" for k, v in d["added_ai"].items())
    out += [
        "| | |",
        "|---|---|",
        f"| Comprehension debt | **{d['debt_pct']:.1f}%** |",
        f"| AI code someone understands | {now:.0f}%{arrow} |",
        f"| New AI-written lines | {ai_added:,}"
        + (f" ({agents})" if agents else "")
        + f", plus {d['added_human']:,} by people |",
        f"| Lines checked this period | {d['checked_lines']:,}"
        + (f" by {len(d['checked_by'])} {'person' if len(d['checked_by']) == 1 else 'people'}" if d["checked_by"] else "")
        + " |",
        f"| Still unverified | {d['unread']:,} AI-written line{_s(d['unread'])} |",
    ]
    if d["checked_by"]:
        thanks = ", ".join(f"{md_code(who)} ({n:,})" for who, n in list(d["checked_by"].items())[:5])
        out += ["", f"Checked this period: {thanks}."]
    if d["still_unchecked"]:
        out += ["", "**Where to look next**", "", "| File | Unverified | Owners |", "|---|---:|---|"]
        for f in d["still_unchecked"]:
            flag = " 🔥" if f["critical"] else ""
            who = ", ".join(md_code(o) for o in f["owners"]) or "—"
            out.append(f"| {md_code(f['path'])}{flag} | {f['unread']:,} | {who} |")
        out += ["", f"Pay it down: ask your coding agent to run {md_code('grokmap quiz <file>')} and quiz you (about 2 minutes)."]
    out += [
        "",
        "<sub>Weekly digest by [grokmap](https://github.com/Aadithya-kl/grokmap) from commit trailers and the team's understanding ledger.</sub>",
    ]
    return "\n".join(out)
