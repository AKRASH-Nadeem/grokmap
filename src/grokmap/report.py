"""Render the self-contained HTML comprehension map."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from importlib import resources
from pathlib import Path

from grokmap import __version__
from grokmap.fsutil import safe_write
from grokmap.scan import Scan
from grokmap.score import Result


def build_payload(scan: Scan, result: Result, repo_name: str, trend: dict | None = None, note: str | None = None) -> dict:
    files = []
    for path, st in sorted(result.files.items()):
        files.append(
            {
                "p": path,
                "n": st.lines,
                "h": st.human,
                "u": st.understood,
                "f": st.fading,
                "s": st.skimmed,
                "x": st.unread,
                "d": round(st.debt, 1),
                "t": dict(st.tools.most_common()),
                "k": dict(st.people.most_common()),
                "c": path in result.critical_files,
            }
        )
    total = result.total
    return {
        "repo": repo_name,
        "head": (scan.head or "")[:10],
        "generated": datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"),
        "version": __version__,
        "total": total.to_dict(),
        "critical": result.critical.to_dict() if result.critical_files else None,
        "files": files,
        "trend": trend,
        "note": note,
    }


def summary(result: Result, repo_name: str) -> str:
    """The headline numbers in words, for search engines and readers without JavaScript."""
    t = result.total
    if not t.ai:
        return f"{repo_name}: no AI-written code detected in {t.lines:,} lines."
    return (
        f"{repo_name}: {t.debt_pct:.1f}% comprehension debt. {t.ai:,} of {t.lines:,} current lines ({t.ai_pct:.0f}%) "
        f"were last changed by commits carrying an AI agent's marker; someone has shown they understand "
        f"{t.understood:,} of them ({t.understood_pct_of_ai:.0f}%)."
    )


def render_report(
    scan: Scan,
    result: Result,
    repo_name: str,
    trend: dict | None = None,
    note: str | None = None,
    home: str | None = None,
    by_person: bool = False,
) -> str:
    template = resources.files("grokmap").joinpath("report_template.html").read_text(encoding="utf-8")
    payload = build_payload(scan, result, repo_name, trend, note)
    if home:
        payload["home"] = home
    # the per-person table ranks people, so it is opt-in (grokmap report --by-person)
    payload["by_person"] = by_person
    data = json.dumps(payload, separators=(",", ":"))
    # inert inside <script>: no "</script>", "<!--" or entity can change how the page is parsed
    data = data.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    text = _html_escape(summary(result, repo_name))
    html = template.replace("/*__GROKMAP_DATA__*/null", data).replace("__GROKMAP_TITLE__", _html_escape(repo_name))
    return html.replace("__GROKMAP_SUMMARY__", text).replace(
        "<!--__GROKMAP_NOSCRIPT__-->", f"<noscript><p>{text} The interactive map needs JavaScript.</p></noscript>"
    )


def _html_escape(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def write_report(path: Path, html: str, root: Path | None = None) -> None:
    """Write the report. With `root` (the default location), the path must stay inside the repository."""
    safe_write(path, html, root)
