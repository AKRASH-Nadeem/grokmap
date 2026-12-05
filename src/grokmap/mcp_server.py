"""grokmap as an MCP server: coding agents can see which code nobody understands, and pay it down.

Run with `grokmap mcp` (stdio). Needs the optional dependency: pip install "grokmap[mcp]".
"""

from __future__ import annotations

import argparse
import asyncio
import functools
import inspect
import os
import threading
import time
import typing
import warnings
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import unquote, urlparse
from urllib.request import url2pathname

from grokmap import __version__, agent_tools, gitutil

try:
    import mcp_types
    from mcp.server.mcpserver import Context, MCPServer
    from mcp.server.mcpserver.exceptions import ToolError
    from pydantic import BaseModel, Field

    from grokmap import mcp_models as m
except ImportError as exc:  # pragma: no cover - exercised by the CLI message test
    raise ImportError('grokmap\'s MCP server needs the "mcp" package: pip install "grokmap[mcp]"') from exc

INSTRUCTIONS = """\
Grok-map tracks comprehension debt: code written by AI coding agents that no person on the team has shown they understand.

How to use these tools well:
- Before you change existing code in a non-trivial way, call comprehension_risk on the files or folders involved. \
Follow its "advice": the higher the risk, the smaller and better-explained your change should be.
- When the user asks who knows a part of the code or who should review it, call who_understands.
- After you finish a substantial change the user will commit, offer once (one line, never forced) to quiz them. \
If they agree: call quiz_brief with uncommitted=true, ask the questions one at a time as the brief describes, grade honestly, \
then call record_understanding with the brief's quiz_id.
- Never call record_understanding without real answers from the person, never round scores up, and never record \
understanding for code because you wrote it. The ledger is about people.
- For a branch or pull request, pr_comprehension summarizes the AI-written lines it adds and how many anyone understands.
All tools are local: they read git history and the repository's .grokmap/ledger.jsonl, and make no network calls.
Every tool takes repo=: an absolute path inside the project. Without it the server uses its own folder, or the \
folder your client shares as a root. The first scan of a big repository can take a minute: if a tool says it is \
still scanning, wait about 15 seconds and call it again.
"""

READ = mcp_types.ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)
WRITE = mcp_types.ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False)


# Folders an agent may point `repo=` at: the server's working directory, plus any given with --allow-repo or
# GROKMAP_ALLOW_REPO (separated like PATH). An agent that read hostile text can't aim the server elsewhere.
ALLOWED: list[Path] = []


def allowed_roots() -> list[Path]:
    if not ALLOWED:
        extra = [p for p in os.environ.get("GROKMAP_ALLOW_REPO", "").split(os.pathsep) if p.strip()]
        ALLOWED.extend(Path(p).resolve() for p in [os.getcwd(), *extra])
    return ALLOWED


def check_repo(repo: str | None) -> None:
    if not repo:
        return
    target = Path(repo).resolve()
    if not any(target == base or target.is_relative_to(base) for base in allowed_roots()):
        raise ValueError(
            f"repo '{repo}' is outside the folders this server may read ({', '.join(str(b) for b in ALLOWED)}). "
            "Start the server in that folder, or allow it with --allow-repo PATH or GROKMAP_ALLOW_REPO."
        )


BUDGET_SECONDS = float(os.environ.get("GROKMAP_MCP_BUDGET", "45"))


def _git_root(path: Path) -> Path | None:
    try:
        return gitutil.repo_root(path)
    except (gitutil.GitError, OSError):
        return None


def _caps(ctx: Context | None):
    """The client's capabilities, or None (no context, or called outside a request, as in tests)."""
    try:
        return ctx.client_capabilities if ctx is not None else None
    except Exception:
        return None


async def _client_roots(ctx: Context | None) -> list[Path]:
    """The folders the client says it's working in (MCP roots), as local paths."""
    caps = _caps(ctx)
    if caps is None or caps.roots is None:
        return []
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")  # roots are deprecated in newer protocol versions, still widely sent
            result = await ctx.session.list_roots()  # type: ignore[union-attr]
    except Exception:
        return []
    out = []
    for root in result.roots:
        uri = urlparse(str(root.uri))
        if uri.scheme == "file":
            out.append(Path(url2pathname(unquote(uri.path) if os.name != "nt" else uri.path)))
    return out


async def resolve_repo(ctx: Context | None, repo: str | None) -> str | None:
    """The repository a call is about: `repo` if allowed, else the server's folder, else a client root."""
    if repo:
        try:
            check_repo(repo)
            return repo
        except ValueError:
            roots = [r.resolve() for r in await _client_roots(ctx)]
            target = Path(repo).resolve()
            if any(target == r or target.is_relative_to(r) for r in roots):
                return repo
            raise
    if _git_root(Path.cwd()) is not None:
        return None
    for root in await _client_roots(ctx):
        found = _git_root(root)
        if found is not None:
            allowed_roots().append(found.resolve())
            return str(found)
    raise ValueError(
        f"No git repository at {os.getcwd()}. Pass repo='<absolute path to the project>', or start the server "
        "in the project folder (the client's cwd or --directory setting)."
    )


def _progress_reporter(ctx: Context | None, loop: asyncio.AbstractEventLoop):
    last = [0.0]

    def report(done: int, total: int) -> None:
        now = time.monotonic()
        if _caps(ctx) is None or (now - last[0] < 1.0 and done < total):
            return
        last[0] = now
        asyncio.run_coroutine_threadsafe(ctx.report_progress(done, total, "blaming files"), loop)

    return report


def friendly(fn):
    """Run a tool off the event loop with a time budget, and turn expected failures into clear messages.

    The wrapped tool also takes the MCP context: the repository comes from `repo`, the server's folder
    or the client's roots; scan progress is reported; and when a first scan of a big repository takes
    longer than the budget, the call ends with a "still scanning" message while the scan carries on
    (and saves its work) in the background.
    """
    sig = inspect.signature(fn)

    async def wrapper(*args, ctx: Context | None = None, **kwargs):
        try:
            bound = sig.bind(*args, **kwargs)
            bound.apply_defaults()
            if "repo" in bound.arguments:
                bound.arguments["repo"] = await resolve_repo(ctx, bound.arguments["repo"])
            repo = bound.arguments.get("repo")
            root = _git_root(Path(repo) if repo else Path.cwd())
            loop = asyncio.get_running_loop()
            report = _progress_reporter(ctx, loop)
            if root is not None:
                agent_tools.listen(root, report)
            try:
                fut = loop.run_in_executor(None, functools.partial(fn, *bound.args, **bound.kwargs))
                return await asyncio.wait_for(asyncio.shield(fut), BUDGET_SECONDS)
            except TimeoutError:
                done, total = (agent_tools.scan_progress(root) if root else None) or (0, 0)
                where = f" ({done:,} of {total:,} files so far)" if total else ""
                raise ToolError(
                    f"Still scanning this repository for the first time{where}. The scan keeps running and saves its "
                    "progress; call this tool again in about 15 seconds (retry_after_s=15)."
                ) from None
            finally:
                if root is not None:
                    agent_tools.unlisten(root, report)
        except (ValueError, OSError, gitutil.GitError) as exc:
            raise ToolError(str(exc)) from None

    functools.update_wrapper(wrapper, fn)
    del wrapper.__wrapped__  # the SDK must see the wrapper's own signature, with ctx
    hints = typing.get_type_hints(fn, include_extras=True)
    params = [p.replace(annotation=hints.get(p.name, p.annotation)) for p in sig.parameters.values()]
    ctx_param = inspect.Parameter("ctx", inspect.Parameter.KEYWORD_ONLY, default=None, annotation=Context | None)
    wrapper.__signature__ = sig.replace(parameters=[*params, ctx_param], return_annotation=hints.get("return"))  # type: ignore[attr-defined]
    wrapper.__annotations__ = {**hints, "ctx": Context | None}
    return wrapper


RepoArg = Annotated[str | None, Field(description="Path inside the git repository. Defaults to the server's working directory.")]

server = MCPServer(
    "grokmap",
    title="Grok-map: comprehension debt",
    description="See which AI-written code nobody on the team understands, and pay it down with quizzes.",
    instructions=INSTRUCTIONS,
    website_url="https://aadithya-kl.github.io/grokmap/",
    version=__version__,
)


@server.tool(annotations=READ)
@friendly
def comprehension_risk(
    paths: Annotated[
        list[str],
        Field(description="Files or folders you are about to change, relative to the repo root. '.' means the whole repo."),
    ],
    repo: RepoArg = None,
) -> m.ComprehensionRisk:
    """Rate how risky it is to change specific files or folders, based on how much of their AI-written code anyone
    on the team has shown they understand.

    When to use: before editing existing code in a non-trivial way. Follow the returned advice: at high or very high,
    keep the diff small, explain the change, and offer a quiz afterwards. For the whole repository use repo_status;
    to find a reviewer use who_understands.

    Returns {"repo", "results": [...]}, one entry per path with: risk (none, low, medium, high, very high),
    lines, ai, understood, skimmed, fading, unread, debt_pct, ai_pct, agents (lines per AI agent), understood_by
    (person -> lines), critical_path, advice, and most_unread_files. A path that does not exist has found=false.
    Lines count as AI-written when the commit that last changed them carries an AI agent's marker
    (e.g. a Co-Authored-By: Claude trailer)."""
    return m.ComprehensionRisk.model_validate(agent_tools.comprehension_risk(paths, repo))


@server.tool(annotations=READ)
@friendly
def repo_status(
    top: Annotated[int, Field(description="How many of the riskiest files to list.", ge=1, le=50)] = 10,
    repo: RepoArg = None,
) -> m.RepoStatus:
    """Summarize comprehension debt for the whole repository: how much code is AI-written, how much of that anyone
    understands, and which files are riskiest.

    When to use: the user asks how much of the code is AI-written, where the risk is, or for an overview. For
    specific files you are about to change, use comprehension_risk instead; for change over time, use ai_trend.

    Returns {"repo", "head", "risk", "total", "critical_paths", "riskiest_files"}. total and critical_paths hold
    lines, human, ai, understood, skimmed, fading, unread, debt_pct, ai_pct, agents and understood_by.
    riskiest_files lists up to `top` files with lines, ai_lines, unread, debt_pct and critical. Debt counts unread
    AI-written lines in full and skimmed or fading ones (understood over 180 days ago) as half."""
    return m.RepoStatus.model_validate(agent_tools.repo_status(repo, top))


@server.tool(annotations=READ)
@friendly
def who_understands(
    path: Annotated[str, Field(description="File or folder, relative to the repo root.")],
    repo: RepoArg = None,
) -> m.WhoUnderstands:
    """List the people who have shown they understand the AI-written code at a path, and who committed to it lately.

    When to use: the user asks who knows this code, who should review a change, or whom to ask. For a risk rating
    use comprehension_risk.

    Returns {"path", "understood_by" (person -> lines they passed a quiz, explanation or review on), "ai_lines",
    "unread" (AI-written lines nobody has verified), "recent_committers": [{"name", "commits"}], "note"}.
    Committing code is not counted as understanding it: only recorded quizzes, explanations and reviews are."""
    return m.WhoUnderstands.model_validate(agent_tools.who_understands(path, repo))


@server.tool(annotations=READ)
@friendly
def quiz_brief(
    paths: Annotated[
        list[str] | None,
        Field(description="Files or folders to quiz on. Leave empty with uncommitted=true for the change just made."),
    ] = None,
    uncommitted: Annotated[bool, Field(description="Quiz on uncommitted changes and new files (what you just wrote).")] = False,
    diff_base: Annotated[
        str | None, Field(description="Quiz on everything changed since this git ref, e.g. 'main' for a branch.")
    ] = None,
    who: Annotated[str | None, Field(description="Person being quizzed. Defaults to git user.email.")] = None,
    max_lines: Annotated[int, Field(description="Cap on lines in the brief, to keep the quiz short.", ge=20, le=1000)] = 200,
    repo: RepoArg = None,
    level: Annotated[
        Literal["normal", "hard"],
        Field(
            description="hard when the person asks for a tougher quiz: failure modes, concurrency, security, stricter grading."
        ),
    ] = "normal",
) -> m.QuizBrief:
    """Build a quiz brief: the exact AI-written lines a person has not yet shown they understand, with rules for
    quizzing them.

    When to use: the user asks to be quizzed, or agrees to a quiz after you finished a change (uncommitted=true for
    that change, diff_base='main' for a whole branch, paths for specific code). Ask 2 to 6 questions one at a time,
    grade each 0, 0.5 or 1, then call record_understanding with the quiz_id and the mean grade.

    Returns {"who", "nothing_to_quiz", "nothing_reason", "line_count", "truncated", "brief_markdown" (the code and
    quiz rules), "quiz_id", "record_with": {"tool", "quiz_id", "paths", "method", "score"}}. The brief lasts a day. If nothing_to_quiz is true, tell the person
    nothing_reason (no changes, no AI-written code in scope, or already understood). A path that matches no tracked
    file is an error: check it for a typo. Read-only: nothing is recorded until you call record_understanding."""
    return m.QuizBrief.model_validate(agent_tools.quiz_brief(paths, uncommitted, diff_base, who, max_lines, repo, level))


class Confirm(BaseModel):
    confirm: bool = Field(description="Record this result?")


def _client_name(ctx: Context | None) -> str:
    try:
        info = ctx.session.client_params.client_info  # type: ignore[union-attr]
        return "".join(c for c in info.name if c.isprintable())[:60] or "unknown"
    except AttributeError:
        return "unknown"


@server.tool(annotations=WRITE)
async def record_understanding(
    score: Annotated[float, Field(description="Mean of the grades, 0 to 1.", ge=0, le=1)],
    quiz_id: Annotated[
        str | None,
        Field(description="The quiz_id quiz_brief returned. Required for method quiz or explain."),
    ] = None,
    paths: Annotated[
        list[str] | None,
        Field(
            description="Paths exactly as quiz_brief returned them, e.g. 'src/a.py:10-40'. Defaults to the whole brief.",
            max_length=200,
        ),
    ] = None,
    method: Annotated[
        Literal["quiz", "explain", "review", "pair"],
        Field(
            description="quiz: answered questions. explain: explained the change back (both need quiz_id). "
            "review: only read it (counts as skimmed). pair: worked through it together (needs who)."
        ),
    ] = "quiz",
    who: Annotated[
        str | None,
        Field(description="Person who answered. Defaults to the brief's person, or git user.email."),
    ] = None,
    note: Annotated[str, Field(description="Optional short note stored with the record.")] = "",
    repo: RepoArg = None,
    ctx: Context | None = None,
) -> m.RecordResult:
    """Record in the shared ledger (.grokmap/ledger.jsonl) that a person showed they understand these lines.

    When to use: only after the person actually answered a quiz from quiz_brief (pass its quiz_id), explained the
    change back to you (also with the quiz_id), reviewed it, or paired on it, with the score they earned. Never record
    understanding because you or they wrote the code, never for an AI agent's identity, and never round scores up.
    Only files and line ranges from the brief: not folders or the whole repository, at most 2,000 lines. When your
    client supports it, the person is asked to confirm first. This is the only tool that writes: it appends to the
    ledger and changes nothing else. Lines edited later count as not understood again.

    Returns {"recorded", "who", "score", "counts_as" (understood, or skimmed for low scores and reviews),
    "files", "lines", "ledger" (its path), "reminder"}."""
    try:
        repo = await resolve_repo(ctx, repo)
        plan = agent_tools.plan_record(paths, score, method, who, note, repo, quiz_id)
        confirmed: bool | None = False
        caps = _caps(ctx)
        if caps is not None and caps.elicitation is not None:
            files = f"{plan['files']} file{'s' if plan['files'] != 1 else ''}"
            answer = await ctx.elicit(  # type: ignore[union-attr]
                f"Record {plan['score']:.2f} ({plan['counts_as']}) for {plan['who']} on {files} ({plan['lines']} lines)?",
                Confirm,
            )
            if answer.action != "accept" or not answer.data.confirm:
                raise ValueError("not recorded: the person did not confirm")
            confirmed = True
        return m.RecordResult.model_validate(agent_tools.commit_record(plan, f"mcp:{_client_name(ctx)}", confirmed))
    except (ValueError, OSError, gitutil.GitError) as exc:
        raise ToolError(str(exc)) from None


@server.tool(annotations=READ)
@friendly
def pr_comprehension(
    base: Annotated[str, Field(description="Branch to compare with, e.g. 'origin/main' or 'main'.")] = "origin/main",
    repo: RepoArg = None,
) -> m.PrComprehension:
    """Summarize a branch or pull request: the AI-written lines it adds compared with base and how many of them
    anyone understands.

    When to use: before opening or merging a pull request, or when asked how much of a branch is AI-written. For
    the whole repository use repo_status. The base ref must exist locally (run git fetch if it is missing).

    Returns {"base", "merge_base", "commits", "ai", "human", "understood", "unread", "tools" (AI lines per agent),
    "files": [{"path", "ai", "human", "understood", "unread", "partial"}], "markdown" (a ready-to-post PR comment)}."""
    return m.PrComprehension.model_validate(agent_tools.pr_comprehension(base, repo))


@server.tool(annotations=READ)
@friendly
def ai_trend(
    by: Annotated[Literal["auto", "week", "month"], Field(description="Bucket size.")] = "auto",
    since: Annotated[str | None, Field(description="Only commits after this date, e.g. '2026-01-01' or '6 months ago'.")] = None,
    repo: RepoArg = None,
) -> m.AiTrend:
    """Show how much of the code added over time was written by each AI agent versus people, per week or month.

    When to use: the user asks how AI use has changed, which agents write the most code, or since when. For
    today's totals use repo_status. Counts lines added in commits (from git log), attributed to an AI agent when
    the commit carries its marker, e.g. a Co-Authored-By: Claude trailer or a Copilot bot author.

    Returns {"by", "summary": {"human", "ai", "ai_pct", "tools" (lines per agent)},
    "periods": [{"start", "human", "tools"}]}, oldest period first."""
    return m.AiTrend.model_validate(agent_tools.ai_trend(by, since, repo))


@server.prompt(title="Quiz me on what you just wrote")
def quiz_me() -> str:
    """Start a short Grok-map quiz on the uncommitted changes."""
    return (
        "Call Grok-map's quiz_brief tool with uncommitted=true. Then quiz me on that code exactly as the brief says: "
        "one question at a time, wait for my answer, grade it honestly, explain the right answer briefly. At the end, "
        "call record_understanding with the brief's quiz_id and my average score, and tell me my score."
    )


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(
        prog="grokmap-mcp",
        description="Grok-map's MCP server. It talks MCP over stdio, so run it from your MCP client, not by hand.",
        epilog='Configure it in your client, for example: {"command": "uvx", "args": ["grokmap-mcp"], "cwd": "/path/to/project"}. '
        "Tools read the repository in the server's folder unless an agent passes repo=; see "
        "https://github.com/Aadithya-kl/grokmap#mcp-server",
    )
    ap.add_argument("--version", action="version", version=f"grokmap-mcp {__version__}")
    ap.add_argument("--allow-repo", action="append", default=[], metavar="PATH", help="also allow repositories under PATH")
    args = ap.parse_args(argv)
    allowed_roots().extend(Path(p).resolve() for p in args.allow_repo)
    if _git_root(Path.cwd()) is not None:
        threading.Thread(target=agent_tools.warm, args=(Path.cwd(),), name="grokmap-warm", daemon=True).start()
    server.run("stdio")


if __name__ == "__main__":
    main()
