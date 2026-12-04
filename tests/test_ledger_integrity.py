"""0.8.0 ledger integrity: malformed records, legacy methods, scores, identities, context keys."""

import json

import pytest
from conftest import CLAUDE_TRAILER

from grokmap.cli import main
from grokmap.ledger import ledger_path, load_ledger


def _write_ledger(repo, *records):
    p = ledger_path(repo.root)
    p.parent.mkdir(exist_ok=True)
    p.write_text("".join((r if isinstance(r, str) else json.dumps(r)) + "\n" for r in records), encoding="utf-8")


GOOD = {
    "v": 1,
    "path": "src/ai.py",
    "who": "a@x.io",
    "score": 1,
    "method": "quiz",
    "at": "2026-02-01T00:00:00Z",
    "lines": "abcdef12",
}


@pytest.mark.parametrize("at", ["2026-01-01T00:00:00", 5, None, [], "yesterday"])
def test_bad_or_naive_times_never_crash(mixed_repo, at, capsys):
    _write_ledger(mixed_repo, {**GOOD, "at": at}, GOOD)
    recs = load_ledger(mixed_repo.root)
    if at == "2026-01-01T00:00:00":  # naive: taken as UTC, kept
        assert len(recs) == 2 and recs[0].at.tzinfo is not None
    else:
        assert len(recs) == 1
        assert "malformed" in capsys.readouterr().err
    assert main(["-C", str(mixed_repo.root), "status", "--json"]) == 0
    assert main(["-C", str(mixed_repo.root), "progress", "--json"]) == 0


@pytest.mark.parametrize("score", ["NaN", "Infinity", "-0.1", "1.5", '"high"'])
def test_impossible_scores_are_skipped(mixed_repo, score):
    bad = json.dumps({**GOOD, "score": 0}).replace('"score": 0', f'"score": {score}')
    _write_ledger(mixed_repo, bad, GOOD)
    assert len(load_ledger(mixed_repo.root, warn=False)) == 1


def test_non_object_lines_and_bad_types_are_skipped(mixed_repo):
    _write_ledger(mixed_repo, "[1, 2]", '"text"', {**GOOD, "path": 5}, {**GOOD, "lines": 7}, "{not json", GOOD)
    assert len(load_ledger(mixed_repo.root, warn=False)) == 1


def test_duplicate_records_from_union_merges_count_once(mixed_repo):
    _write_ledger(mixed_repo, GOOD, GOOD, {**GOOD, "who": "b@x.io"})
    assert len(load_ledger(mixed_repo.root)) == 2


def test_wrote_is_gone_and_old_wrote_records_count_as_review(mixed_repo, capsys):
    with pytest.raises(SystemExit):
        main(["-C", str(mixed_repo.root), "mark", "src/ai.py", "--score", "0.1", "--method", "wrote"])
    capsys.readouterr()
    _write_ledger(mixed_repo, {**GOOD, "method": "wrote", "score": 0.1})
    (rec,) = load_ledger(mixed_repo.root)
    assert rec.method == "review"


@pytest.mark.parametrize("raw,want", [("0.85", 0.85), ("1", 1.0), ("0", 0.0), ("80", 0.8), ("100", 1.0), (2, 0.02)])
def test_scores_accept_fractions_and_whole_percentages(raw, want):
    from grokmap.config import parse_score

    assert parse_score(raw) == pytest.approx(want)


@pytest.mark.parametrize("raw", ["1.5", "-0.1", "nan", "inf", "250", "85.5", "high"])
def test_ambiguous_scores_are_errors(raw):
    from grokmap.config import parse_score

    with pytest.raises(ValueError, match="score must"):
        parse_score(raw)


def test_mark_rejects_1_5_instead_of_recording_0_015(mixed_repo, capsys):
    assert main(["-C", str(mixed_repo.root), "mark", "src/ai.py", "--score", "1.5"]) == 2
    assert "score must" in capsys.readouterr().err
    assert not ledger_path(mixed_repo.root).exists()
    assert main(["-C", str(mixed_repo.root), "mark", "src/ai.py", "--score", "80"]) == 0
    assert load_ledger(mixed_repo.root)[0].score == pytest.approx(0.8)


def test_config_set_pass_score_uses_the_same_rule(mixed_repo, capsys):
    root = str(mixed_repo.root)
    assert main(["-C", root, "config", "set", "pass_score", "80"]) == 0
    assert "pass_score = 0.8" in (mixed_repo.root / ".grokmap.toml").read_text()
    assert main(["-C", root, "config", "set", "pass_score", "1.5"]) != 0
    capsys.readouterr()


@pytest.mark.parametrize("email", ["noreply@anthropic.com", "copilot-swe-agent@users.noreply.github.com"])
def test_an_agent_identity_is_never_recorded_as_understanding(mixed_repo, email, capsys):
    from grokmap import agent_tools

    root = mixed_repo.root
    mixed_repo.git("config", "user.email", email)  # a sandbox where git's user is the agent
    with pytest.raises(ValueError, match="AI agent identity"):
        agent_tools.record_understanding(["src/ai.py"], 1.0, method="review", repo=str(root))
    with pytest.raises(ValueError, match="AI agent identity"):
        agent_tools.quiz_brief(["src/ai.py"], repo=str(root))
    assert main(["-C", str(root), "mark", "src/ai.py", "--score", "1"]) == 2
    assert "AI agent identity" in capsys.readouterr().err
    assert not ledger_path(root).exists()
    # naming the person works
    assert main(["-C", str(root), "mark", "src/ai.py", "--score", "1", "--who", "priya@example.com"]) == 0


F_PY = """
def get(d, key, default_value):
    y = d.get(key)
    if y is None:
        return default_value
    return y
"""


def _f_repo(repo):
    repo.write("f.py", F_PY)
    repo.commit("add f" + CLAUDE_TRAILER)
    return repo


def _states(root):
    from grokmap.config import Config
    from grokmap.lines import file_lines

    return {e["line"]: e["state"] for e in file_lines(root, Config(), "f.py")["lines"]}


def _add_copy(repo):
    text = (repo.root / "f.py").read_text() + "\n\ndef other(z):\n    if y is None:\n        return default_value\n    return z\n"
    (repo.root / "f.py").write_text(text)
    repo.commit("copy" + CLAUDE_TRAILER)


def test_understanding_does_not_spread_to_identical_lines_added_later(repo):
    _f_repo(repo)
    assert main(["-C", str(repo.root), "mark", "f.py:3-4", "--score", "1", "--who", "p@x.io"]) == 0
    _add_copy(repo)
    states = _states(repo.root)
    assert [n for n, s in states.items() if s == "understood"] == [3, 4]
    assert states[9] == states[10] == "unread"


def test_whitespace_only_edits_keep_understanding(repo):
    _f_repo(repo)
    main(["-C", str(repo.root), "mark", "f.py", "--score", "1", "--who", "p@x.io"])
    p = repo.root / "f.py"
    p.write_text(p.read_text().replace("    ", "\t").replace("y = d.get(key)", "y  =  d.get(key)"))
    repo.commit("reformat" + CLAUDE_TRAILER)
    assert set(_states(repo.root).values()) == {"understood"}


def test_legacy_v1_records_only_cover_lines_committed_before_them(repo):
    from grokmap.scan import line_hash, normalize

    _f_repo(repo)
    hashes = "".join(line_hash(normalize(x)) for x in ("if y is None:", "return default_value"))
    _write_ledger(repo, {**GOOD, "path": "f.py", "lines": hashes, "at": "2026-11-01T00:00:00Z"})
    _add_copy(repo)  # the test repo's commits are dated January 2026, so make this one later
    (repo.root / "f.py").write_text((repo.root / "f.py").read_text() + "\n# later\n")
    repo.git("add", "-A")
    repo.git(
        "commit", "-q", "--amend", "--no-edit", "--date", "2026-11-20T00:00:00", env={"GIT_COMMITTER_DATE": "2026-11-20T00:00:00"}
    )
    states = _states(repo.root)
    assert states[3] == states[4] == "understood"  # existed when the v1 record was made
    assert states[9] == states[10] == "unread"  # added afterwards


def test_understanding_follows_a_renamed_file(repo):
    _f_repo(repo)
    main(["-C", str(repo.root), "mark", "f.py", "--score", "1", "--who", "p@x.io"])
    repo.git("mv", "f.py", "g.py")
    repo.commit("rename")
    from grokmap.config import Config
    from grokmap.lines import file_lines
    from grokmap.quiz import build_targets
    from grokmap.scan import scan_repo
    from grokmap.score import evaluate

    cfg = Config()
    scan = scan_repo(repo.root, cfg)
    assert evaluate(scan, load_ledger(repo.root), cfg).files["g.py"].unread == 0
    assert {e["state"] for e in file_lines(repo.root, cfg, "g.py")["lines"]} == {"understood"}
    assert build_targets(repo.root, cfg, "p@x.io", scan, ["g.py"], None, False, False) == []


def test_cli_paths_are_relative_to_the_current_folder(mixed_repo, monkeypatch, capsys):
    root = mixed_repo.root
    monkeypatch.chdir(root / "src")
    assert main(["mark", "ai.py:1-3", "--score", "1", "--who", "p@x.io"]) == 0
    assert {r.path for r in load_ledger(root)} == {"src/ai.py"}
    assert main(["mark", str(root / "src" / "bot.py"), "--score", "1", "--who", "p@x.io"]) == 0
    assert {r.path for r in load_ledger(root)} == {"src/ai.py", "src/bot.py"}  # absolute paths too
    capsys.readouterr()

    assert main(["lines", "ai.py", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["path"] == "src/ai.py"
    assert main(["quiz", "ai.py", "--format", "json"]) == 0
    assert [t["path"] for t in json.loads(capsys.readouterr().out)["targets"]] == ["src/ai.py"]
    assert main(["who", "."]) == 0
    assert "no scanned files" not in capsys.readouterr().out
    assert main(["ignore", "human.py"]) == 0
    assert '"src/human.py"' in (root / ".grokmap.toml").read_text()
    assert main(["critical", "ai.py"]) == 0
    assert '"src/ai.py"' in (root / ".grokmap.toml").read_text()
    # outside the repository is an error, not a leaked absolute path
    assert main(["mark", "../../elsewhere.py", "--score", "1", "--who", "p@x.io"]) == 2
    assert "outside the repository" in capsys.readouterr().err
    # with -C, paths stay relative to the repository root
    assert main(["-C", str(root), "lines", "src/ai.py", "--json"]) == 0


def test_a_typo_is_an_error_not_already_understood(mixed_repo, capsys):
    from grokmap import agent_tools

    root = str(mixed_repo.root)
    assert main(["-C", root, "quiz", "src/clinet.py"]) == 2
    assert "no tracked file matches 'src/clinet.py'" in capsys.readouterr().err
    with pytest.raises(ValueError, match="no tracked file matches"):
        agent_tools.quiz_brief(["nope.py"], repo=root)
    assert agent_tools.who_understands("nope.py", repo=root)["found"] is False
    assert agent_tools.comprehension_risk(["nope.py"], repo=root)["results"][0]["found"] is False


def test_empty_scopes_say_why(mixed_repo, capsys):
    root = str(mixed_repo.root)
    assert main(["-C", root, "quiz", "--staged"]) == 0
    assert "No staged changes." in capsys.readouterr().out
    assert main(["-C", root, "quiz", "--uncommitted"]) == 0
    assert "No uncommitted changes." in capsys.readouterr().out
    assert main(["-C", root, "quiz", "src/human.py"]) == 0
    out = capsys.readouterr().out
    assert "No AI-written code in scope" in out and "already understands" not in out
    main(["-C", root, "mark", "src/ai.py", "--score", "1"])
    capsys.readouterr()
    assert main(["-C", root, "quiz", "src/ai.py", "--format", "json"]) == 0
    assert "already understands" in json.loads(capsys.readouterr().out)["nothing_reason"]


def test_recording_nothing_is_an_error(mixed_repo):
    from grokmap import agent_tools

    (mixed_repo.root / "blank.py").write_text("\n\n}\n")
    mixed_repo.commit("blank")
    with pytest.raises(ValueError, match="nothing to record"):
        agent_tools.record_understanding(["blank.py"], 1.0, method="review", who="p@x.io", repo=str(mixed_repo.root))


@pytest.mark.parametrize("since", ["2026-01-01", "6 months ago", "2 weeks"])
def test_trend_since_accepts_dates_and_relative_times(mixed_repo, since):
    assert main(["-C", str(mixed_repo.root), "trend", "--since", since, "--json"]) == 0


def test_trend_since_garbage_is_an_error(mixed_repo, capsys):
    from grokmap import agent_tools

    assert main(["-C", str(mixed_repo.root), "trend", "--since", "banana"]) == 2
    assert "since must be" in capsys.readouterr().err
    with pytest.raises(ValueError, match="since must be"):
        agent_tools.ai_trend(since="--output=/tmp/x", repo=str(mixed_repo.root))


# --- 2.1: one call can't mark the whole repository understood ---------------------------------


def test_mcp_quiz_records_need_the_brief_and_stay_inside_it(mixed_repo):
    from grokmap import agent_tools

    root = str(mixed_repo.root)
    with pytest.raises(ValueError, match="needs the quiz_id"):
        agent_tools.record_understanding(["src/ai.py"], 1.0, repo=root)
    brief = agent_tools.quiz_brief(["src/ai.py"], repo=root)
    qid = brief["quiz_id"]
    assert qid and brief["record_with"]["quiz_id"] == qid
    with pytest.raises(ValueError, match="was not in quiz"):
        agent_tools.record_understanding(["src/bot.py"], 1.0, repo=root, quiz_id=qid)
    with pytest.raises(ValueError, match="goes beyond"):
        agent_tools.record_understanding(["src/ai.py:1-500"], 1.0, repo=root, quiz_id=qid)
    with pytest.raises(ValueError, match="unknown quiz_id"):
        agent_tools.record_understanding(None, 1.0, repo=root, quiz_id="0" * 16)
    with pytest.raises(ValueError, match="was a brief for"):
        agent_tools.record_understanding(None, 1.0, who="ceo@corp.com", repo=root, quiz_id=qid)
    out = agent_tools.record_understanding(None, 0.75, repo=root, quiz_id=qid)  # paths default to the brief
    assert out["files"] == ["src/ai.py"] and out["lines"] == 7
    rec = json.loads(ledger_path(mixed_repo.root).read_text().splitlines()[-1])
    assert rec["v"] == 2 and rec["quiz_id"] == qid and rec["source"] == "mcp"


@pytest.mark.parametrize("path", [".", "", "src", ".git/config", "untracked.py"])
def test_mcp_refuses_the_repo_folders_git_internals_and_untracked_files(mixed_repo, path):
    from grokmap import agent_tools

    (mixed_repo.root / "untracked.py").write_text("x = 1\n")
    with pytest.raises(ValueError):
        agent_tools.record_understanding([path], 1.0, method="review", repo=str(mixed_repo.root))
    assert not ledger_path(mixed_repo.root).exists()


def test_mcp_dedupes_paths_and_caps_lines(mixed_repo, monkeypatch):
    from grokmap import agent_tools

    root = str(mixed_repo.root)
    out = agent_tools.record_understanding(["src/bot.py"] * 3000, 1.0, method="review", repo=root)
    assert out["recorded"] == 1 and len(ledger_path(mixed_repo.root).read_text().splitlines()) == 1
    monkeypatch.setattr(agent_tools, "MAX_RECORD_LINES", 6)
    with pytest.raises(ValueError, match="limit is 6"):
        agent_tools.record_understanding(["src/ai.py"], 1.0, method="review", repo=root)


def test_pair_needs_someone_other_than_the_git_user(mixed_repo):
    from grokmap import agent_tools

    root = str(mixed_repo.root)
    with pytest.raises(ValueError, match="pair needs who"):
        agent_tools.record_understanding(["src/bot.py"], 1.0, method="pair", repo=root)
    assert agent_tools.record_understanding(["src/bot.py"], 1.0, method="pair", who="sam@x.io", repo=root)["recorded"]


def test_cli_mark_asks_before_marking_the_whole_repository(mixed_repo, monkeypatch, capsys):
    root = str(mixed_repo.root)
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    assert main(["-C", root, "mark", ".", "--score", "1", "--who", "ceo@corp.com"]) == 2
    assert "--yes" in capsys.readouterr().err and not ledger_path(mixed_repo.root).exists()
    assert main(["-C", root, "mark", ".", "--score", "1", "--who", "ceo@corp.com", "--yes"]) == 0
    assert json.loads(ledger_path(mixed_repo.root).read_text().splitlines()[0])["source"] == "cli"


def test_mcp_server_asks_the_person_to_confirm_when_it_can(mixed_repo, monkeypatch):
    pytest.importorskip("mcp")
    import asyncio

    from grokmap import agent_tools, mcp_server

    monkeypatch.chdir(mixed_repo.root)
    monkeypatch.setattr(mcp_server, "ALLOWED", [])
    qid = agent_tools.quiz_brief(["src/ai.py"])["quiz_id"]

    class Ctx:
        def __init__(self, accept):
            self.accept = accept
            self.asked = []
            self.client_capabilities = type("Caps", (), {"elicitation": object()})()
            self.session = type(
                "S", (), {"client_params": type("P", (), {"client_info": type("I", (), {"name": "Claude Code"})()})()}
            )()

        async def elicit(self, message, schema):
            self.asked.append(message)
            return type("R", (), {"action": "accept" if self.accept else "decline", "data": schema(confirm=self.accept)})()

    from mcp.server.mcpserver.exceptions import ToolError

    no = Ctx(False)
    with pytest.raises(ToolError, match="did not confirm"):
        asyncio.run(mcp_server.record_understanding(0.8, quiz_id=qid, ctx=no))
    assert "Record 0.80 (understood) for dev@example.com on 1 file (7 lines)?" in no.asked
    assert not ledger_path(mixed_repo.root).exists()
    asyncio.run(mcp_server.record_understanding(0.8, quiz_id=qid, ctx=Ctx(True)))
    rec = json.loads(ledger_path(mixed_repo.root).read_text().splitlines()[-1])
    assert rec["source"] == "mcp:Claude Code" and rec["confirmed"] is True
    asyncio.run(mcp_server.record_understanding(0.8, quiz_id=qid, ctx=None))  # no elicitation support
    assert json.loads(ledger_path(mixed_repo.root).read_text().splitlines()[-1])["confirmed"] is False
