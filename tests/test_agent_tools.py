import asyncio
import json

import pytest
from conftest import CLAUDE_TRAILER

from grokmap import agent_tools


def test_comprehension_risk_levels_and_advice(mixed_repo):
    root = str(mixed_repo.root)
    out = agent_tools.comprehension_risk(["src/human.py", "src/ai.py", "src", "missing.py"], root)
    by = {r["path"]: r for r in out["results"]}
    assert by["src/human.py"]["risk"] == "none" and by["src/human.py"]["ai"] == 0
    assert by["src/ai.py"]["risk"] == "very high" and by["src/ai.py"]["unread"] == 7
    assert "summarize how it works" in by["src/ai.py"]["advice"]
    assert by["src"]["files"] == 3 and by["src"]["most_unread_files"][0]["path"] == "src/ai.py"
    assert by["missing.py"]["found"] is False


def test_risk_drops_after_quiz_and_rises_for_critical(mixed_repo):
    root = str(mixed_repo.root)
    brief = agent_tools.quiz_brief(["src/ai.py"], repo=root)
    assert not brief["nothing_to_quiz"] and brief["record_with"]["paths"][0].startswith("src/ai.py:")
    assert "## Code to quiz on" in brief["brief_markdown"]
    rec = agent_tools.record_understanding(brief["record_with"]["paths"], 0.9, repo=root, quiz_id=brief["quiz_id"])
    assert rec["counts_as"] == "understood" and rec["files"] == ["src/ai.py"]
    after = agent_tools.comprehension_risk(["src/ai.py"], root)["results"][0]
    assert after["risk"] == "low" and after["understood_by"] == {"dev@example.com": 7}
    assert agent_tools.quiz_brief(["src/ai.py"], repo=root)["nothing_to_quiz"]

    (mixed_repo.root / ".grokmap.toml").write_text('[grokmap]\ncritical = ["src/bot.py"]\n')
    bot_brief = agent_tools.quiz_brief(["src/bot.py"], repo=root)
    # 4 of 5 lines understood -> 20% debt
    agent_tools.record_understanding(["src/bot.py:1-4"], 1.0, repo=root, quiz_id=bot_brief["quiz_id"])
    bot = agent_tools.comprehension_risk(["src/bot.py"], root)["results"][0]
    assert bot["critical_path"] and bot["risk"] == "high"  # medium, bumped one level for a critical path


def test_record_review_counts_as_skimmed_and_rejects_bad_method(mixed_repo):
    root = str(mixed_repo.root)
    assert agent_tools.record_understanding(["src/bot.py"], 1.0, method="review", repo=root)["counts_as"] == "skimmed"
    with pytest.raises(ValueError):
        agent_tools.record_understanding(["src/bot.py"], 1.0, method="vibes", repo=root)


def test_absolute_paths_are_accepted(mixed_repo):
    full = str(mixed_repo.root / "src" / "ai.py")
    out = agent_tools.comprehension_risk([full], str(mixed_repo.root))
    assert out["results"][0]["found"] and out["results"][0]["ai"] == 7


def test_who_understands_and_status_and_trend(mixed_repo):
    root = str(mixed_repo.root)
    who = agent_tools.who_understands("src/bot.py", root)
    assert who["understood_by"] == {} and who["recent_committers"][0]["name"].startswith("Copilot")
    status = agent_tools.repo_status(root, top=2)
    assert status["total"]["ai"] == 12 and len(status["riskiest_files"]) == 2
    assert agent_tools.ai_trend("month", repo=root)["summary"]["tools"] == {"claude": 11, "copilot": 5}


def test_pr_comprehension_and_bad_base(mixed_repo):
    repo = mixed_repo
    repo.git("checkout", "-q", "-b", "feature")
    repo.write("src/new.py", "def f():\n    return 1\n")
    repo.commit("feat" + CLAUDE_TRAILER)
    out = agent_tools.pr_comprehension("main", str(repo.root))
    assert out["ai"] == 2 and out["markdown"].startswith("<!-- grokmap:pr-summary -->")
    with pytest.raises(ValueError, match="cannot compare"):
        agent_tools.pr_comprehension("does-not-exist", str(repo.root))


def test_mcp_server_lists_and_calls_tools(mixed_repo, monkeypatch):
    pytest.importorskip("mcp")
    from grokmap import mcp_server
    from grokmap.mcp_server import server

    monkeypatch.chdir(mixed_repo.root)
    monkeypatch.setattr(mcp_server, "ALLOWED", [])

    async def run():
        tools = {t.name: t for t in await server.list_tools()}
        assert set(tools) == {
            "comprehension_risk",
            "repo_status",
            "who_understands",
            "quiz_brief",
            "record_understanding",
            "pr_comprehension",
            "ai_trend",
        }
        assert tools["comprehension_risk"].annotations.read_only_hint is True
        assert tools["record_understanding"].annotations.read_only_hint is False
        res = await server.call_tool("comprehension_risk", {"paths": ["src/ai.py"], "repo": str(mixed_repo.root)})
        data = json.loads(res.content[0].text)
        assert data["results"][0]["risk"] == "very high"
        from mcp.server.mcpserver.exceptions import ToolError

        # a clear message, not a crash (over stdio the client receives it as an error result)
        with pytest.raises(ToolError, match="cannot compare with 'nope'"):
            await server.call_tool("pr_comprehension", {"base": "nope", "repo": str(mixed_repo.root)})
        prompts = await server.list_prompts()
        assert [p.name for p in prompts] == ["quiz_me"]

    asyncio.run(run())


def test_mcp_repo_must_be_inside_an_allowed_folder(mixed_repo, tmp_path, monkeypatch):
    pytest.importorskip("mcp")
    from mcp.server.mcpserver.exceptions import ToolError

    from grokmap import mcp_server

    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    monkeypatch.setattr(mcp_server, "ALLOWED", [])
    monkeypatch.delenv("GROKMAP_ALLOW_REPO", raising=False)

    async def call():
        return await mcp_server.server.call_tool("repo_status", {"repo": str(mixed_repo.root)})

    with pytest.raises(ToolError, match="outside the folders this server may read"):
        asyncio.run(call())
    # --allow-repo (or GROKMAP_ALLOW_REPO) lets it through
    monkeypatch.setattr(mcp_server, "ALLOWED", [])
    monkeypatch.setenv("GROKMAP_ALLOW_REPO", str(mixed_repo.root))
    res = asyncio.run(call())
    assert json.loads(res.content[0].text)["total"]["ai"] > 0


def test_all_version_numbers_agree():
    import re
    import tomllib
    from pathlib import Path

    import grokmap

    root = Path(__file__).resolve().parent.parent
    if not (root / "server.json").exists():
        pytest.skip("not a full checkout (the sdist has no server.json)")
    server = json.loads((root / "server.json").read_text(encoding="utf-8"))
    mcp_pkg = tomllib.loads((root / "packages/grokmap-mcp/pyproject.toml").read_text(encoding="utf-8"))["project"]
    versions = {
        tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"],
        mcp_pkg["version"],
        server["version"],
        server["packages"][0]["version"],
        json.loads((root / "plugins/grokmap/.claude-plugin/plugin.json").read_text(encoding="utf-8"))["version"],
        json.loads((root / "editors/vscode/package.json").read_text(encoding="utf-8"))["version"],
        re.search(
            r"^pluginVersion\s*=\s*(\S+)", (root / "editors/jetbrains/gradle.properties").read_text(encoding="utf-8"), re.M
        )[1],
        grokmap.__version__,
    }
    assert len(versions) == 1, versions
    assert mcp_pkg["dependencies"] == [f"grokmap[mcp]=={grokmap.__version__}"]
    # README images on PyPI and the Marketplace point at this release's tag, not main
    tag = f"/v{grokmap.__version__}/"
    pyproject = (root / "pyproject.toml").read_text(encoding="utf-8")
    subs = pyproject.split("fancy-pypi-readme.substitutions", 1)[1].split("[tool.hatch.build", 1)[0]
    assert subs.count(tag) == 2 and "/main/" not in subs
    vsreadme = (root / "editors/vscode/README.md").read_text(encoding="utf-8")
    assert "raw.githubusercontent.com" in vsreadme and all(
        tag in u for u in re.findall(r"https://raw\.githubusercontent\.com/\S+", vsreadme)
    )
    readme = (root / "packages/grokmap-mcp/README.md").read_text()
    assert re.search(rf"mcp-name: {re.escape(server['name'])}\s", readme)


def test_every_mcp_tool_declares_an_output_schema():
    import asyncio

    from grokmap.mcp_server import server

    tools = asyncio.run(server.list_tools())
    assert len(tools) == 7
    for t in tools:
        assert t.output_schema, t.name
        assert t.annotations is not None, t.name


def test_the_plugin_ships_the_current_skill_and_pins_its_server():
    from pathlib import Path

    import grokmap

    root = Path(__file__).resolve().parent.parent
    plugin = root / "plugins" / "grokmap"
    if not plugin.exists():
        pytest.skip("not a full checkout")
    for f in (root / "skills").rglob("*"):
        if f.is_file():
            copy = plugin / "skills" / f.relative_to(root / "skills")
            assert copy.read_bytes() == f.read_bytes(), f"plugins/grokmap/skills is out of date: copy {f} again"
    args = json.loads((plugin / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]["grokmap"]["args"]
    assert args == [f"grokmap-mcp@{grokmap.__version__}"]


def test_docs_name_the_versions_the_code_needs():
    import re
    from pathlib import Path

    import grokmap

    root = Path(__file__).resolve().parent.parent
    model = root / "editors/vscode/src/panelModel.ts"
    if not model.exists():
        pytest.skip("not a full checkout")
    min_cli = re.search(r'MIN_CLI = "([^"]+)"', model.read_text(encoding="utf-8")).group(1)
    readme = (root / "editors/vscode/README.md").read_text(encoding="utf-8")
    assert f"version {min_cli} or later" in readme
    site = (root / "site/index.html").read_text(encoding="utf-8")
    assert f'"softwareVersion": "{grokmap.__version__}"' in site
