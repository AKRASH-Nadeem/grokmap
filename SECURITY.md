# Security

## What Grok-map can touch

- **No network.** Grok-map and grokmap-mcp make no network calls and need no API keys or accounts.
- **What the MCP server writes.** Every tool is marked read-only except `record_understanding`, which appends lines to `.grokmap/ledger.jsonl` in the repository you point it at. The read-only tools still write one file: a blame cache, kept inside git's own directory (`.git/grokmap/cache.json`, from `git rev-parse --git-path`), where a clone can't plant links. Nothing outside the repository is written.
- **What the CLI writes,** only when you run the command:
  - `.grokmap/ledger.jsonl`: `grokmap mark`
  - `grokmap-report.html`: `grokmap report` (or the path you pass with `-o`)
  - `grokmap-badge.svg`: `grokmap badge` (or `-o`)
  - `.grokmap.toml`: `grokmap init`, `ignore`, `critical`, `config set`
  - `.grokmap/.gitignore` and `.gitattributes`: `grokmap init`
  - `.git/hooks/pre-push` (or your `core.hooksPath`): `grokmap hook install`
  - the blame cache above
- **Runs git, nothing else.** The only external program Grok-map starts is `git`, with arguments passed as a list, never through a shell. The commands are `blame`, `log`, `diff`, `grep`, `ls-files`, `ls-tree`, `rev-parse`, `rev-list`, `merge-base` and `config`. The VS Code extension also runs `for-each-ref` (to list branches), and `add` and `commit` on the ledger when you click **Commit to git**; that commit runs your own commit hooks, as any commit does. (`grokmap report --open` also opens the report in your web browser.)
- **Dependencies.** The core package has none. The MCP server adds only the official `mcp` Python SDK. The VS Code extension has no runtime dependencies.
- **The VS Code extension** runs only in folders you trust (VS Code's Workspace Trust). The command it runs, `grokmap.command`, can only be set in your user settings, never by a repository's `.vscode/settings.json`. A quiz taken in its panel sends the lines being quizzed, and your answers, to the AI model you picked in VS Code; nothing else leaves your machine.

## Hardening against hostile repositories and agents

Grok-map is meant to be pointed at code you didn't write, and its MCP server takes arguments from an AI agent that may have read untrusted text. So:

- **Writes never follow symbolic links.** Every file Grok-map writes goes through one helper (`grokmap/fsutil.py`). It checks each part of the path with `lstat` and refuses if any is a symbolic link, or if the path resolves outside the repository. Whole files are written to a new temporary file with a random name (`mkstemp`, which fails if the name exists) and then renamed into place. The ledger is appended with `O_APPEND | O_NOFOLLOW`. When a write is refused, the command stops with an error naming the link; nothing is written.
- **Reads don't follow links either.** Quizzes and `grokmap mark` only read regular files inside the repository, so a branch that adds a link to `~/.ssh` or `~/.aws` can't get those files into a quiz brief. The blame cache is skipped if it is a link, and a `.grokmap/cache.json` committed to the repository is never read.
- **Revisions are never passed to git as given.** A base branch from the CLI or an agent (`--base`, `--diff`, `pr_comprehension`) is resolved to a commit hash first, and one that starts with `-` is refused. Otherwise a value such as `--output=FILE` would make `git diff` overwrite a file.
- **Git can't run programs named in the repository's config or attributes.** Every git call Grok-map makes:
  - passes `-c core.fsmonitor=false -c diff.external=`, and `--no-ext-diff --no-textconv` on `diff`, `blame` and `grep`;
  - neutralises every filter the config defines, with `-c filter.<name>.clean= -c filter.<name>.smudge= -c filter.<name>.process= -c filter.<name>.required=false`, so a planted `.gitattributes` line such as `*.py filter=evil` runs nothing;
  - passes `-c core.attributesFile=/dev/null` (`NUL` on Windows) and sets `GIT_ATTR_NOSYSTEM=1`.

  The VS Code extension's own git calls pass `-c core.fsmonitor=false -c diff.external=`, set `GIT_ATTR_NOSYSTEM=1` and drop `GIT_EXTERNAL_DIFF`.
- **Your git settings can't change the numbers.** Git output is parsed, so Grok-map also passes `-c color.ui=never` (and `color.diff`, `color.grep`, `color.blame`), `-c log.showSignature=false`, `-c diff.noprefix=false`, `-c diff.mnemonicPrefix=false` and `-c core.quotePath=false`.
- **Output is escaped where it lands.** File names, author names, tool names and commit messages are escaped in the HTML report (data is embedded with `<`, `>` and `&` encoded), in `status --markdown` and the pull request comment (names go in code spans they can't break out of, so no injected links or @mentions), in VS Code hovers, and in the extension's panel.
- **Agents can't aim the server anywhere.** A tool's `repo` argument must be inside the folder the server was started in, or a folder you allowed with `grokmap mcp --allow-repo PATH` (or `GROKMAP_ALLOW_REPO`, separated like `PATH`). Anything else gets an error.
- **Agent-supplied text is cleaned.** `record_understanding` drops control characters from `who` and `note`, and caps them at 200 and 500 characters.
- **The GitHub Action** passes inputs to shell steps through environment variables, posts its comment from a file, and only updates a previous comment written by a bot.

## Trust model

- **The ledger is an honour system.** Anyone with commit access, and any coding agent you allow to call `record_understanding`, can write any record to `.grokmap/ledger.jsonl`, in anyone's name. Git shows who committed each line, so review ledger changes in pull requests the way you review code. The CI gate (`grokmap check`, the Action's `max-debt`) is advisory unless you protect the ledger, for example with a CODEOWNERS entry for `.grokmap/` and required reviews.
- **The Docker image** marks only `/repo`, where you mount the repository, as safe for git (`safe.directory /repo`), because a mounted repository is owned by a different user than the container's. That check exists to stop config-driven code execution, which the hardening above blocks independently. Only mount repositories you mean to inspect.

## Reporting a vulnerability

Please report it privately through [GitHub security advisories](https://github.com/Aadithya-kl/grokmap/security/advisories/new) rather than a public issue. You'll get a reply within 7 days, and a fix or a plan within 30.

## Supported versions

Only the latest release gets security fixes.
