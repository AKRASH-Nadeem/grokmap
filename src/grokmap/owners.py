"""Who should understand each part of the code.

Owners come from `[grokmap.owners]` in `.grokmap.toml` (glob = ["person", ...]), or, when that
is empty, from the repository's CODEOWNERS file. Like CODEOWNERS, the last matching rule wins.
Owners are only shown next to the numbers; they never change what counts as understood.
"""

from __future__ import annotations

from pathlib import Path

from grokmap.config import Config, match

CODEOWNERS = (".github/CODEOWNERS", "CODEOWNERS", "docs/CODEOWNERS", ".gitlab/CODEOWNERS")


def _codeowners_glob(pattern: str) -> str:
    """Translate a CODEOWNERS (gitignore-style) pattern into a grokmap glob."""
    p = pattern.strip("/")
    if p in ("*", "**"):
        return "**"
    if pattern.endswith("/"):
        return p + "/**"  # a folder and everything in it
    return p  # anchored paths and globs as they are; a bare name matches at any depth


def read_codeowners(root: Path) -> list[tuple[str, list[str]]]:
    for name in CODEOWNERS:
        path = root / name
        if path.is_file():
            rules = []
            for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
                line = raw.split("#", 1)[0].strip()
                if not line:
                    continue
                parts = line.split()
                if len(parts) >= 2:
                    rules.append((_codeowners_glob(parts[0]), parts[1:]))
            return rules
    return []


def rules(root: Path, cfg: Config) -> list[tuple[str, list[str]]]:
    return list(cfg.owners.items()) if cfg.owners else read_codeowners(root)


def owners_for(path: str, owner_rules: list[tuple[str, list[str]]]) -> list[str]:
    found: list[str] = []
    for glob, people in owner_rules:
        if glob == "**" or match(path, glob):
            found = people
    return found


def owners_of(paths: list[str], owner_rules: list[tuple[str, list[str]]]) -> list[str]:
    """Everyone who owns any of the paths, in order of first appearance."""
    seen: list[str] = []
    for p in paths:
        for person in owners_for(p, owner_rules):
            if person not in seen:
                seen.append(person)
    return seen


def checked(owner: str, understood_by: dict[str, int]) -> bool:
    """Whether an owner appears among the people who understand the code (emails compare case-insensitively)."""
    o = owner.lower().lstrip("@")
    return any(o == who.lower() or o == who.lower().split("@", 1)[0] for who in understood_by)
