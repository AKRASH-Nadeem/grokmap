import { execFile } from "node:child_process";
import { createHash, randomBytes } from "node:crypto";
import * as fs from "node:fs";
import * as path from "node:path";
import * as vscode from "vscode";
import { config, errorText, isMissing, run } from "./cli";
import { LANGUAGES, language, languageForAI, languageStrings, resolveLanguage, setLanguage, tn, tr } from "./i18n";
import type { Strings } from "./i18n";
import type { FileData } from "./model";
import {
  Assistant,
  Dashboard,
  Depth,
  Grade,
  Question,
  QuizJson,
  QuizTarget,
  TrendJson,
  TrendView,
  BranchView,
  DiffJson,
  CLI_REQUIREMENT,
  MIN_CLI,
  ProgressJson,
  ProgressView,
  isOlder,
  isUnknownCommand,
  progressView,
  StatusJson,
  availableAssistants,
  averageScore,
  branchView,
  codeOnly,
  pickBase,
  commitMessage,
  dashboard,
  enforceBlanks,
  explainPrompt,
  gradePrompt,
  handoffPrompt,
  isBlank,
  markArgs,
  parseJsonReply,
  questionCount,
  questionPrompt,
  rangesText,
  readExplainGrade,
  readGrades,
  readQuestions,
  toolName,
  totalLines,
  trendView,
  verdict,
} from "./panelModel";

const REPO_KEY = "grokmap.repo";
const RECENT_KEY = "grokmap.recentRepos";
/** Until the CLI says otherwise (mark --json), the default pass score. */
const DEFAULT_PASS_SCORE = 0.7;

type Phase = "norepo" | "loading" | "nocli" | "error" | "ready";

type Mode = "quiz" | "explain";

let channel: vscode.OutputChannel | undefined;
function output(): vscode.OutputChannel {
  return (channel ??= vscode.window.createOutputChannel("Grok-map setup"));
}

/**
 * Settings put in front of every git call the panel makes, like the CLI's SAFE_CONFIG: a repository
 * can't make them run its own programs (an fsmonitor hook, an external diff tool) or reformat the
 * output. "Commit to git" still runs your own commit hooks, as any commit you make yourself would.
 */
export const GIT_SAFE = [
  "-c", "core.fsmonitor=false",
  "-c", "diff.external=",
  "-c", "color.ui=never",
  "-c", "log.showSignature=false",
  "-c", "core.quotePath=false",
]; // prettier-ignore

function git(args: string[], cwd: string): Promise<string> {
  const env: NodeJS.ProcessEnv = { ...process.env, GIT_ATTR_NOSYSTEM: "1", GIT_OPTIONAL_LOCKS: "0" };
  delete env.GIT_EXTERNAL_DIFF;
  return new Promise((resolve, reject) =>
    execFile("git", [...GIT_SAFE, ...args], { cwd, env, timeout: 60_000, windowsHide: true }, (err, stdout, stderr) => {
      if (err) {
        (err as Error & { stderr?: string }).stderr = stderr;
        reject(err);
      } else resolve(stdout);
    }),
  );
}

interface SettingsView {
  loading?: boolean;
  outdated?: boolean;
  error?: string;
  source?: string | null;
  passScore?: number;
  decayDays?: number;
  critical?: string[];
  exclude?: string[];
  depth: Depth;
  codeOnly: boolean;
  gutter: boolean;
  model?: string;
  models: { id: string; name: string }[];
  command: string;
  language: string; // "auto" or a language id
  languages: { id: string; name: string }[];
}

/** CLI arguments for a quiz scope: a path, "" for the whole repository, or "diff:<base>" for a branch. */
function quizScopeArgs(scope: string): string[] {
  if (scope.startsWith("diff:")) return ["--diff", scope.slice(5)];
  if (scope === "critical:") return ["--critical"];
  return scope ? [scope] : [];
}

interface QuizState {
  scope: string; // file path, or "" for the whole repository
  title: string;
  phase: "loading" | "start" | "nothing" | "choose" | "asking" | "explain" | "grading" | "done" | "error";
  files?: { path: string; span: string; lines: number; tools: string[] }[];
  truncated?: boolean;
  depth?: Depth;
  mode?: Mode;
  counts?: { quick: number; thorough: number };
  hasModel?: boolean;
  explanation?: string;
  missing?: string[];
  canCommit?: boolean;
  committed?: string;
  message?: string;
  lines?: number;
  span?: string;
  questions?: Question[];
  answers?: string[];
  grades?: Grade[];
  score?: number;
  verdict?: string;
  saved?: string;
  model?: string;
  models?: { id: string; name: string }[];
}

interface ActiveFile {
  path: string;
  name: string;
  tracked: boolean;
  critical?: boolean;
  note?: string;
  summary?: FileData["summary"];
}

export interface ViewState {
  phase: Phase;
  repo?: { path: string; name: string };
  recent: { path: string; name: string }[];
  workspace: { path: string; name: string }[];
  dash?: Dashboard;
  active?: ActiveFile;
  quiz?: QuizState;
  assistants: { id: string; name: string }[];
  trend?: TrendView;
  branch?: BranchView;
  progress?: ProgressView;
  codeOnly: boolean;
  refreshing?: boolean; // showing cached numbers while fresh ones load
  cliOutdated?: { have: string; need: string }; // the grokmap tool is older than this extension needs
  settings?: SettingsView;
  install?: { phase: "running" | "failed"; message: string };
  error?: string;
  command: string;
  updated?: string;
  i18n: { lang: string; strings: Strings };
}

/** The Grok-map panel: a sidebar view, and the same page in an editor tab on request. */
export class GrokmapPanel implements vscode.WebviewViewProvider {
  static readonly viewId = "grokmap.panel";
  private views = new Set<vscode.Webview>();
  private tab?: vscode.WebviewPanel;
  private state: ViewState;
  private targets: QuizTarget[] = [];
  private cancel?: vscode.CancellationTokenSource;
  private loading?: Promise<void>;
  private status?: StatusJson; // last `grokmap status --json`, so filters don't re-run the CLI
  private closed = false; // the person closed the repository: don't fall back to the open folder

  constructor(
    private readonly context: vscode.ExtensionContext,
    private readonly fileData: (uri: vscode.Uri) => Promise<FileData | undefined>,
  ) {
    this.state = {
      phase: "loading",
      recent: [],
      workspace: [],
      assistants: [],
      command: this.command(),
      codeOnly: context.globalState?.get<boolean>("grokmap.codeOnly", true) ?? true,
      i18n: { lang: "en", strings: {} },
    };
    this.applyLanguage();
  }

  /** Load the language from the grokmap.language setting (or VS Code's own) and redraw. */
  applyLanguage(): void {
    setLanguage(resolveLanguage(config().get<string>("language", "auto"), vscode.env?.language), this.context.extensionPath ?? "");
    this.state.i18n = { lang: language(), strings: languageStrings() };
    if (this.state.settings) this.state.settings = { ...this.state.settings, ...this.languageSettings() };
    this.post();
  }

  private languageSettings(): Pick<SettingsView, "language" | "languages"> {
    const auto = LANGUAGES.find((l) => l.id === resolveLanguage("auto", vscode.env?.language));
    return {
      language: config().get<string>("language", "auto"),
      languages: [{ id: "auto", name: auto?.name ?? "English" }, ...LANGUAGES.map((l) => ({ id: l.id, name: l.name }))],
    };
  }

  // ------------------------------------------------------------ webview plumbing

  resolveWebviewView(view: vscode.WebviewView): void {
    this.attach(view.webview);
    view.onDidDispose(() => this.views.delete(view.webview));
    view.onDidChangeVisibility(() => {
      if (view.visible) this.post();
    });
  }

  openInEditor(): void {
    if (this.tab) {
      this.tab.reveal();
      return;
    }
    this.tab = vscode.window.createWebviewPanel("grokmap.tab", "Grok-map", vscode.ViewColumn.Active, {
      enableScripts: true,
      retainContextWhenHidden: true,
      localResourceRoots: [vscode.Uri.joinPath(this.context.extensionUri, "media")],
    });
    this.tab.iconPath = vscode.Uri.joinPath(this.context.extensionUri, "media", "icon.png");
    this.attach(this.tab.webview);
    this.tab.onDidDispose(() => {
      if (this.tab) this.views.delete(this.tab.webview);
      this.tab = undefined;
    });
  }

  private attach(webview: vscode.Webview): void {
    webview.options = { enableScripts: true, localResourceRoots: [vscode.Uri.joinPath(this.context.extensionUri, "media")] };
    webview.html = this.html(webview);
    webview.onDidReceiveMessage((m) => void this.onMessage(m));
    this.views.add(webview);
    if (!this.loading && this.state.phase === "loading") void this.load();
  }

  private html(webview: vscode.Webview): string {
    const media = (f: string) => webview.asWebviewUri(vscode.Uri.joinPath(this.context.extensionUri, "media", f)).toString();
    const nonce = randomBytes(18).toString("base64url");
    return `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src ${webview.cspSource} data:; style-src ${webview.cspSource} 'unsafe-inline'; script-src 'nonce-${nonce}';">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<link rel="stylesheet" href="${media("panel.css")}">
<title>Grok-map</title>
</head>
<body>
<div id="app" data-logo="${media("logo.svg")}"></div>
<script nonce="${nonce}" src="${media("panel.js")}"></script>
</body>
</html>`;
  }

  private post(): void {
    this.state.command = this.command();
    for (const w of this.views) void w.postMessage({ type: "state", state: this.state });
  }

  private set(patch: Partial<ViewState>): void {
    this.state = { ...this.state, ...patch };
    this.post();
  }

  private setQuiz(patch: Partial<QuizState>): void {
    if (!this.state.quiz) return;
    this.state.quiz = { ...this.state.quiz, ...patch };
    this.post();
  }

  private command(): string {
    return config().get<string>("command", "grokmap").trim() || "grokmap";
  }

  // ------------------------------------------------------------ repository

  private workspaceRepos(): { path: string; name: string }[] {
    return (vscode.workspace.workspaceFolders ?? [])
      .filter((f) => f.uri.scheme === "file")
      .map((f) => ({ path: f.uri.fsPath, name: f.name }));
  }

  private recent(): { path: string; name: string }[] {
    const list = this.context.globalState.get<string[]>(RECENT_KEY, []);
    return list.filter((p) => fs.existsSync(p)).map((p) => ({ path: p, name: path.basename(p) }));
  }

  private currentRepo(): string | undefined {
    const ws = this.workspaceRepos();
    const savedPath = this.context.globalState.get<string>(REPO_KEY);
    const saved = savedPath && fs.existsSync(savedPath) ? savedPath : undefined;
    // With a folder open, use it (or the repository picked inside it). With none, the last pick.
    if (ws.length) {
      const inside = saved && ws.some((w) => saved === w.path || saved.startsWith(w.path + path.sep));
      return inside ? saved : ws[0].path;
    }
    return saved;
  }

  async useRepo(folder: string): Promise<void> {
    const recent = [folder, ...this.context.globalState.get<string[]>(RECENT_KEY, []).filter((p) => p !== folder)].slice(0, 6);
    this.closed = false;
    await this.context.globalState.update(REPO_KEY, folder);
    await this.context.globalState.update(RECENT_KEY, recent);
    this.state.quiz = undefined;
    this.state.repo = { path: folder, name: path.basename(folder) };
    await this.load();
  }

  /** The repository chip: recent repositories, another folder, or close. */
  async switchRepo(): Promise<void> {
    type Item = vscode.QuickPickItem & { act: "use" | "choose" | "close"; path?: string };
    const current = this.state.repo?.path;
    const items: Item[] = [
      ...this.workspaceRepos().map((r) => ({ ...r, kind: "ws" })),
      ...this.recent().map((r) => ({ ...r, kind: "recent" })),
    ]
      .filter((r, i, all) => all.findIndex((x) => x.path === r.path) === i)
      .map((r) => ({
        label: `$(repo) ${r.name}`,
        description: r.path === current ? tr("current") : r.kind === "ws" ? tr("open in this window") : undefined,
        detail: r.path,
        act: "use" as const,
        path: r.path,
      }));
    items.push(
      { label: "", kind: vscode.QuickPickItemKind.Separator, act: "use" },
      { label: `$(folder-opened) ${tr("Choose a folder…")}`, act: "choose" },
    );
    if (current) items.push({ label: `$(close) ${tr("Close repository")}`, description: tr("back to the start screen"), act: "close" });
    const pick = await vscode.window.showQuickPick(items, { title: tr("Grok-map: repository"), placeHolder: tr("Switch to another repository") });
    if (!pick) return;
    if (pick.act === "choose") await this.chooseRepo();
    else if (pick.act === "close") await this.closeRepo();
    else if (pick.path && pick.path !== current) await this.useRepo(pick.path);
  }

  async closeRepo(): Promise<void> {
    this.cancel?.cancel();
    this.closed = true;
    await this.context.globalState.update(REPO_KEY, undefined);
    this.set({ phase: "norepo", repo: undefined, dash: undefined, active: undefined, quiz: undefined, trend: undefined, recent: this.recent(), workspace: this.workspaceRepos() });
  }

  async chooseRepo(): Promise<void> {
    const picked = await vscode.window.showOpenDialog({
      canSelectFolders: true,
      canSelectFiles: false,
      canSelectMany: false,
      openLabel: tr("Use this repository"),
      title: tr("Grok-map: choose a git repository"),
    });
    if (picked?.[0]) await this.useRepo(picked[0].fsPath);
  }

  /** Bumped on every load, so a slow repository's answer can't overwrite a newer load's. */
  private generation = 0;
  /** Until this time, ledger-watcher reloads are skipped: the panel just wrote the ledger and reloads itself. */
  quietUntil = 0;

  async load(): Promise<void> {
    const task = this.doLoad(++this.generation);
    this.loading = task;
    try {
      await task;
    } finally {
      if (this.loading === task) this.loading = undefined;
    }
  }

  private async doLoad(gen: number): Promise<void> {
    const stale = () => gen !== this.generation;
    const repoPath = this.state.repo?.path ?? (this.closed ? undefined : this.currentRepo());
    const base = {
      recent: this.recent(),
      workspace: this.workspaceRepos(),
      assistants: this.assistants().map((a) => ({ id: a.id, name: a.name })),
    };
    if (!repoPath) {
      this.set({ ...base, phase: "norepo", repo: undefined, dash: undefined, active: undefined });
      return;
    }
    const repo = { path: repoPath, name: path.basename(repoPath) };
    const sameRepo = this.state.dash && this.state.repo?.path === repoPath;
    if (!sameRepo) {
      // show the last numbers for this repository at once, then refresh them
      const cached = await this.readCache(repoPath);
      if (cached) {
        this.status = cached.status;
        this.set({ ...base, repo, phase: "ready", dash: this.buildDash(), updated: cached.at, refreshing: true, trend: undefined, branch: undefined, progress: undefined });
      } else {
        this.set({ ...base, phase: "loading", repo, refreshing: false });
      }
    } else {
      this.set({ ...base, repo, refreshing: true });
    }
    try {
      const trend = run(["trend", "--json"], repoPath, undefined, 180_000)
        .then((t) => trendView(JSON.parse(t) as TrendJson))
        .catch(() => undefined);
      const branch = this.loadBranch(repoPath);
      const out = await run(["status", "--json"], repoPath, undefined, 180_000);
      if (stale()) return;
      this.status = JSON.parse(out) as StatusJson;
      const at = new Date().toISOString();
      this.set({ phase: "ready", dash: this.buildDash(), error: undefined, install: undefined, updated: at, refreshing: false });
      void this.writeCache(repoPath, this.status, at);
      void this.checkCliVersion(repoPath);
      void vscode.commands.executeCommand("setContext", "grokmap.cliReady", true);
      const progress = run(["progress", "--json", "--weeks", "12"], repoPath, undefined, 180_000)
        .then((p) => progressView(JSON.parse(p) as ProgressJson))
        .catch(() => undefined);
      const [t, b] = [await trend, await branch];
      if (stale()) return;
      this.set({ trend: t, branch: b });
      const pr = await progress;
      if (stale()) return;
      this.set({ progress: pr });
      await this.followEditor();
    } catch (err) {
      if (stale()) return;
      this.state.refreshing = false;
      if (isMissing(err)) this.set({ phase: "nocli", error: undefined });
      else {
        const text = errorText(err);
        const notGit = /not a git repository|not inside a git repository/i.test(text);
        this.set({
          phase: "error",
          error: notGit
            ? tr("{name} isn't a git repository. Choose the folder that contains .git.", { name: repo.name })
            : text.split("\n").slice(-3).join("\n"),
        });
      }
    }
  }

  private buildDash(): Dashboard | undefined {
    if (!this.status) return undefined;
    if (!this.state.codeOnly) return { ...dashboard(this.status), codeOnly: false };
    const c = codeOnly(this.status);
    return { ...dashboard(c.status), codeOnly: true, hiddenFiles: c.hiddenFiles, hiddenAi: c.hiddenAi };
  }

  private async setCodeOnly(on: boolean): Promise<void> {
    await this.context.globalState.update("grokmap.codeOnly", on);
    this.state.codeOnly = on;
    this.set({ dash: this.buildDash() });
  }

  /** AI-written lines this branch adds compared with its base, or undefined when there are none. */
  private async loadBranch(repo: string): Promise<BranchView | undefined> {
    try {
      const name = (await git(["rev-parse", "--abbrev-ref", "HEAD"], repo)).trim();
      if (!name || name === "HEAD") return undefined;
      const refs = new Set(
        (await git(["for-each-ref", "--format=%(refname:short)", "refs/heads", "refs/remotes/origin"], repo)).split(/\r?\n/).filter(Boolean),
      );
      const base = pickBase(name, (r) => refs.has(r));
      if (!base) return undefined;
      const out = await run(["diff", "--base", base, "--json"], repo, undefined, 180_000);
      return branchView(name, JSON.parse(out) as DiffJson);
    } catch {
      return undefined;
    }
  }

  /** Note when the grokmap tool is older than this extension needs, so the panel can offer an update. */
  private async checkCliVersion(repo: string): Promise<void> {
    try {
      const have = (await run(["--version"], repo, undefined, 30_000)).trim();
      this.set({ cliOutdated: isOlder(have, MIN_CLI) ? { have: have.replace(/^grokmap\s*/, ""), need: MIN_CLI } : undefined });
    } catch {
      // leave it; a missing tool is handled by the setup card
    }
  }

  private cacheFile(repo: string): vscode.Uri | undefined {
    const dir = this.context.globalStorageUri;
    if (!dir) return undefined;
    const key = createHash("sha256").update(path.resolve(repo)).digest("hex").slice(0, 24);
    return vscode.Uri.joinPath(dir, "status", `${key}.json`);
  }

  private async readCache(repo: string): Promise<{ at: string; status: StatusJson } | undefined> {
    const f = this.cacheFile(repo);
    if (!f) return undefined;
    try {
      const data = JSON.parse(await fs.promises.readFile(f.fsPath, "utf8"));
      return data?.status?.total ? data : undefined;
    } catch {
      return undefined;
    }
  }

  private async writeCache(repo: string, status: StatusJson, at: string): Promise<void> {
    const f = this.cacheFile(repo);
    if (!f) return;
    try {
      await fs.promises.mkdir(path.dirname(f.fsPath), { recursive: true });
      await fs.promises.writeFile(f.fsPath, JSON.stringify({ at, status }));
    } catch {
      // a cache is a nicety; never fail because of it
    }
  }

  /** Mark a file or folder as a critical path for the whole team (asks first). */
  private async markCritical(rel: string, remove: boolean): Promise<void> {
    const repo = this.state.repo?.path;
    if (!repo) return;
    if (!remove) {
      const yes = tr("Mark critical");
      const ok = await vscode.window.showInformationMessage(
        tr("Mark {path} as a critical path?", { path: rel }),
        { modal: true, detail: tr("Critical paths are listed first and get their own quiz. It's added to critical in .grokmap.toml; commit that file so your team sees it too.") },
        yes,
      );
      if (ok !== yes) return;
    }
    try {
      await run(["critical", ...(remove ? ["--remove"] : []), rel], repo);
      await this.load();
      if (this.state.settings) await this.openSettings();
    } catch (err) {
      void vscode.window.showErrorMessage(tr("Grok-map couldn't update the critical paths: {error}", { error: errorText(err) }));
    }
  }

  /** Stop ignoring a path (from settings). */
  private async unignore(glob: string): Promise<void> {
    const repo = this.state.repo?.path;
    if (!repo) return;
    try {
      await run(["ignore", "--remove", glob], repo);
      await this.load();
      await this.openSettings();
    } catch (err) {
      void vscode.window.showErrorMessage(tr("Grok-map couldn't update the ignored paths: {error}", { error: errorText(err) }));
    }
  }

  async openSettings(): Promise<void> {
    const repo = this.state.repo?.path;
    const models = await this.models();
    const preferred = this.context.globalState.get<string>("grokmap.model");
    const local: SettingsView = {
      loading: !!repo,
      depth: this.context.globalState.get<Depth>("grokmap.depth", "quick"),
      codeOnly: this.state.codeOnly,
      gutter: config().get<boolean>("enabled", true),
      model: (models.find((m) => m.id === preferred) ?? models[0])?.id,
      models: models.map((m) => ({ id: m.id, name: m.name })),
      command: this.command(),
      ...this.languageSettings(),
    };
    this.set({ settings: { ...(this.state.settings ?? {}), ...local } });
    if (!repo) return;
    try {
      const c = JSON.parse(await run(["config", "--json"], repo)) as {
        source: string | null;
        pass_score: number;
        decay_days: number;
        critical: string[];
        exclude: string[];
      };
      this.set({
        settings: { ...local, loading: false, source: c.source, passScore: c.pass_score, decayDays: c.decay_days, critical: c.critical, exclude: c.exclude },
      });
    } catch (err) {
      const text = errorText(err);
      if (isUnknownCommand(text)) {
        await this.checkCliVersion(repo);
        this.set({ settings: { ...local, loading: false, outdated: true } });
      } else this.set({ settings: { ...local, loading: false, error: text } });
    }
  }

  private async saveSetting(key: string, value: unknown): Promise<void> {
    const repo = this.state.repo?.path;
    try {
      switch (key) {
        case "pass_score":
        case "decay_days":
          if (!repo) return;
          await run(["config", "set", key, String(value)], repo);
          await this.load();
          break;
        case "depth":
          await this.context.globalState.update("grokmap.depth", value === "thorough" ? "thorough" : "quick");
          break;
        case "codeOnly":
          await this.setCodeOnly(!!value);
          break;
        case "gutter":
          await config().update("enabled", !!value, vscode.ConfigurationTarget.Global);
          break;
        case "model":
          await this.context.globalState.update("grokmap.model", String(value));
          break;
        case "language": {
          const v = String(value);
          const ok = v === "auto" || LANGUAGES.some((l) => l.id === v);
          await config().update("language", ok && v !== "auto" ? v : undefined, vscode.ConfigurationTarget.Global);
          this.applyLanguage();
          break;
        }
      }
      await this.openSettings();
    } catch (err) {
      void vscode.window.showErrorMessage(tr("Grok-map couldn't save that setting: {error}", { error: errorText(err) }));
    }
  }

  /** Leave a file or folder out of Grok-map for the whole team (asks first). */
  private async ignore(rel: string, folder: boolean): Promise<void> {
    const repo = this.state.repo?.path;
    if (!repo) return;
    const yes = tr("Ignore");
    const ok = await vscode.window.showInformationMessage(
      folder ? tr("Leave the folder {path} out of Grok-map?", { path: rel }) : tr("Leave {path} out of Grok-map?", { path: rel }),
      {
        modal: true,
        detail: tr("It's added to exclude in .grokmap.toml, so it no longer counts anywhere. Commit that file so your team skips it too. Undo with: {command}", {
          command: `grokmap ignore --remove ${rel}`,
        }),
      },
      yes,
    );
    if (ok !== yes) return;
    try {
      await run(["ignore", rel], repo);
      await this.load();
    } catch (err) {
      void vscode.window.showErrorMessage(tr("Grok-map couldn't ignore {path}: {error}", { path: rel, error: errorText(err) }));
    }
  }

  /** Record that the person reviewed a file or folder. Counts as skimmed, not understood (asks first). */
  private async review(rel: string): Promise<void> {
    const repo = this.state.repo?.path;
    if (!repo) return;
    const yes = tr("I reviewed it");
    const ok = await vscode.window.showInformationMessage(
      tr("Record that you reviewed {path}?", { path: rel }),
      {
        modal: true,
        detail: tr("A review counts as skimmed (half understood), not understood. To count fully, take a quiz. This adds a line to .grokmap/ledger.jsonl."),
      },
      yes,
    );
    if (ok !== yes) return;
    try {
      await run(["mark", rel, "--score", "0.5", "--method", "review", "--note", "marked as reviewed in the VS Code panel", "--yes"], repo);
      await vscode.commands.executeCommand("grokmap.refresh");
      await this.load();
    } catch (err) {
      void vscode.window.showErrorMessage(tr("Grok-map couldn't record the review: {error}", { error: errorText(err) }));
    }
  }

  /** Show the file in the active editor when it belongs to the chosen repository. */
  async followEditor(): Promise<void> {
    const editor = vscode.window.activeTextEditor;
    const repo = this.state.repo?.path;
    if (!editor || !repo || editor.document.uri.scheme !== "file") return;
    const file = editor.document.uri.fsPath;
    const rel = path.relative(repo, file);
    if (rel.startsWith("..") || path.isAbsolute(rel)) return;
    const data = await this.fileData(editor.document.uri);
    if (!data) return;
    this.set({
      active: {
        path: data.path,
        name: path.basename(data.path),
        tracked: data.tracked,
        critical: data.critical,
        note: data.note,
        summary: data.summary,
      },
    });
  }

  // ------------------------------------------------------------ messages

  private async onMessage(m: { type: string; [k: string]: unknown }): Promise<void> {
    switch (m.type) {
      case "ready":
        this.post();
        if (this.state.phase === "loading" && !this.loading) await this.load();
        break;
      case "chooseRepo":
        await this.chooseRepo();
        break;
      case "codeOnly":
        await this.setCodeOnly(!!m.on);
        break;
      case "critical":
        await this.markCritical(String(m.path), !!m.remove);
        break;
      case "unignore":
        await this.unignore(String(m.glob));
        break;
      case "settings":
        await this.openSettings();
        break;
      case "closeSettings":
        this.set({ settings: undefined });
        break;
      case "saveSetting":
        await this.saveSetting(String(m.key), m.value);
        break;
      case "vscodeSettings":
        await vscode.commands.executeCommand("workbench.action.openSettings", "grokmap");
        break;
      case "ignore":
        await this.ignore(String(m.path), !!m.folder);
        break;
      case "review":
        await this.review(String(m.path));
        break;
      case "switchRepo":
        await this.switchRepo();
        break;
      case "useRepo":
        await this.useRepo(String(m.path));
        break;
      case "refresh":
        await this.load();
        break;
      case "openFile":
        await this.openFile(String(m.path));
        break;
      case "quiz":
        await this.startQuiz(String(m.path ?? ""));
        break;
      case "begin":
        await this.begin(m.depth === "thorough" ? "thorough" : "quick", m.mode === "explain" ? "explain" : "quiz");
        break;
      case "answers":
        await this.grade((m.answers as string[]) ?? []);
        break;
      case "explanation":
        await this.gradeExplanation(String(m.text ?? ""));
        break;
      case "retake":
        if (this.state.quiz) await this.startQuiz(this.state.quiz.scope);
        break;
      case "commitLedger":
        await this.commitLedger();
        break;
      case "installCli":
        await this.installCli();
        break;
      case "showLog":
        output().show();
        break;
      case "pickModel":
        await this.context.globalState.update("grokmap.model", String(m.id));
        if (this.state.quiz) {
          const picked = (await this.models()).find((x) => x.id === String(m.id));
          this.setQuiz({ model: picked?.name ?? this.state.quiz.model });
        }
        break;
      case "handoff":
        await this.handoff(String(m.id));
        break;
      case "closeQuiz":
        this.cancel?.cancel();
        this.set({ quiz: undefined });
        break;
      case "useUvx":
        await config().update("command", "uvx grokmap", vscode.ConfigurationTarget.Global);
        await this.load();
        break;
      case "copy":
        await vscode.env.clipboard.writeText(String(m.text));
        vscode.window.setStatusBarMessage(tr("Copied"), 2000);
        break;

      case "openInEditor":
        this.openInEditor();
        break;
      case "link": {
        // only web pages: the panel never needs to open anything else
        const url = String(m.url ?? "");
        if (/^https:\/\/[^\s]+$/i.test(url)) await vscode.env.openExternal(vscode.Uri.parse(url));
        break;
      }
    }
  }

  private async openFile(rel: string): Promise<void> {
    const repo = this.state.repo?.path;
    if (!repo) return;
    const doc = await vscode.workspace.openTextDocument(vscode.Uri.file(path.join(repo, rel)));
    await vscode.window.showTextDocument(doc, { preview: true, viewColumn: this.tab ? vscode.ViewColumn.Beside : undefined });
  }

  // ------------------------------------------------------------ quiz

  /** Quiz on a file opened in the editor; switches the panel to that file's repository if needed. */
  async quizFile(uri: vscode.Uri, rel: string): Promise<void> {
    const file = uri.fsPath;
    const relNative = rel.split("/").join(path.sep);
    const root = file.endsWith(relNative) ? file.slice(0, file.length - relNative.length).replace(/[\\/]+$/, "") : undefined;
    if (root && path.resolve(root) !== path.resolve(this.state.repo?.path ?? "")) await this.useRepo(root);
    await this.startQuiz(rel);
  }

  /**
   * Open the start screen for a quiz on a file (repository-relative path), or on the code nobody
   * has checked across the repository with "". Nothing is sent to a model until the person starts.
   */
  async startQuiz(scope: string): Promise<void> {
    if (!this.state.repo) {
      await this.load();
      if (!this.state.repo) return;
    }
    this.cancel?.cancel();
    this.targets = [];
    const diffBase = scope.startsWith("diff:") ? scope.slice(5) : undefined;
    const title = diffBase ? tr("This branch") : scope === "critical:" ? tr("Critical paths") : scope ? path.basename(scope) : tr("Code nobody has verified");
    this.set({ quiz: { scope, title, phase: "loading", message: tr("Finding the code to quiz you on…") } });
    try {
      const args = ["quiz", ...quizScopeArgs(scope), "--format", "json", "--max-lines", "160"];
      const q = JSON.parse(await run(args, this.state.repo!.path)) as QuizJson;
      this.targets = q.targets;
      if (!q.targets.length) {
        this.setQuiz({ phase: "nothing", message: undefined });
        return;
      }
      const models = await this.models();
      const preferred = this.context.globalState.get<string>("grokmap.model");
      const model = models.find((x) => x.id === preferred) ?? models[0];
      const depth = this.context.globalState.get<Depth>("grokmap.depth", "quick");
      this.setQuiz({
        phase: "start",
        message: undefined,
        title: q.targets.length === 1 && !diffBase && scope !== "critical:" ? path.basename(q.targets[0].path) : title,
        lines: totalLines(q.targets),
        span: q.targets.length === 1 ? tr("lines {range}", { range: rangesText(q.targets[0].ranges) }) : tn(q.targets.length, "{n} file", "{n} files"),
        files: q.targets.map((t) => ({ path: t.path, span: rangesText(t.ranges), lines: Object.keys(t.lines).length, tools: t.tools.map(toolName) })),
        truncated: q.truncated,
        depth,
        counts: { quick: questionCount(q.targets, "quick"), thorough: questionCount(q.targets, "thorough") },
        hasModel: models.length > 0,
        model: model?.name,
        models: models.map((x) => ({ id: x.id, name: x.name })),
      });
    } catch (err) {
      if (err instanceof vscode.CancellationError) return;
      if (isMissing(err)) {
        this.set({ phase: "nocli", quiz: undefined });
        return;
      }
      this.quizFailed(err);
    }
  }

  /** The person pressed Start on the start screen. */
  private async begin(depth: Depth, mode: Mode): Promise<void> {
    const quiz = this.state.quiz;
    if (!quiz || !this.targets.length) return;
    await this.context.globalState.update("grokmap.depth", depth);
    const model = await this.model();
    if (!model) {
      this.setQuiz({ phase: "choose", depth, mode });
      return;
    }
    if (mode === "explain") {
      this.setQuiz({ phase: "explain", depth, mode, model: model.name, grades: undefined, answers: undefined });
      return;
    }
    this.setQuiz({ phase: "loading", depth, mode, model: model.name, message: tr("Reading the code and writing your questions…") });
    try {
      const n = questionCount(this.targets, depth);
      const reply = await this.ask(model, questionPrompt(this.targets, n, languageForAI()));
      const questions = readQuestions(parseJsonReply(reply), n);
      this.setQuiz({ phase: "asking", questions, answers: questions.map(() => ""), message: undefined });
    } catch (err) {
      if (err instanceof vscode.CancellationError) return;
      this.quizFailed(err);
    }
  }

  private quizFailed(err: unknown): void {
    const text = errorText(err);
    const lm = err instanceof vscode.LanguageModelError;
    this.setQuiz({
      phase: lm ? "choose" : "error",
      message: lm
        ? tr("VS Code's AI couldn't run the quiz ({error}). You can run it with your assistant instead.", { error: text })
        : tr("Something went wrong: {error}", { error: text }),
    });
  }

  /** Grade the answers. Unanswered questions (finishing early, "I don't know") score 0. */
  private async grade(answers: string[]): Promise<void> {
    const quiz = this.state.quiz;
    if (!quiz?.questions || !this.targets.length) return;
    const full = quiz.questions.map((_, i) => answers[i] ?? "");
    this.setQuiz({ phase: "grading", answers: full, message: tr("Grading your answers…") });
    try {
      let grades: Grade[];
      if (full.every(isBlank)) {
        grades = full.map(() => ({ score: 0, feedback: tr("Not answered."), answer: "" }));
      } else {
        const model = await this.model();
        if (!model) {
          this.setQuiz({ phase: "choose" });
          return;
        }
        const reply = await this.ask(model, gradePrompt(this.targets, quiz.questions, full, languageForAI()));
        grades = enforceBlanks(readGrades(parseJsonReply(reply), quiz.questions.length), full);
      }
      await this.finish(grades, "quiz");
    } catch (err) {
      if (err instanceof vscode.CancellationError) return;
      this.quizFailed(err);
    }
  }

  /** Grade a free-form explanation instead of quiz answers. */
  private async gradeExplanation(text: string): Promise<void> {
    const quiz = this.state.quiz;
    if (!quiz || !this.targets.length) return;
    const question = tr("Explain this code in your own words: what it does, why it's built this way, and how it can fail.");
    this.setQuiz({ phase: "grading", explanation: text, message: tr("Reading your explanation…") });
    try {
      let g: Grade & { missing: string[] };
      if (isBlank(text) || text.trim().length < 20) {
        g = { score: 0, feedback: tr("That's too short to show you understand it."), answer: "", missing: [] };
      } else {
        const model = await this.model();
        if (!model) {
          this.setQuiz({ phase: "choose" });
          return;
        }
        g = readExplainGrade(parseJsonReply(await this.ask(model, explainPrompt(this.targets, text, languageForAI()))), text);
      }
      this.setQuiz({ questions: [{ question, lines: rangesText(this.targets[0].ranges), topic: "" }], answers: [text], missing: g.missing });
      await this.finish([g], "explain");
    } catch (err) {
      if (err instanceof vscode.CancellationError) return;
      this.quizFailed(err);
    }
  }

  private async finish(grades: Grade[], method: Mode): Promise<void> {
    const score = averageScore(grades);
    const pass = this.state.settings?.passScore ?? DEFAULT_PASS_SCORE;
    this.setQuiz({ phase: "done", grades, score, verdict: verdict(score, pass), message: undefined, saved: undefined, committed: undefined, canCommit: false });
    // the ledger counts any record below the pass score as skimmed, so a zero isn't recorded
    if (score > 0) await this.record(score, this.state.quiz?.model ?? "VS Code's AI", method);
    else this.setQuiz({ saved: tr("Nothing was recorded, so this code still counts as unverified.") });
  }

  private async record(score: number, modelName: string, method: Mode): Promise<void> {
    const repo = this.state.repo?.path;
    if (!repo) return;
    const how = method === "quiz" ? "quiz" : "explanation";
    try {
      this.quietUntil = Date.now() + 5_000; // we reload below; the ledger watcher needn't
      const out = await run([...markArgs(this.targets, score, `${how} in the VS Code panel, graded by ${modelName}`, method), "--json"], repo);
      // the ledger's own verdict, with the repository's pass score, not the default
      const recorded = JSON.parse(out) as { state?: string };
      if (recorded.state === "understood") this.setQuiz({ verdict: "understood" });
      else if (recorded.state === "skimmed") this.setQuiz({ verdict: score > 0 ? "partly" : "not-yet" });
      const lines = totalLines(this.targets);
      this.setQuiz({ saved: tn(lines, "Saved to the ledger for {n} line.", "Saved to the ledger for {n} lines."), canCommit: true });
      void vscode.commands.executeCommand("setContext", "grokmap.quizDone", true);
      await vscode.commands.executeCommand("grokmap.refresh");
      await this.load();
    } catch (err) {
      this.setQuiz({ saved: tr("Couldn't save the result: {error}", { error: errorText(err) }) });
    }
  }

  /** Commit only the ledger, so the team sees the result. Never pushes. */
  private async commitLedger(): Promise<void> {
    const repo = this.state.repo?.path;
    const quiz = this.state.quiz;
    if (!repo || !quiz?.canCommit) return;
    const ledger = ".grokmap/ledger.jsonl";
    try {
      await git(["add", "--", ledger], repo);
      const message = commitMessage(this.targets, quiz.mode ?? "quiz", quiz.score ?? 0);
      await git(["commit", "-m", message, "--", ledger], repo);
      const sha = (await git(["rev-parse", "--short", "HEAD"], repo)).trim();
      const branch = (await git(["rev-parse", "--abbrev-ref", "HEAD"], repo)).trim();
      this.setQuiz({ committed: tr("Committed {sha} on {branch}. Push it with your next change so your team sees it.", { sha, branch }), canCommit: false });
    } catch (err) {
      const text = errorText(err);
      this.setQuiz({
        committed: /nothing to commit|no changes added/i.test(text) ? tr("The ledger is already committed.") : tr("Couldn't commit: {error}", { error: text.split("\n").slice(-2).join(" ") }),
        canCommit: false,
      });
    }
  }

  private async model(): Promise<vscode.LanguageModelChat | undefined> {
    const models = await this.models();
    const preferred = this.context.globalState.get<string>("grokmap.model");
    return models.find((x) => x.id === preferred) ?? models.find((x) => x.name === this.state.quiz?.model) ?? models[0];
  }

  private async models(): Promise<vscode.LanguageModelChat[]> {
    if (!vscode.lm?.selectChatModels) return [];
    try {
      const all = await vscode.lm.selectChatModels();
      return all.filter((m) => !/embedding/i.test(m.id));
    } catch {
      return [];
    }
  }

  private async ask(model: vscode.LanguageModelChat, prompt: string): Promise<string> {
    this.cancel?.dispose();
    this.cancel = new vscode.CancellationTokenSource();
    const res = await model.sendRequest(
      [vscode.LanguageModelChatMessage.User(prompt)],
      { justification: tr("Grok-map writes and grades a short quiz on the code you picked.") },
      this.cancel.token,
    );
    let text = "";
    for await (const part of res.text) text += part;
    return text;
  }

  // ------------------------------------------------------------ setup

  /** Install the grokmap CLI with uv or pip, then find a command that runs it. */
  async installCli(): Promise<void> {
    if (this.state.install?.phase === "running") return;
    const log: string[] = [];
    const step = (message: string) => this.set({ install: { phase: "running", message } });
    const tryRun = (exe: string, args: string[], timeout = 300_000) =>
      new Promise<{ ok: boolean; out: string }>((resolve) =>
        execFile(exe, args, { timeout, windowsHide: true, maxBuffer: 16 * 1024 * 1024 }, (err, so, se) => {
          const out = `${so ?? ""}${se ?? ""}`.trim();
          log.push(`$ ${exe} ${args.join(" ")}`, out);
          resolve({ ok: !err, out });
        }),
      );
    step(tr("Looking for uv or Python…"));
    const candidates: string[] = [];
    let installed = false;
    if ((await tryRun("uv", ["--version"], 20_000)).ok) {
      step(tr("Installing Grok-map with {tool}…", { tool: "uv" }));
      installed = (await tryRun("uv", ["tool", "install", "--upgrade", CLI_REQUIREMENT])).ok;
      candidates.push("grokmap", "uvx grokmap");
    }
    if (!installed) {
      const pythons = process.platform === "win32" ? ["py", "python", "python3"] : ["python3", "python"];
      for (const py of pythons) {
        if (!(await tryRun(py, ["--version"], 20_000)).ok) continue;
        step(tr("Installing Grok-map with {tool}…", { tool: `pip (${py})` }));
        let r = await tryRun(py, ["-m", "pip", "install", "--user", "--upgrade", CLI_REQUIREMENT]);
        if (!r.ok && /externally.managed/i.test(r.out) && (await tryRun("pipx", ["--version"], 20_000)).ok) {
          step(tr("Installing Grok-map with {tool}…", { tool: "pipx" }));
          r = await tryRun("pipx", ["install", "--force", CLI_REQUIREMENT]);
        }
        installed = r.ok;
        candidates.push("grokmap", `${py} -m grokmap`);
        break;
      }
    }
    output().appendLine(log.join("\n"));
    if (!candidates.length) {
      this.set({ install: { phase: "failed", message: tr("Grok-map needs Python 3.11 or newer, or uv. Install one of them, then try again.") } });
      return;
    }
    step(tr("Checking it runs…"));
    // prefer a command that runs a new enough version: an old system-wide install can shadow
    // the fresh one on PATH, while `python -m grokmap` picks the user install
    let fallback: string | undefined;
    for (const c of [...new Set(candidates)]) {
      const [exe, ...pre] = c.split(" ");
      const r = await tryRun(exe, [...pre, "--version"], 120_000);
      if (!r.ok) continue;
      fallback ??= c;
      if (isOlder(r.out, MIN_CLI)) continue;
      if (c !== this.command()) await config().update("command", c, vscode.ConfigurationTarget.Global);
      this.set({ install: undefined, cliOutdated: undefined });
      await this.load();
      return;
    }
    if (fallback) {
      if (fallback !== this.command()) await config().update("command", fallback, vscode.ConfigurationTarget.Global);
      this.set({ install: { phase: "failed", message: tr("Updated, but the command VS Code finds is still older than {version}. Restart VS Code, or set Grok-map: Command in settings.", { version: MIN_CLI }) } });
      await this.load();
      return;
    }
    this.set({
      install: {
        phase: "failed",
        message: installed
          ? tr("Grok-map installed, but VS Code can't find the command. Restart VS Code, or set Grok-map: Command in settings.")
          : tr("The install didn't work. The details are in the Grok-map output panel."),
      },
    });
  }

  // ------------------------------------------------------------ hand-off

  private assistants(): Assistant[] {
    return availableAssistants((id) => !!vscode.extensions.getExtension(id), vscode.env.appName);
  }

  private async handoff(id: string): Promise<void> {
    const quiz = this.state.quiz;
    const repo = this.state.repo?.path;
    if (!quiz || !repo) return;
    let brief: string;
    try {
      brief = await run(["quiz", ...quizScopeArgs(quiz.scope), "--max-lines", "160"], repo);
    } catch (err) {
      this.setQuiz({ phase: "error", message: errorText(err) });
      return;
    }
    const prompt = handoffPrompt(brief);
    await vscode.env.clipboard.writeText(prompt);
    const target = this.assistants().find((a) => a.id === id);
    let opened = false;
    for (const c of target?.commands ?? []) {
      try {
        if (c.chat) await vscode.commands.executeCommand(c.command, { query: prompt, isPartialQuery: true });
        else await vscode.commands.executeCommand(c.command);
        opened = true;
        break;
      } catch {
        // try the next one
      }
    }
    const paste = process.platform === "darwin" ? "⌘V" : "Ctrl+V";
    if (target && opened) {
      const filled = target.commands.some((c) => c.chat);
      void vscode.window.showInformationMessage(
        filled
          ? tr("Grok-map: the quiz is in {assistant}. Send it to start.", { assistant: target.name })
          : tr("Grok-map: quiz prompt copied. Paste it into {assistant} with {key} and send.", { assistant: target.name, key: paste }),
      );
    } else {
      void vscode.window.showInformationMessage(tr("Grok-map: quiz prompt copied. Paste it into your AI assistant's chat with {key}.", { key: paste }));
    }
  }
}
