"""`grokmap hook`: git hooks.

- pre-push (default): reminds you about AI-written code nobody has verified. It only reads: it
  never changes the ledger or blocks a push unless installed with --block. `git push --no-verify`
  skips it, like any pre-push hook.
- prepare-commit-msg (--trailer): when a commit is made by a coding agent, adds an
  `Assisted-by: <agent>` trailer, so Grok-map can tell it was AI-written even when the agent
  doesn't sign its commits. It never blocks a commit.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from grokmap import gitutil, prdiff
from grokmap.config import Config
from grokmap.fsutil import safe_write

MARKER = "# grokmap pre-push hook"
TRAILER_MARKER = "# grokmap prepare-commit-msg hook"

# Environment variables coding agents set in the shells they run, and the name to record.
# GROKMAP_AGENT lets any other tool (or a person) say which agent is committing.
AGENT_ENV = [
    ("CLAUDECODE", "Claude Code"),
]
ZERO = "0" * 40


def hooks_path_origin(root: Path) -> str | None:
    """Where core.hooksPath is set (local, global, system...), or None when it isn't."""
    out = gitutil.run_git(["config", "--show-scope", "--get", "core.hooksPath"], root, check=False).strip()
    return out.split("\t", 1)[0] if out else None


def hooks_dir(root: Path) -> Path:
    configured = gitutil.run_git(["config", "--get", "core.hooksPath"], root, check=False).strip()
    if configured:
        p = Path(configured)
        return p if p.is_absolute() else root / p
    p = Path(gitutil.run_git(["rev-parse", "--git-path", "hooks"], root).strip())
    return p if p.is_absolute() else root / p  # git answers relative to the repository root


def _python() -> str:
    # forward slashes so the path also works in the sh that Git for Windows runs hooks with
    return Path(sys.executable).as_posix()


def trailer_script() -> str:
    return (
        "#!/bin/sh\n"
        f"{TRAILER_MARKER} (installed by `grokmap hook install --trailer`; remove with `grokmap hook uninstall --trailer`)\n"
        f'"{_python()}" -m grokmap hook trailer "$1" "$2" || true\n'
    )


def agent_name(env: dict[str, str]) -> str | None:
    """Which coding agent is making this commit, from the environment it runs commands in."""
    named = env.get("GROKMAP_AGENT", "").strip()
    if named:
        return "".join(c for c in named if c.isprintable())[:60]
    for var, name in AGENT_ENV:
        if env.get(var, "").strip() not in ("", "0", "false"):
            return name
    return None


def add_trailer(msg_file: Path, source: str, env: dict[str, str]) -> bool:
    """Add `Assisted-by: <agent>` to the commit message when an agent is committing. Returns whether it did."""
    if source in ("merge", "squash"):
        return False
    name = agent_name(env)
    if not name:
        return False
    text = msg_file.read_text(encoding="utf-8", errors="replace")
    trailer = f"Assisted-by: {name}"
    if any(line.strip().lower() == trailer.lower() for line in text.splitlines()):
        return False
    body, sep, comments = text, "", ""
    # keep git's "# ..." help block at the end, where git expects it
    lines = text.splitlines(keepends=True)
    cut = len(lines)
    while cut and (lines[cut - 1].startswith("#") or not lines[cut - 1].strip()):
        cut -= 1
    body, comments = "".join(lines[:cut]).rstrip("\n"), "".join(lines[cut:])
    if not body.strip():
        return False  # empty message: git aborts the commit anyway
    last_para = body.rsplit("\n\n", 1)[-1]
    has_trailers = all(":" in ln and not ln.startswith(" ") for ln in last_para.splitlines() if ln.strip())
    sep = "\n" if has_trailers and "\n\n" in body else "\n\n"
    safe_write(msg_file, body + sep + trailer + "\n" + (("\n" + comments.lstrip("\n")) if comments.strip() else ""))
    return True


def script(block: bool) -> str:
    mode = " --block" if block else ""
    # The Python that installed the hook can disappear (a uv or pipx cache cleaned up), so fall back to
    # `grokmap` on PATH, and in reminder mode never fail a push because the tool is missing.
    missing = "exit 1" if block else "exit 0"
    return (
        "#!/bin/sh\n"
        f"{MARKER} (installed by `grokmap hook install`; remove with `grokmap hook uninstall`)\n"
        f'PY="{_python()}"\n'
        # flags before the positionals: argparse before Python 3.12 can't mix them
        f'[ -x "$PY" ] && exec "$PY" -m grokmap hook{mode} run "$@"\n'
        f'command -v grokmap >/dev/null 2>&1 && exec grokmap hook{mode} run "$@"\n'
        'echo "grokmap hook: grokmap is not installed any more; skipping (grokmap hook uninstall removes this hook)" >&2\n'
        f"{missing}\n"
    )


def install_trailer(root: Path, force: bool = False, global_hooks: bool = False) -> tuple[bool, str]:
    origin = hooks_path_origin(root)
    if origin in ("global", "system") and not global_hooks:
        return False, (
            f"core.hooksPath is set in your {origin} git config ({hooks_dir(root)}), so a hook there runs for every "
            "repository that uses it. Re-run with --global-hooks if that's what you want."
        )
    d = hooks_dir(root)
    d.mkdir(parents=True, exist_ok=True)
    path = d / "prepare-commit-msg"
    if os.path.islink(path):
        return False, f"{path} is a symbolic link; grokmap won't write through it."
    if path.exists() and TRAILER_MARKER not in path.read_text(encoding="utf-8", errors="replace") and not force:
        return False, f"{path} already exists and was not written by grokmap. Re-run with --force to replace it."
    safe_write(path, trailer_script(), d, mode=0o755)
    return True, (
        f"Installed {path}. Commits made by Claude Code (or with GROKMAP_AGENT=<agent> set) "
        "now get an 'Assisted-by: <agent>' trailer."
    )


def uninstall_trailer(root: Path) -> tuple[bool, str]:
    path = hooks_dir(root) / "prepare-commit-msg"
    if not path.exists():
        return False, "No prepare-commit-msg hook installed."
    if TRAILER_MARKER not in path.read_text(encoding="utf-8", errors="replace"):
        return False, f"{path} was not written by grokmap; leaving it alone."
    path.unlink()
    return True, f"Removed {path}."


def _in_tool_cache() -> bool:
    """Running from a uv or pipx cache, whose Python can be deleted at any time."""
    prefix = Path(sys.prefix).as_posix().lower()
    return any(part in prefix for part in ("/uv/", "/.cache/uv", "/pipx/", "uv/archive", "uv\\cache"))


def install(root: Path, block: bool = False, force: bool = False, global_hooks: bool = False) -> tuple[bool, str]:
    origin = hooks_path_origin(root)
    if origin in ("global", "system") and not global_hooks:
        return False, (
            f"core.hooksPath is set in your {origin} git config ({hooks_dir(root)}), so a hook there runs for every "
            "repository that uses it. Re-run with --global-hooks if that's what you want."
        )
    d = hooks_dir(root)
    d.mkdir(parents=True, exist_ok=True)
    path = d / "pre-push"
    if os.path.islink(path):
        return False, f"{path} is a symbolic link; grokmap won't write through it."
    if path.exists() and MARKER not in path.read_text(encoding="utf-8", errors="replace") and not force:
        return False, f"{path} already exists and was not written by grokmap. Re-run with --force to replace it."
    safe_write(path, script(block), d, mode=0o755)
    how = "blocks the push" if block else "prints a reminder (the push still goes through)"
    msg = f"Installed {path}. Before each push it {how} when you push AI-written lines nobody has verified."
    if _in_tool_cache():
        msg += (
            " Note: grokmap is running from a uv/pipx cache; if that cache is cleaned, the hook uses `grokmap` on PATH, "
            "or skips with a message. `pip install grokmap` (or `uv tool install grokmap`) makes it permanent."
        )
    return True, msg


def uninstall(root: Path) -> tuple[bool, str]:
    path = hooks_dir(root) / "pre-push"
    if not path.exists():
        return False, "No pre-push hook installed."
    if MARKER not in path.read_text(encoding="utf-8", errors="replace"):
        return False, f"{path} was not written by grokmap; leaving it alone."
    path.unlink()
    return True, f"Removed {path}."


def _resolves(root: Path, ref: str) -> bool:
    return bool(gitutil.run_git(["rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"], root, check=False).strip())


def pick_base(root: Path, remote: str | None, remote_sha: str) -> str | None:
    """What the push is compared with: the remote's current tip, or for a new branch, its likely parent."""
    if remote_sha and remote_sha != ZERO and _resolves(root, remote_sha):
        return remote_sha
    candidates = ["@{upstream}"]
    if remote:
        candidates += [f"{remote}/HEAD", f"{remote}/main", f"{remote}/master"]
    candidates += ["main", "master"]
    head = gitutil.run_git(["rev-parse", "HEAD"], root).strip()
    for ref in candidates:
        if _resolves(root, ref):
            sha = gitutil.run_git(["rev-parse", f"{ref}^{{commit}}"], root).strip()
            if sha != head:
                return ref
    return None


def check_push(root: Path, cfg: Config, remote: str | None, updates: list[tuple[str, str, str, str]]) -> tuple[int, list[str]]:
    """Return (unverified AI lines in the push, message lines). Only the branch checked out (HEAD) is examined."""
    head = gitutil.run_git(["rev-parse", "HEAD"], root).strip()
    for local_ref, local_sha, _remote_ref, remote_sha in updates:
        if local_sha == ZERO or local_sha != head:
            continue  # deleting a branch, or pushing something other than the checked-out branch
        base = pick_base(root, remote, remote_sha)
        if base is None:
            return 0, []
        delta = prdiff.compute(root, cfg, base)
        if delta.unread == 0:
            return 0, []
        lines = [
            f"grokmap: you're pushing {delta.unread} AI-written line{prdiff._s(delta.unread)} that nobody has shown they understand"
            f" ({local_ref.removeprefix('refs/heads/')}):"
        ]
        for f in sorted(delta.files, key=lambda f: -f.unread)[:5]:
            if f.unread:
                lines.append(f"  {f.path}: {f.unread} unread")
        short = base[:10] if len(base) == 40 else base
        lines.append(f"Ask your coding agent to run `grokmap quiz --diff {short}` and quiz you.")
        return delta.unread, lines
    return 0, []


def run(root: Path, cfg: Config, remote: str | None, stdin_text: str, block: bool) -> int:
    updates = []
    for raw in stdin_text.splitlines():
        parts = raw.split()
        if len(parts) == 4:
            updates.append((parts[0], parts[1], parts[2], parts[3]))
    try:
        unread, lines = check_push(root, cfg, remote, updates)
    except gitutil.GitError as exc:  # never break a push because of grokmap itself
        print(f"grokmap hook: skipped ({exc})", file=sys.stderr)
        return 0
    for line in lines:
        print(line, file=sys.stderr)
    if unread and block and not os.environ.get("GROKMAP_HOOK_ALLOW"):
        print(
            "grokmap: push blocked (installed with --block). Set GROKMAP_HOOK_ALLOW=1 or use --no-verify to push anyway.",
            file=sys.stderr,
        )
        return 1
    return 0
