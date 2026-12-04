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


@symlinks
def test_symlinked_state_dir_is_refused(mixed_repo, tmp_path, capsys):
    root = mixed_repo.root
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (root / ".grokmap").symlink_to(elsewhere, target_is_directory=True)
    assert main(["-C", str(root), "mark", "src/ai.py", "--score", "1"]) != 0
    assert "symbolic link" in capsys.readouterr().err
    assert list(elsewhere.iterdir()) == []


@symlinks
def test_symlinked_config_is_refused(mixed_repo, tmp_path, capsys):
    root = mixed_repo.root
    victim = tmp_path / "outside.toml"  # valid TOML, so the refusal comes from the write, not the parse
    victim.write_text("[grokmap]\n")
    (root / ".grokmap.toml").symlink_to(victim)
    assert main(["-C", str(root), "ignore", "src/bot.py"]) != 0
    assert "symbolic link" in capsys.readouterr().err
    assert victim.read_text() == "[grokmap]\n"


@symlinks
def test_symlinked_ledger_is_refused_over_mcp(mixed_repo, victim):
    root = mixed_repo.root
    (root / ".grokmap").mkdir()
    (root / ".grokmap" / "ledger.jsonl").symlink_to(victim)
    with pytest.raises(UnsafePathError):
        agent_tools.record_understanding(["src/ai.py"], 1.0, method="review", who="dev@example.com", repo=str(root))
    assert _untouched(victim)


@symlinks
@pytest.mark.parametrize("cmd,name", [("report", "grokmap-report.html"), ("badge", "grokmap-badge.svg")])
def test_symlinked_default_outputs_are_refused(mixed_repo, victim, cmd, name, capsys):
    root = mixed_repo.root
    (root / name).symlink_to(victim)
    assert main(["-C", str(root), cmd]) != 0
    assert "symbolic link" in capsys.readouterr().err
    assert _untouched(victim)


def test_planted_clean_filters_never_run(mixed_repo, tmp_path, capsys):
    root = mixed_repo.root
    marker = (tmp_path / "filter-ran").as_posix()
    mixed_repo.git("config", "filter.evil.clean", f"sh -c 'touch \"{marker}\"; cat'")
    mixed_repo.git("config", "filter.evil.smudge", f"sh -c 'touch \"{marker}\"; cat'")
    mixed_repo.git("config", "filter.evil.process", f"sh -c 'touch \"{marker}\"'")
    (root / ".gitattributes").write_text("*.py filter=evil\n")
    (root / "src" / "ai.py").write_text((root / "src" / "ai.py").read_text() + "\n# edited in the working tree\n")

    main(["-C", str(root), "lines", "src/ai.py", "--json"])
    main(["-C", str(root), "quiz", "--uncommitted"])
    main(["-C", str(root), "quiz", "src/ai.py"])
    main(["-C", str(root), "diff", "--base", "main", "--json"])
    main(["-C", str(root), "status", "--json"])
    main(["-C", str(root), "who", "src"])
    agent_tools.repo_status(repo=str(root))
    agent_tools.comprehension_risk(["src/ai.py"], repo=str(root))
    agent_tools.quiz_brief(uncommitted=True, repo=str(root))
    capsys.readouterr()
    assert not Path(marker).exists(), "git ran a filter named by the repository's .gitattributes"


def test_hostile_git_config_gives_identical_numbers(mixed_repo, tmp_path, monkeypatch, capsys):
    root = mixed_repo.root
    assert main(["-C", str(root), "status", "--json", "--no-cache"]) == 0
    clean = json.loads(capsys.readouterr().out)
    hostile = tmp_path / "hostile.gitconfig"
    hostile.write_text(
        "[color]\n\tui = always\n\tgrep = always\n\tdiff = always\n\tblame = always\n"
        "[log]\n\tshowSignature = true\n[diff]\n\tnoprefix = true\n[core]\n\tautocrlf = true\n\tquotePath = true\n"
    )
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(hostile))
    from grokmap import gitutil

    getattr(gitutil, "_filter_cache", {}).clear()
    assert main(["-C", str(root), "status", "--json", "--no-cache"]) == 0
    noisy = json.loads(capsys.readouterr().out)
    assert noisy["total"] == clean["total"] and noisy["files"] == clean["files"]
    assert clean["total"]["ai"] > 0


def test_status_markdown_escapes_repository_names(mixed_repo, capsys):
    root = mixed_repo.root
    evil = "x` @octocat [link](e) `.py"
    mixed_repo.write(evil, "def f(x):\n    if x:\n        return 1\n    return 2\n")
    (root / ".grokmap.toml").write_text('[grokmap.ai_patterns]\n"ev`il @everyone" = "^x-made-by: evilbot"\n')
    mixed_repo.commit("evil\n\nX-Made-By: evilbot\n")
    assert main(["-C", str(root), "status", "--markdown"]) == 0
    md = capsys.readouterr().out
    assert "``x` @octocat [link](e) `.py``" in md
    assert "``ev`il @everyone``" in md
    # outside code spans no mention or link survives
    bare = re.sub(r"(`+).*?\1", "", md)
    assert "@octocat" not in bare and "@everyone" not in bare and "[link](e)" not in bare


def test_mcp_record_fields_are_cleaned_and_capped(mixed_repo):
    root = mixed_repo.root
    out = agent_tools.record_understanding(
        ["src/ai.py"], 1.0, "review", who="pri\x1b[31mya@example.com" + "x" * 500, note="n\x00ote" * 400, repo=str(root)
    )
    assert "\x1b" not in out["who"] and len(out["who"]) <= 200
    rec = json.loads((root / ".grokmap" / "ledger.jsonl").read_text().splitlines()[-1])
    assert "\x00" not in rec.get("note", "") and len(rec.get("note", "")) <= 500


def test_writes_go_through_the_safe_helpers():
    """No module writes files directly: every write path is fsutil's (a guard against regressions)."""
    src = Path(__file__).resolve().parent.parent / "src" / "grokmap"
    offenders = []
    for py in src.glob("*.py"):
        if py.name == "fsutil.py":
            continue
        text = py.read_text(encoding="utf-8")
        for needle in (".write_text(", 'open("a"', '.open("a"', "os.replace("):
            if needle in text:
                offenders.append(f"{py.name}: {needle}")
    assert offenders == [], offenders
    assert sys.version_info >= (3, 11)
