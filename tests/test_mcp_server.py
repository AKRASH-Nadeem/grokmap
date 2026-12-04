"""0.8.0 MCP server: client roots, one scan per repository, a time budget, clear errors, stdio end to end."""

import asyncio
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

pytest.importorskip("mcp")

from mcp.server.mcpserver.exceptions import ToolError  # noqa: E402

from grokmap import agent_tools, mcp_server  # noqa: E402


class FakeCtx:
    """Just enough of an MCP Context: capabilities, roots and progress."""

    def __init__(self, roots=(), elicitation=False):
        caps = type("Caps", (), {"roots": object() if roots else None, "elicitation": object() if elicitation else None})
        self.client_capabilities = caps()
        root_objs = [type("Root", (), {"uri": Path(r).as_uri()})() for r in roots]
        result = type("R", (), {"roots": root_objs})()

        async def list_roots():
            return result

        self.session = type("S", (), {"list_roots": staticmethod(list_roots), "client_params": None})()
        self.progress = []

    async def report_progress(self, done, total=None, message=None):
        self.progress.append((done, total))


@pytest.fixture(autouse=True)
def _fresh_allowed(monkeypatch):
    monkeypatch.setattr(mcp_server, "ALLOWED", [])
    monkeypatch.delenv("GROKMAP_ALLOW_REPO", raising=False)


def test_outside_a_repository_the_client_root_is_used(mixed_repo, tmp_path, monkeypatch):
    elsewhere = tmp_path / "not-a-repo"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)  # like Claude Desktop, which starts servers in /
    with pytest.raises(ToolError, match=r"No git repository at .*Pass repo="):
        asyncio.run(mcp_server.repo_status(ctx=FakeCtx()))
    out = asyncio.run(mcp_server.repo_status(ctx=FakeCtx(roots=[str(mixed_repo.root)])))
    assert out.total.ai > 0


def test_repo_inside_a_client_root_is_allowed(mixed_repo, tmp_path, monkeypatch):
    (tmp_path / "server-folder").mkdir()
    monkeypatch.chdir(tmp_path / "server-folder")
    with pytest.raises(ToolError, match="outside the folders"):
        asyncio.run(mcp_server.repo_status(repo=str(mixed_repo.root), ctx=FakeCtx()))
    out = asyncio.run(mcp_server.repo_status(repo=str(mixed_repo.root), ctx=FakeCtx(roots=[str(mixed_repo.root.parent)])))
    assert out.repo == mixed_repo.root.name


def test_a_slow_first_scan_returns_still_scanning_and_carries_on(mixed_repo, monkeypatch):
    monkeypatch.chdir(mixed_repo.root)
    monkeypatch.setattr(mcp_server, "BUDGET_SECONDS", 0.3)
    release = threading.Event()
    real = agent_tools.shared_scan

    def slow(root, cfg, only=None):
        agent_tools._report(str(root), 3, 10)
        release.wait(5)
        return real(root, cfg, only)

    monkeypatch.setattr(agent_tools, "shared_scan", slow)
    with pytest.raises(ToolError, match=r"Still scanning.*3 of 10 files.*retry_after_s=15"):
        asyncio.run(mcp_server.repo_status(ctx=FakeCtx()))
    release.set()


def test_concurrent_callers_share_one_scan(mixed_repo, monkeypatch):
    from grokmap.config import Config

    calls = []
    real = agent_tools.scan_repo

    def counting(*a, **k):
        calls.append(1)
        time.sleep(0.3)
        return real(*a, **k)

    monkeypatch.setattr(agent_tools, "scan_repo", counting)
    threads = [threading.Thread(target=agent_tools.shared_scan, args=(mixed_repo.root, Config())) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(calls) == 1


def test_errors_say_what_is_wrong(mixed_repo, monkeypatch):
    monkeypatch.chdir(mixed_repo.root)
    with pytest.raises(ToolError, match="not a branch or commit"):
        asyncio.run(mcp_server.pr_comprehension(base="--output=x", ctx=FakeCtx()))
    with pytest.raises(ToolError, match="not both"):
        asyncio.run(mcp_server.quiz_brief(uncommitted=True, diff_base="main", ctx=FakeCtx()))
    (mixed_repo.root / "afile").write_text("x")
    with pytest.raises(ToolError):  # NotADirectoryError: a clear message, not "Error executing tool"
        asyncio.run(mcp_server.repo_status(repo=str(mixed_repo.root / "afile" / "x"), ctx=FakeCtx()))


def test_results_leave_out_fields_that_do_not_apply(mixed_repo, monkeypatch):
    monkeypatch.chdir(mixed_repo.root)
    res = asyncio.run(mcp_server.server.call_tool("comprehension_risk", {"paths": ["nope.py"]}))
    assert "null" not in res.content[0].text


def test_grokmap_mcp_help_and_version_do_not_start_the_server():
    out = subprocess.run([sys.executable, "-m", "grokmap.mcp_server", "--help"], capture_output=True, text=True, timeout=30)
    assert out.returncode == 0 and "stdio" in out.stdout and "repo=" in out.stdout
    out = subprocess.run([sys.executable, "-m", "grokmap.mcp_server", "--version"], capture_output=True, text=True, timeout=30)
    assert out.stdout.startswith("grokmap-mcp ")


def _rpc(proc, msg):
    proc.stdin.write(json.dumps(msg) + "\n")
    proc.stdin.flush()
    if "id" not in msg:
        return None
    while True:
        line = proc.stdout.readline()
        assert line, proc.stderr.read()
        data = json.loads(line)  # every line on stdout must be JSON-RPC
        assert data.get("jsonrpc") == "2.0"
        if data.get("id") == msg["id"]:
            return data


def test_stdio_end_to_end(mixed_repo):
    from grokmap import mcp_models as m

    env = {**os.environ, "PYTHONPATH": str(Path(agent_tools.__file__).parents[1])}
    proc = subprocess.Popen(
        [sys.executable, "-m", "grokmap.mcp_server"],
        cwd=mixed_repo.root,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )
    try:
        init = _rpc(
            proc,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}},
            },
        )
        assert init["result"]["serverInfo"]["name"] == "grokmap"
        _rpc(proc, {"jsonrpc": "2.0", "method": "notifications/initialized"})
        tools = {t["name"]: t for t in _rpc(proc, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})["result"]["tools"]}
        calls = {
            "comprehension_risk": ({"paths": ["src/ai.py"]}, m.ComprehensionRisk),
            "repo_status": ({}, m.RepoStatus),
            "who_understands": ({"path": "src"}, m.WhoUnderstands),
            "quiz_brief": ({"paths": ["src/ai.py"]}, m.QuizBrief),
            "pr_comprehension": ({"base": "HEAD"}, m.PrComprehension),
            "ai_trend": ({}, m.AiTrend),
        }
        brief = None
        for i, (name, (args, model)) in enumerate(calls.items(), start=10):
            res = _rpc(proc, {"jsonrpc": "2.0", "id": i, "method": "tools/call", "params": {"name": name, "arguments": args}})
            result = res["result"]
            assert not result.get("isError"), result
            assert "outputSchema" in tools[name]
            model.model_validate(result["structuredContent"])
            if name == "quiz_brief":
                brief = result["structuredContent"]
        res = _rpc(
            proc,
            {
                "jsonrpc": "2.0",
                "id": 30,
                "method": "tools/call",
                "params": {"name": "record_understanding", "arguments": {"score": 0.8, "quiz_id": brief["quiz_id"]}},
            },
        )
        assert not res["result"].get("isError"), res
        m.RecordResult.model_validate(res["result"]["structuredContent"])
        prompts = _rpc(proc, {"jsonrpc": "2.0", "id": 40, "method": "prompts/list"})["result"]["prompts"]
        got = _rpc(proc, {"jsonrpc": "2.0", "id": 41, "method": "prompts/get", "params": {"name": prompts[0]["name"]}})
        assert "quiz_brief" in got["result"]["messages"][0]["content"]["text"]
    finally:
        proc.stdin.close()
        proc.terminate()
        proc.wait(timeout=10)
