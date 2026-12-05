"""`grokmap init --ci`: a ready-to-commit GitHub workflow."""

from __future__ import annotations

from pathlib import Path

from grokmap import gitutil
from grokmap.fsutil import safe_write

WORKFLOW = """\
# Grok-map: https://github.com/Aadithya-kl/grokmap
# - pull requests: one comment with the AI-written lines the PR adds and how many anyone understands
# - pushes to {branch}: refreshes the README badge on the grokmap-badge branch
# - Mondays: a weekly digest issue (new AI code, what the team checked, what's still unverified)
# Everything is report-only. Uncomment a limit below to make it fail.
name: grokmap

on:
  pull_request:
  push:
    branches: [{branch}]
  schedule:
    - cron: "23 6 * * 1"
  workflow_dispatch:

permissions:
  contents: read

concurrency:
  group: grokmap-${{{{ github.ref }}}}
  cancel-in-progress: true

jobs:
  grokmap:
    runs-on: ubuntu-latest
    permissions:
      contents: write        # push the badge to the grokmap-badge branch (pushes to {branch} only)
      pull-requests: write   # the PR comment
      issues: write          # the weekly digest issue
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0     # blame needs the full history
      - uses: Aadithya-kl/grokmap@v0
        with:
          badge: ${{{{ github.event_name == 'push' }}}}
          digest: ${{{{ github.event_name == 'schedule' || github.event_name == 'workflow_dispatch' }}}}
          # max-unread-critical: 0   # fail a PR that adds unverified AI code on a critical path
          # max-unread: 200          # fail a PR that adds more than 200 unverified AI lines
          # max-debt: 40             # fail when the whole repository is above 40% debt
"""

BADGE_SNIPPET = (
    "[![comprehension debt](https://raw.githubusercontent.com/{repo}/grokmap-badge/grokmap-badge.svg)]"
    "(https://github.com/Aadithya-kl/grokmap)"
)


def default_branch(root: Path) -> str:
    ref = gitutil.run_git(["symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD"], root, check=False).strip()
    if ref.startswith("origin/"):
        return ref.removeprefix("origin/")
    current = gitutil.run_git(["symbolic-ref", "--quiet", "--short", "HEAD"], root, check=False).strip()
    return current or "main"


def render(branch: str) -> str:
    safe = "".join(c for c in branch if c.isalnum() or c in "-_./") or "main"
    return WORKFLOW.format(branch=safe)


def write_workflow(root: Path, force: bool = False) -> tuple[Path, bool]:
    path = root / ".github" / "workflows" / "grokmap.yml"
    if path.exists() and not force:
        return path, False
    safe_write(path, render(default_branch(root)), root)
    return path, True
