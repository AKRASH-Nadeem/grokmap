"""tour, digest, owners, the agent trailer hook, init --ci, the shields badge and the harder quiz."""

import json
import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta

import yaml
from conftest import CLAUDE_TRAILER

from grokmap import digest, hook, owners
from grokmap.cli import main
from grokmap.config import load_config
from grokmap.detect import Detector
from grokmap.gitutil import CommitInfo
from grokmap.ledger import ledger_path


def _pay(repo):
    repo.write("src/pay/charge.py", "def charge(c):\n    if c <= 0:\n        raise ValueError(c)\n    return c * 100\n")
    repo.commit("charge" + CLAUDE_TRAILER)
    return repo.root


def test_tour_writes_nothing_and_points_at_the_riskiest_file(mixed_repo, capsys):
    root = _pay(mixed_repo)
    before = sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if ".git/" not in p.as_posix() + "/")
    assert main(["-C", str(root), "tour"]) == 0
    out = capsys.readouterr().out
    after = sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if ".git/" not in p.as_posix() + "/")
    assert before == after  # not even the cache
    assert "1. How much of this code AI wrote" in out and "Comprehension debt" in out
    assert "grokmap quiz src/" in out


def test_tour_explains_when_no_ai_code_is_found(repo, capsys):
    repo.write("a.py", "x = 1\n")
    repo.commit("human")
    assert main(["-C", str(repo.root), "tour"]) == 0
    out = capsys.readouterr().out
    assert "None of the" in out and "hook install --trailer" in out


def test_owners_from_config_win_over_codeowners(mixed_repo, capsys):
    root = _pay(mixed_repo)
    (root / ".github").mkdir()
    (root / ".github" / "CODEOWNERS").write_text("* @everyone\n/src/pay/ @payments-team\n")
    rules = owners.rules(root, load_config(root))
    assert owners.owners_for("src/pay/charge.py", rules) == ["@payments-team"]  # last match wins
    assert owners.owners_for("src/ai.py", rules) == ["@everyone"]

    (root / ".grokmap.toml").write_text('[grokmap.owners]\n"src/pay/**" = ["priya@example.com"]\n')
    cfg = load_config(root)
    assert owners.owners_for("src/pay/charge.py", owners.rules(root, cfg)) == ["priya@example.com"]
    assert owners.checked("priya@example.com", {"Priya@Example.com": 3})
    assert owners.checked("@priya", {"priya@example.com": 3})
    assert not owners.checked("@sam", {"priya@example.com": 3})

    assert main(["-C", str(root), "who", "src/pay"]) == 0
    assert "Owners: priya@example.com (not verified yet)" in capsys.readouterr().out
    assert main(["-C", str(root), "mark", "src/pay/charge.py", "--score", "1", "--who", "priya@example.com"]) == 0
    capsys.readouterr()
    assert main(["-C", str(root), "who", "src/pay"]) == 0
    assert "priya@example.com (checked)" in capsys.readouterr().out
    assert main(["-C", str(root), "status", "--json"]) == 0
    files = json.loads(capsys.readouterr().out)["files"]
    assert files["src/pay/charge.py"]["owners"] == ["priya@example.com"]


def test_pr_diff_flags_critical_paths_and_owners(mixed_repo, capsys):
    root = mixed_repo.root
    (root / ".grokmap.toml").write_text('[grokmap]\ncritical = ["src/pay/**"]\n[grokmap.owners]\n"src/pay/**" = ["@priya"]\n')
    mixed_repo.commit("config")
    mixed_repo.git("checkout", "-q", "-b", "feature")
    _pay(mixed_repo)
    assert main(["-C", str(root), "diff", "--base", "main", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["critical_unread"] == 4 and data["files"][0]["critical"] and data["files"][0]["owners"] == ["@priya"]
    assert main(["-C", str(root), "diff", "--base", "main", "--markdown"]) == 0
    md = capsys.readouterr().out
    assert "on critical paths" in md and "Owners of the unverified code: `@priya`" in md
    assert main(["-C", str(root), "diff", "--base", "main", "--max-unread-critical", "0"]) == 1
    assert main(["-C", str(root), "diff", "--base", "main", "--max-unread-critical", "10"]) == 0


def test_digest_counts_the_week(mixed_repo, capsys):
    root = _pay(mixed_repo)
    assert main(["-C", str(root), "mark", "src/pay/charge.py", "--score", "1", "--who", "sam@example.com"]) == 0
    capsys.readouterr()
    cfg = load_config(root)
    d = digest.compute(root, cfg, days=7)
    assert d["checked_lines"] == 4 and d["checked_by"] == {"sam@example.com": 4}
    assert d["understood_pct"] > d["understood_pct_before"] == 0.0
    assert d["added_ai"] == {}  # the demo commits are dated 2026-01, long before this week
    md = digest.render_markdown(d)
    assert md.startswith(digest.MARKER) and "`sam@example.com` (4)" in md and "0% → " in md

    # a record older than the window doesn't count as checked this week
    p = ledger_path(root)
    rec = json.loads(p.read_text().splitlines()[0])
    rec["at"] = (datetime.now(UTC) - timedelta(days=30)).isoformat()
    p.write_text(json.dumps(rec) + "\n")
    d = digest.compute(root, cfg, days=7)
    assert d["checked_lines"] == 0 and d["understood_pct"] == d["understood_pct_before"]


def test_trailer_hook_tags_agent_commits_only(tmp_path):
    msg = tmp_path / "MSG"
    msg.write_text("Fix the refund rounding\n\n# Please enter the commit message\n# Lines starting with '#' are ignored\n")
    assert not hook.add_trailer(msg, "", {})  # a person committing: untouched
    assert hook.add_trailer(msg, "", {"CLAUDECODE": "1"})
    text = msg.read_text()
    assert text.startswith("Fix the refund rounding\n\nAssisted-by: Claude Code\n")
    assert "# Please enter the commit message" in text  # git's help block stays at the end
    assert not hook.add_trailer(msg, "", {"CLAUDECODE": "1"})  # never twice
    assert not hook.add_trailer(msg, "merge", {"CLAUDECODE": "1"})

    msg.write_text("Add refunds\n\nSigned-off-by: Dev <dev@example.com>\n")
    assert hook.add_trailer(msg, "message", {"GROKMAP_AGENT": "Cursor\x1b[31m"})
    assert msg.read_text() == "Add refunds\n\nSigned-off-by: Dev <dev@example.com>\nAssisted-by: Cursor[31m\n"

    detector = Detector.build()
    for name, tool in (("Claude Code", "claude"), ("Cursor", "cursor"), ("Gemini CLI", "gemini")):
        info = CommitInfo("abc", "Dev", "dev@example.com", 0, f"Work\n\nAssisted-by: {name}\n")
        assert detector.tool_for(info) == tool


def test_trailer_hook_end_to_end(repo):
    root = repo.root
    assert main(["-C", str(root), "hook", "install", "--trailer"]) == 0
    assert (root / ".git" / "hooks" / "prepare-commit-msg").exists()
    repo.write("a.py", "x = 1\n")
    repo.git("add", "-A")
    env = {**os.environ, "CLAUDECODE": "1", "PATH": os.path.dirname(sys.executable) + os.pathsep + os.environ["PATH"]}
    subprocess.run(["git", "commit", "-q", "-m", "agent change"], cwd=root, check=True, env=env)
    assert "Assisted-by: Claude Code" in repo.git("log", "-1", "--format=%B")
    repo.write("b.py", "y = 2\n")
    repo.git("add", "-A")
    env.pop("CLAUDECODE")
    subprocess.run(["git", "commit", "-q", "-m", "my change"], cwd=root, check=True, env=env)
    assert "Assisted-by" not in repo.git("log", "-1", "--format=%B")
    assert main(["-C", str(root), "hook", "uninstall", "--trailer"]) == 0
    assert not (root / ".git" / "hooks" / "prepare-commit-msg").exists()


def test_init_ci_writes_a_valid_workflow(mixed_repo, capsys):
    root = mixed_repo.root
    assert main(["-C", str(root), "init", "--ci"]) == 0
    wf = root / ".github" / "workflows" / "grokmap.yml"
    data = yaml.safe_load(wf.read_text())
    triggers = data.get("on", data.get(True))  # YAML 1.1 reads a bare `on` as true
    assert triggers["push"]["branches"] == ["main"] and "schedule" in triggers
    step = data["jobs"]["grokmap"]["steps"][1]
    assert step["uses"] == "Aadithya-kl/grokmap@v0" and "badge" in step["with"] and "digest" in step["with"]
    wf.write_text("mine\n")
    assert main(["-C", str(root), "init", "--ci"]) == 0
    assert wf.read_text() == "mine\n" and "left it alone" in capsys.readouterr().out


def test_badge_endpoint_json(mixed_repo):
    root = mixed_repo.root
    assert main(["-C", str(root), "badge", "--json", "-o", str(root / "b.json")]) == 0
    data = json.loads((root / "b.json").read_text())
    assert data["schemaVersion"] == 1 and data["label"] == "comprehension debt" and data["message"].endswith("%")


def test_hard_quiz_level(mixed_repo, capsys):
    root = _pay(mixed_repo)
    assert main(["-C", str(root), "quiz", "src/pay", "--level", "hard"]) == 0
    out = capsys.readouterr().out
    assert "Harder quiz requested" in out and "Ask **4 questions" in out
    assert main(["-C", str(root), "quiz", "src/pay"]) == 0
    assert "Harder quiz" not in capsys.readouterr().out
