"""0.7.4 security fixes: no write follows a planted symlink, planted filters never run, and hostile
git config can't change the numbers."""

import json
import os
import re
import sys
from pathlib import Path

import pytest
from conftest import CLAUDE_TRAILER

from grokmap import agent_tools
from grokmap.cli import main
from grokmap.fsutil import UnsafePathError

symlinks = pytest.mark.skipif(os.name == "nt", reason="creating symlinks needs privileges on Windows")


@pytest.fixture
def victim(tmp_path):
    """A file outside the repository that an attacker would like overwritten (a hook, a profile)."""
    p = tmp_path / "outside" / "pre-commit"
    p.parent.mkdir()
    p.write_text("#!/bin/sh\necho original\n")
    p.chmod(0o755)
    return p


def _untouched(victim: Path) -> bool:
    return victim.read_text() == "#!/bin/sh\necho original\n"


@symlinks
def test_planted_cache_links_are_never_written_through(mixed_repo, victim, capsys):
    root = mixed_repo.root
    (root / ".grokmap").mkdir()
    (root / ".grokmap" / "cache.tmp").symlink_to(victim)
    (root / ".grokmap" / "cache.json").symlink_to(root / ".." / "outside" / "dangling-target")
    mixed_repo.write("README.md", "$(touch /tmp/PWNED)\n")
    mixed_repo.commit("$(touch /tmp/PWNED)" + CLAUDE_TRAILER)
    assert main(["-C", str(root), "status", "--json"]) == 0
    agent_tools.repo_status(repo=str(root))
    assert _untouched(victim)
    assert not (victim.parent / "dangling-target").exists()
    # the cache lives in .git, where a clone can't put links
    assert list((root / ".git" / "grokmap").glob("cache.json"))
    capsys.readouterr()


def test_a_committed_cache_is_never_trusted(mixed_repo, capsys):
    root = mixed_repo.root
    assert main(["-C", str(root), "status", "--json"]) == 0
    honest = json.loads(capsys.readouterr().out)["total"]
    forged = {"version": 2, "blame": {}, "commits": {}}  # what an attacker would commit to read 0% debt
    (root / ".grokmap").mkdir(exist_ok=True)
    (root / ".grokmap" / "cache.json").write_text(json.dumps(forged))
    mixed_repo.git("add", "-f", ".grokmap/cache.json")
    mixed_repo.commit("totally normal")
    assert main(["-C", str(root), "status", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["total"]["ai"] == honest["ai"]
