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
