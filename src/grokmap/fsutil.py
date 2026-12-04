"""Every file grokmap writes goes through here.

A repository can contain symlinks, and grokmap runs on repositories it doesn't trust (a fresh
clone, a pull request in CI). Writing through a planted link would let the repository overwrite
any file the user can write, such as a git hook or a shell profile. So:

- a write refuses if the target or any directory on the way to it is a symlink;
- a write inside the repository refuses if the target resolves outside it;
- new files are written to a fresh, randomly named temp file (O_EXCL) and renamed into place;
- appends open the file with O_NOFOLLOW where the platform has it, and write each record in one call.
"""

from __future__ import annotations

import os
import stat
import tempfile
from pathlib import Path


class UnsafePathError(ValueError):
    """grokmap refused to write somewhere a repository could have redirected it."""


def _components(path: Path) -> list[Path]:
    parts = []
    p = path
    while True:
        parts.append(p)
        if p.parent == p:
            break
        p = p.parent
    return list(reversed(parts))


def check_target(path: Path, root: Path | None = None) -> Path:
    """Validate a path before writing to it, and return it absolute.

    With `root`, every component from the root down is checked for symlinks and the target must stay
    inside the root. Without it (a path the user typed, such as `report -o ~/out.html`), only the
    target itself must not be a symlink.
    """
    path = Path(os.path.abspath(path))
    if root is not None:
        real_root = Path(os.path.realpath(root))
        try:
            rel = path.relative_to(Path(os.path.abspath(root)))
        except ValueError:
            try:
                rel = path.relative_to(real_root)
            except ValueError:
                raise UnsafePathError(f"refusing to write {path}: it is outside the repository {root}") from None
        cur = real_root
        for part in rel.parts:
            cur = cur / part
            try:
                st = os.lstat(cur)
            except FileNotFoundError:
                break  # the rest doesn't exist yet: nothing to follow
            if stat.S_ISLNK(st.st_mode):
                raise UnsafePathError(
                    f"refusing to write {path}: {cur} is a symbolic link. "
                    "A repository can use links to redirect writes outside itself; remove the link and try again."
                )
        if not Path(os.path.realpath(path)).is_relative_to(real_root):
            raise UnsafePathError(f"refusing to write {path}: it resolves outside the repository {root}")
    elif os.path.islink(path):
        raise UnsafePathError(f"refusing to write {path}: it is a symbolic link")
    return path


def safe_mkdir(path: Path, root: Path | None = None) -> Path:
    path = check_target(path, root)
    path.mkdir(parents=True, exist_ok=True)
    if os.path.islink(path):
        raise UnsafePathError(f"refusing to use {path}: it is a symbolic link")
    return path


def safe_write(path: Path, data: str, root: Path | None = None, mode: int | None = None) -> None:
    """Replace a file's contents atomically, without following links."""
    path = check_target(path, root)
    safe_mkdir(path.parent, root)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(data)
        if mode is not None:
            os.chmod(tmp, mode)
        check_target(path, root)  # nothing swapped in while we wrote
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def safe_append(path: Path, data: str, root: Path | None = None) -> None:
    """Append to a file (creating it), without following links. `data` is written in one call."""
    path = check_target(path, root)
    safe_mkdir(path.parent, root)
    flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    fd = os.open(path, flags, 0o644)
    try:
        if stat.S_ISLNK(os.lstat(path).st_mode) or not stat.S_ISREG(os.fstat(fd).st_mode):
            raise UnsafePathError(f"refusing to write {path}: not a regular file")
        os.write(fd, data.encode("utf-8"))
    finally:
        os.close(fd)
