"""Configuration: `.grokmap.toml` at the repo root, or `[tool.grokmap]` in pyproject.toml."""

from __future__ import annotations

import functools
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from grokmap.fsutil import check_target, safe_write

DEFAULT_EXCLUDE = [
    # dependencies and build output
    "node_modules/**",
    "vendor/**",
    "third_party/**",
    "dist/**",
    "build/**",
    "out/**",
    ".venv/**",
    "venv/**",
    "__pycache__/**",
    "target/**",
    ".next/**",
    "coverage/**",
    # generated and lock files
    "*.lock",
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "poetry.lock",
    "uv.lock",
    "Cargo.lock",
    "go.sum",
    "*.min.js",
    "*.min.css",
    "*.map",
    "*.snap",
    "*.pb.go",
    "*_pb2.py",
    # data, media and binaries
    "*.svg",
    "*.png",
    "*.jpg",
    "*.jpeg",
    "*.gif",
    "*.ico",
    "*.webp",
    "*.pdf",
    "*.zip",
    "*.gz",
    "*.woff",
    "*.woff2",
    "*.ttf",
    "*.eot",
    "*.mp4",
    "*.mp3",
    "*.wav",
    "*.csv",
    "*.tsv",
    "*.parquet",
    "*.ipynb",
    # grokmap's own state
    ".grokmap/**",
    ".grokmap.toml",
    "grokmap-report.html",
    "grokmap-badge.svg",
]


@dataclass
class Config:
    pass_score: float = 0.7
    decay_days: int = 180
    max_debt: float = 40.0
    include: list[str] = field(default_factory=list)
    exclude: list[str] = field(default_factory=list)
    critical: list[str] = field(default_factory=list)
    ai_patterns: dict[str, str] = field(default_factory=dict)
    ai_commits: dict[str, str] = field(default_factory=dict)
    max_file_lines: int = 20000

    def is_included(self, path: str) -> bool:
        if self.include and not any(match(path, g) for g in self.include):
            return False
        return not any(match(path, g) for g in DEFAULT_EXCLUDE + self.exclude)

    def is_critical(self, path: str) -> bool:
        return any(match(path, g) for g in self.critical)


def match(path: str, pattern: str) -> bool:
    """Glob match where `dir/**` matches anything below dir and a bare name matches at any depth."""
    if pattern.endswith("/**"):
        prefix = pattern[:-3]
        return path == prefix or path.startswith(prefix + "/") or ("/" + prefix + "/") in ("/" + path)
    if "/" not in pattern:
        return _glob(pattern).fullmatch(path.rsplit("/", 1)[-1]) is not None
    return _glob(pattern).fullmatch(path) is not None


@functools.lru_cache(maxsize=512)
def _glob(pattern: str) -> re.Pattern[str]:
    """Translate a glob: `**` crosses folders, `*` and `?` stay within one path segment."""
    out, i = [], 0
    while i < len(pattern):
        c = pattern[i]
        if pattern.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
            continue
        if pattern.startswith("**", i):
            out.append(".*")
            i += 2
            continue
        out.append("[^/]*" if c == "*" else "[^/]" if c == "?" else re.escape(c))
        i += 1
    return re.compile("".join(out))


def load_config(root: Path) -> Config:
    data: dict = {}
    toml_path = root / ".grokmap.toml"
    pyproject = root / "pyproject.toml"
    if toml_path.exists():
        raw = tomllib.loads(toml_path.read_text(encoding="utf-8"))
        data = raw.get("grokmap", raw)
    elif pyproject.exists():
        try:
            data = tomllib.loads(pyproject.read_text(encoding="utf-8")).get("tool", {}).get("grokmap", {})
        except tomllib.TOMLDecodeError:
            data = {}
    cfg = Config()
    for key in ("pass_score", "decay_days", "max_debt", "max_file_lines"):
        if key in data:
            setattr(cfg, key, type(getattr(cfg, key))(data[key]))
    for key in ("include", "exclude", "critical"):
        if key in data:
            setattr(cfg, key, [str(x) for x in data[key]])
    if "ai_patterns" in data:
        cfg.ai_patterns = {str(k): str(v) for k, v in data["ai_patterns"].items()}
    if "ai_commits" in data:
        cfg.ai_commits = {str(k): str(v) for k, v in data["ai_commits"].items()}
    return cfg


DEFAULT_TOML = """\
# grokmap configuration — https://github.com/Aadithya-kl/grokmap
[grokmap]
# A quiz score at or above this counts as "understood" (0.0 - 1.0).
pass_score = 0.7
# Understanding older than this many days counts as "fading" (0 = never fades).
decay_days = 180
# `grokmap check` fails when comprehension debt (%) is above this.
max_debt = 40
# Extra globs to skip, on top of the built-in list (lock files, build output, media...).
exclude = []
# Paths where debt matters most; `grokmap check --critical` only looks at these.
critical = []

# Extra AI signatures: tool = "regex on the commit message", or "author:regex".
[grokmap.ai_patterns]
# internal-bot = "^co-authored-by:.*internal-bot"

# Mark specific commits as AI-written (sha prefix = tool), e.g. before trailers were used.
[grokmap.ai_commits]
# "3f2a9c1" = "claude"
"""


SETTABLE = {"pass_score": float, "decay_days": int, "max_debt": float}


def _editable_config(root: Path, what: str) -> Path:
    """The .grokmap.toml to edit, created from the template if missing. Refuses pyproject.toml."""
    path = root / ".grokmap.toml"
    if not path.exists():
        pyproject = root / "pyproject.toml"
        if pyproject.exists() and "grokmap" in tomllib.loads(pyproject.read_text(encoding="utf-8")).get("tool", {}):
            raise ValueError(
                f"this repository keeps its Grok-map settings in pyproject.toml; change {what} in [tool.grokmap] there"
            )
        safe_write(path, DEFAULT_TOML, root)
    return path


def _write_key(path: Path, text: str, key: str, rendered: str, multiline_list: bool) -> None:
    check_target(path, path.parent)
    section = re.search(r"(?m)^\[grokmap\]\s*$", text)
    pattern = re.compile(rf"(?ms)^{key}\s*=\s*\[.*?\]" if multiline_list else rf"(?m)^{key}\s*=.*$")
    found = pattern.search(text, section.end() if section else 0)
    if found:
        text = text[: found.start()] + rendered + text[found.end() :]
    elif section:
        text = text[: section.end()] + "\n" + rendered + text[section.end() :]
    else:
        text = text.rstrip("\n") + "\n\n[grokmap]\n" + rendered + "\n"
    tomllib.loads(text)  # never write a file we can't read back
    safe_write(path, text, path.parent)


def edit_list(root: Path, key: str, globs: list[str], remove: bool = False) -> tuple[Path, list[str]]:
    """Add (or remove) globs in a list setting (`exclude` or `critical`) of `.grokmap.toml`.

    Creates the file from the template if needed and keeps the rest of it. Returns the config
    path and the resulting list. Raises ValueError when the settings live in pyproject.toml.
    """
    import json

    if key not in ("exclude", "critical", "include"):
        raise ValueError(f"not a list setting: {key}")
    path = _editable_config(root, key)
    text = path.read_text(encoding="utf-8")
    current = [str(g) for g in tomllib.loads(text).get("grokmap", {}).get(key, [])]
    updated = [g for g in current if g not in globs] if remove else current + [g for g in globs if g not in current]
    _write_key(path, text, key, f"{key} = [" + ", ".join(json.dumps(g) for g in updated) + "]", True)
    return path, updated


def add_excludes(root: Path, globs: list[str], remove: bool = False) -> tuple[Path, list[str]]:
    return edit_list(root, "exclude", globs, remove)


def parse_score(raw: object) -> float:
    """A score from 0 to 1. Whole numbers from 2 to 100 are read as percentages (85 means 0.85).

    Anything else (1.5, negatives, 250, NaN) is an error rather than a silent guess.
    """
    import math

    try:
        value = float(raw)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        raise ValueError(f"score must be a number from 0 to 1 (or a percentage), not {raw!r}") from None
    if not math.isfinite(value):
        raise ValueError(f"score must be a number from 0 to 1, not {raw!r}")
    if 0.0 <= value <= 1.0:
        return value
    if value.is_integer() and 2 <= value <= 100:
        return value / 100.0
    raise ValueError(f"score must be from 0 to 1, or a whole percentage from 2 to 100, not {raw!r}")


def set_value(root: Path, key: str, raw: str) -> tuple[Path, float | int]:
    """Set a scalar setting (pass_score, decay_days, max_debt) in `.grokmap.toml`, validated."""
    if key not in SETTABLE:
        raise ValueError(f"can't set {key}; settable: {', '.join(SETTABLE)}")
    if key == "pass_score":
        value = parse_score(raw)
        if value == 0:
            raise ValueError("pass_score must be above 0, for example 0.7 or 70")
    else:
        try:
            value = SETTABLE[key](raw)
        except ValueError:
            raise ValueError(f"{key} must be a number") from None
    if key == "decay_days" and not 1 <= value <= 3650:
        raise ValueError("decay_days must be between 1 and 3650")
    if key == "max_debt" and not 0 <= value <= 100:
        raise ValueError("max_debt must be a percentage between 0 and 100")
    path = _editable_config(root, key)
    _write_key(path, path.read_text(encoding="utf-8"), key, f"{key} = {value}", False)
    return path, value


def config_source(root: Path) -> str | None:
    if (root / ".grokmap.toml").exists():
        return ".grokmap.toml"
    pyproject = root / "pyproject.toml"
    if pyproject.exists():
        try:
            if "grokmap" in tomllib.loads(pyproject.read_text(encoding="utf-8")).get("tool", {}):
                return "pyproject.toml"
        except tomllib.TOMLDecodeError:
            pass
    return None
