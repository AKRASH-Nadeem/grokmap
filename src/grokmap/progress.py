"""Progress over time: understanding recorded per week, and how much of today's AI code was understood then."""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime, timedelta

from grokmap.config import Config
from grokmap.ledger import Record
from grokmap.scan import Scan
from grokmap.score import evaluate


def week_start(t: datetime) -> datetime:
    t = t.astimezone(UTC)
    return datetime(t.year, t.month, t.day, tzinfo=UTC) - timedelta(days=t.weekday())


def _bucket(recs: list[Record], me: str, cfg: Config) -> dict:
    def lines(rs):
        return sum(len(r.hashes) for r in rs)

    passed = [r for r in recs if r.method != "review" and r.score >= cfg.pass_score]
    mine = [r for r in recs if r.who == me]
    return {
        "lines": lines(recs),
        "understood": lines(passed),
        "people": len({r.who for r in recs}),
        "me": {
            "lines": lines(mine),
            "understood": lines([r for r in mine if r in passed]),
            "sessions": len({(r.at.date(), r.method, r.note) for r in mine}),
        },
    }


def progress(scan: Scan, records: list[Record], cfg: Config, me: str, weeks: int = 12, now: datetime | None = None) -> dict:
    """Weekly progress for `me` and the team over the last `weeks` weeks (oldest first).

    `understood_pct` for a week is how much of the AI-written code at HEAD had been understood
    by the end of that week: the ledger up to then, scored at that moment (so fading counts).
    """
    now = now or datetime.now(UTC)
    this_week = week_start(now)
    starts = [this_week - timedelta(weeks=i) for i in range(weeks - 1, -1, -1)]
    by_week: dict[datetime, list[Record]] = defaultdict(list)
    for r in records:
        by_week[week_start(r.at)].append(r)

    out_weeks = []
    for start in starts:
        end = min(start + timedelta(weeks=1), now)
        res = evaluate(scan, [r for r in records if r.at <= end], cfg, now=end)
        t = res.total
        b = _bucket(by_week.get(start, []), me, cfg)
        out_weeks.append(
            {
                "start": start.date().isoformat(),
                "checked": b["lines"],
                "understood_lines": b["understood"],
                "me": b["me"]["lines"],
                "ai": t.ai,
                "understood": t.understood,
                "understood_pct": round(100 * t.understood / t.ai, 1) if t.ai else 0.0,
            }
        )

    streak = 0
    for w in reversed(out_weeks):
        if w["me"] > 0:
            streak += 1
        elif w is out_weeks[-1]:
            continue  # this week isn't over: don't break the streak yet
        else:
            break

    return {
        "me": me,
        "pass_score": cfg.pass_score,
        "this_week": {"start": this_week.date().isoformat(), **_bucket(by_week.get(this_week, []), me, cfg)},
        "last_week": _bucket(by_week.get(this_week - timedelta(weeks=1), []), me, cfg),
        "streak_weeks": streak,
        "weeks": out_weeks,
    }
