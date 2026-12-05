"""Checks on files around the package: the Dockerfile, the Action, the plugin, the README."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _read(rel: str) -> str:
    path = ROOT / rel
    if not path.exists():
        pytest.skip(f"not a full checkout ({rel} is missing)")
    return path.read_text(encoding="utf-8")


def test_dockerfile_base_is_pinned_by_digest():
    froms = [line for line in _read("Dockerfile").splitlines() if line.startswith("FROM ")]
    assert froms
    for line in froms:
        assert re.search(r"@sha256:[0-9a-f]{64}\b", line), line


def test_plugin_icon_is_a_file_inside_the_plugin():
    import json

    manifest = json.loads(_read("plugins/grokmap/.claude-plugin/plugin.json"))
    icon = manifest["icon"]
    assert icon.startswith("./") and ".." not in icon
    path = ROOT / "plugins/grokmap" / icon[2:]
    assert path.is_file() and path.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
