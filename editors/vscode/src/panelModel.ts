import { existsSync } from "node:fs";

// Pure logic for the Grok-map panel: no `vscode` import, so it can be unit-tested with node.

export interface Stats {
  lines: number;
  human: number;
  ai: number;
  understood: number;
  fading: number;
  skimmed: number;
  unread: number;
  debt_lines?: number;
  debt_pct: number;
  ai_pct?: number;
  tools: Record<string, number>;
  people: Record<string, number>;
  owners?: string[]; // who should understand it, from .grokmap.toml or CODEOWNERS
}

/** What `grokmap status --json` prints. */
export interface StatusJson {
  repo: string;
  head?: string;
  total: Stats;
  critical?: Stats | null;
  critical_files?: string[];
  files: Record<string, Stats>;
}

export interface RiskyFile {
  path: string;
  critical?: boolean;
  name: string;
  dir: string;
  ai: number;
  open: number; // AI lines nobody fully understands (unread + skimmed + fading)
  debtPct: number;
  understood: number;
  fading: number;
  skimmed: number;
  unread: number;
  owners?: string[];
}

export interface Dashboard {
  repo: string;
  lines: number;
  ai: number;
  aiPct: number;
  understood: number;
  fading: number;
  skimmed: number;
  unread: number;
  understoodPct: number; // of AI-written lines
  debtPct: number;
  open: number;
  people: { name: string; lines: number }[];
  tools: { name: string; lines: number }[];
  risky: RiskyFile[];
  riskyMore: number; // files with open lines beyond the ones listed
  folders: Folder[];
  foldersMore: number;
  critical?: { files: number; ai: number; open: number; understood: number; fading: number; skimmed: number; unread: number; understoodPct: number } | null;
  codeOnly?: boolean;
  hiddenFiles?: number; // AI-touched files hidden by "code only"
  hiddenAi?: number;
}

const TOOL_NAMES: Record<string, string> = {
  claude: "Claude",
  copilot: "GitHub Copilot",
  cursor: "Cursor",
  codex: "Codex",
  aider: "Aider",
  devin: "Devin",
  gemini: "Gemini",
  crush: "Crush",
  ai: "Other AI",
};

export function toolName(id: string): string {
  return TOOL_NAMES[id] ?? id;
}

function pct(part: number, whole: number): number {
  return whole > 0 ? Math.round((1000 * part) / whole) / 10 : 0;
}

function sortedEntries(rec: Record<string, number> | undefined): [string, number][] {
  return Object.entries(rec ?? {}).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
}

export function openLines(s: Stats): number {
  return s.unread + s.skimmed + s.fading;
}

/** Files with the most AI-written lines nobody fully understands, worst first. */
export function riskyFiles(status: StatusJson, limit = 8): { list: RiskyFile[]; more: number } {
  const all: RiskyFile[] = [];
  for (const [path, s] of Object.entries(status.files ?? {})) {
    const open = openLines(s);
    if (open <= 0) continue;
    const slash = path.lastIndexOf("/");
    all.push({
      path,
      name: path.slice(slash + 1),
      dir: slash >= 0 ? path.slice(0, slash) : "",
      ai: s.ai,
      open,
      debtPct: s.debt_pct,
      understood: s.understood,
      fading: s.fading,
      skimmed: s.skimmed,
      unread: s.unread,
      ...(s.owners?.length ? { owners: s.owners } : {}),
    });
  }
  // weight unread fully, skimmed and fading partly, the same way the debt score does
  // critical paths come first, then the most unverified (unread counts fully, skimmed and fading half)
  const crit = new Set(status.critical_files ?? []);
  for (const f of all) f.critical = crit.has(f.path);
  const weight = (f: RiskyFile) => f.unread + 0.5 * f.skimmed + 0.5 * f.fading;
  all.sort((a, b) => Number(!!b.critical) - Number(!!a.critical) || weight(b) - weight(a) || b.ai - a.ai || a.path.localeCompare(b.path));
  return { list: all.slice(0, limit), more: Math.max(0, all.length - limit) };
}

export type FileKind = "code" | "test" | "docs" | "data" | "generated";

const GENERATED = /(^|\/)(vendor|third_party|node_modules|dist|build|out|target|\.next|coverage)\/|\.min\.(js|css)$|\.pb\.go$|_pb2(_grpc)?\.pyi?$|\.g\.dart$|\.generated\.|(^|\/)generated\/|\.lock$|-lock\.(json|yaml)$/i;
const TEST =
  /(^|\/)(tests?|__tests__|__mocks__|specs?|testdata|test_data|fixtures?|e2e|testing)\/|(^|\/)test_[^/]*$|_test\.[a-z0-9]+$|\.(test|spec)\.[a-z0-9]+$|(^|\/)conftest\.py$|Tests?\.(cs|java|kt|swift)$/i;
const DOCS = /\.(md|mdx|rst|txt|adoc|org)$|(^|\/)(docs?|documentation)\/|(^|\/)(README|CHANGELOG|LICENSE|CONTRIBUTING|SECURITY|CODE_OF_CONDUCT)[^/]*$/i;
const DATA = /\.(json|jsonl|ya?ml|toml|ini|cfg|conf|csv|tsv|xml|svg|lock|env|properties|plist|snap)$/i;

/** What kind of file this is, from its path alone. Only "code" counts when the dashboard shows code only. */
export function fileKind(path: string): FileKind {
  if (GENERATED.test(path)) return "generated";
  if (TEST.test(path)) return "test";
  if (DOCS.test(path)) return "docs";
  if (DATA.test(path)) return "data";
  return "code";
}

function addStats(into: Stats, s: Stats): void {
  for (const k of ["lines", "human", "ai", "understood", "fading", "skimmed", "unread"] as const) into[k] += s[k] ?? 0;
  into.debt_lines = (into.debt_lines ?? 0) + (s.debt_lines ?? s.unread + 0.5 * (s.skimmed + s.fading));
  for (const [k, v] of Object.entries(s.tools ?? {})) into.tools[k] = (into.tools[k] ?? 0) + v;
  for (const [k, v] of Object.entries(s.people ?? {})) into.people[k] = (into.people[k] ?? 0) + v;
}

function emptyStats(): Stats {
  return { lines: 0, human: 0, ai: 0, understood: 0, fading: 0, skimmed: 0, unread: 0, debt_lines: 0, debt_pct: 0, tools: {}, people: {} };
}

/** Totals for a set of files, with debt computed the same way the CLI does. */
export function sumStats(files: Stats[]): Stats {
  const t = emptyStats();
  for (const s of files) addStats(t, s);
  t.debt_pct = t.lines ? Math.round((1000 * (t.debt_lines ?? 0)) / t.lines) / 10 : 0;
  t.ai_pct = t.lines ? Math.round((1000 * t.ai) / t.lines) / 10 : 0;
  return t;
}

/** The status with only code files (no tests, docs, data or generated files). */
export function codeOnly(status: StatusJson): { status: StatusJson; hiddenFiles: number; hiddenAi: number } {
  const files: Record<string, Stats> = {};
  let hiddenFiles = 0;
  let hiddenAi = 0;
  for (const [p, s] of Object.entries(status.files ?? {})) {
    if (fileKind(p) === "code") files[p] = s;
    else if (s.ai > 0) {
      hiddenFiles++;
      hiddenAi += s.ai;
    }
  }
  const critical_files = (status.critical_files ?? []).filter((p) => p in files);
  const critical = critical_files.length ? sumStats(critical_files.map((p) => files[p])) : null;
  return { status: { ...status, files, total: sumStats(Object.values(files)), critical, critical_files }, hiddenFiles, hiddenAi };
}

export interface Folder {
  path: string;
  critical?: boolean;
  name: string;
  dir: string;
  files: number;
  ai: number;
  open: number;
  understood: number;
  fading: number;
  skimmed: number;
  unread: number;
}

/**
 * Group files with open lines into folders, at the shallowest depth that gives a useful split:
 * the first depth (1 to 4) with at least 4 folders, or the deepest tried.
 */
export function folders(status: StatusJson, limit = 8): { list: Folder[]; more: number; depth: number } {
  const entries = Object.entries(status.files ?? {}).filter(([p, s]) => openLines(s) > 0 && p.includes("/"));
  let best: Map<string, Stats[]> = new Map();
  let depth = 1;
  for (depth = 1; depth <= 4; depth++) {
    const groups = new Map<string, Stats[]>();
    for (const [p, s] of entries) {
      const parts = p.split("/").slice(0, -1);
      const key = parts.slice(0, Math.min(depth, parts.length)).join("/");
      (groups.get(key) ?? groups.set(key, []).get(key)!).push(s);
    }
    best = groups;
    if (groups.size >= 4) break;
  }
  const critFiles = status.critical_files ?? [];
  const list: Folder[] = [...best.entries()].map(([p, files]) => {
    const t = sumStats(files);
    const slash = p.lastIndexOf("/");
    return {
      path: p,
      name: p.slice(slash + 1),
      dir: slash >= 0 ? p.slice(0, slash) : "",
      critical: critFiles.some((c) => c.startsWith(p + "/")),
      files: files.length,
      ai: t.ai,
      open: openLines(t),
      understood: t.understood,
      fading: t.fading,
      skimmed: t.skimmed,
      unread: t.unread,
    };
  });
  const weight = (f: Folder) => f.unread + 0.5 * f.skimmed + 0.5 * f.fading;
  list.sort((a, b) => Number(!!b.critical) - Number(!!a.critical) || weight(b) - weight(a) || a.path.localeCompare(b.path));
  return { list: list.slice(0, limit), more: Math.max(0, list.length - limit), depth: Math.min(depth, 4) };
}

/** What `grokmap diff --json` prints. */
export interface DiffJson {
  base: string;
  commits: number;
  ai: number;
  human: number;
  understood: number;
  unread: number;
  tools: Record<string, number>;
  files: { path: string; ai: number; human: number; understood: number; unread: number; partial: number }[];
}

export interface BranchView {
  name: string;
  base: string;
  commits: number;
  ai: number;
  understood: number;
  open: number;
  files: { path: string; name: string; ai: number; open: number }[];
}

export function branchView(name: string, d: DiffJson): BranchView | undefined {
  if (!d || !d.ai) return undefined;
  return {
    name,
    base: d.base,
    commits: d.commits,
    ai: d.ai,
    understood: d.understood,
    open: Math.max(0, d.ai - d.understood),
    files: d.files
      .filter((f) => f.ai > 0)
      .sort((a, b) => b.ai - b.understood - (a.ai - a.understood))
      .slice(0, 5)
      .map((f) => ({ path: f.path, name: f.path.split("/").pop() ?? f.path, ai: f.ai, open: Math.max(0, f.ai - f.understood) })),
  };
}

/**
 * Which branch to compare with: on a feature branch, the default branch (remote first);
 * on the default branch itself, its remote copy (so unpushed work shows up).
 */
export function pickBase(current: string, exists: (ref: string) => boolean): string | undefined {
  const defaults = ["main", "master", "trunk", "develop"];
  if (defaults.includes(current)) {
    const remote = `origin/${current}`;
    return exists(remote) ? remote : undefined;
  }
  for (const b of defaults) if (exists(`origin/${b}`)) return `origin/${b}`;
  for (const b of defaults) if (exists(b)) return b;
  return undefined;
}

export function dashboard(status: StatusJson, limit = 8): Dashboard {
  const t = status.total;
  const { list, more } = riskyFiles(status, limit);
  const f = folders(status, limit);
  return {
    repo: status.repo,
    lines: t.lines,
    ai: t.ai,
    aiPct: t.ai_pct ?? pct(t.ai, t.lines),
    understood: t.understood,
    fading: t.fading,
    skimmed: t.skimmed,
    unread: t.unread,
    understoodPct: pct(t.understood, t.ai),
    debtPct: t.debt_pct,
    open: openLines(t),
    people: sortedEntries(t.people).map(([name, lines]) => ({ name, lines })),
    tools: sortedEntries(t.tools).map(([name, lines]) => ({ name: toolName(name), lines })),
    risky: list,
    riskyMore: more,
    folders: f.list,
    foldersMore: f.more,
    critical: status.critical
      ? {
          files: (status.critical_files ?? []).length,
          ai: status.critical.ai,
          open: openLines(status.critical),
          understood: status.critical.understood,
          fading: status.critical.fading,
          skimmed: status.critical.skimmed,
          unread: status.critical.unread,
          understoodPct: pct(status.critical.understood, status.critical.ai),
        }
      : null,
  };
}

// ---------------------------------------------------------------- progress

/** What `grokmap progress --json` prints. */
export interface ProgressJson {
  me: string;
  this_week: { start: string; lines: number; understood: number; people: number; me: { lines: number; understood: number; sessions: number } };
  last_week: { lines: number; understood: number; people: number; me: { lines: number; understood: number; sessions: number } };
  streak_weeks: number;
  weeks: { start: string; checked: number; understood_lines: number; me: number; ai: number; understood: number; understood_pct: number }[];
}

export interface ProgressView {
  me: number; // lines you checked this week
  meUnderstood: number;
  meLastWeek: number;
  team: number;
  teamPeople: number;
  streak: number;
  points: { start: string; label: string; pct: number; checked: number; me: number }[];
  change: number; // understood % points since the first week shown
  nowPct: number;
}

export function progressView(p: ProgressJson | undefined): ProgressView | undefined {
  if (!p?.weeks?.length) return undefined;
  const points = p.weeks.map((w) => {
    const [, m, d] = w.start.split("-").map(Number);
    return { start: w.start, label: `${MONTHS[(m || 1) - 1]} ${d}`, pct: w.understood_pct, checked: w.checked, me: w.me };
  });
  const first = points[0].pct;
  const last = points[points.length - 1].pct;
  return {
    me: p.this_week.me.lines,
    meUnderstood: p.this_week.me.understood,
    meLastWeek: p.last_week.me.lines,
    team: p.this_week.lines,
    teamPeople: p.this_week.people,
    streak: p.streak_weeks,
    points,
    change: Math.round((last - first) * 10) / 10,
    nowPct: last,
  };
}

// ---------------------------------------------------------------- quiz

/** One file's code to quiz on, as `grokmap quiz --format json` prints it. */
export interface QuizTarget {
  path: string;
  ranges: [number, number][];
  tools: string[];
  lines: Record<string, string>;
}

export interface QuizJson {
  who: string;
  truncated: boolean;
  targets: QuizTarget[];
}

export interface Question {
  question: string;
  lines: string; // e.g. "12-30", for the reader
  topic: string;
}

export interface Grade {
  score: number; // 0, 0.5 or 1
  feedback: string;
  answer: string; // a model answer, shown after grading
}

export function rangesText(ranges: [number, number][]): string {
  return ranges.map(([a, b]) => (a === b ? `${a}` : `${a}-${b}`)).join(",");
}

export function totalLines(targets: QuizTarget[]): number {
  return targets.reduce((n, t) => n + Object.keys(t.lines).length, 0);
}

export type Depth = "quick" | "thorough";

/**
 * How many questions to ask. Thorough follows the CLI's quiz brief (one more per 80 lines,
 * 4 to 6); quick is always 3.
 */
export function questionCount(targets: QuizTarget[], depth: Depth = "thorough"): number {
  if (depth === "quick") return 3;
  return Math.max(4, Math.min(6, 2 + Math.floor(totalLines(targets) / 80)));
}

/** An answer that should score 0 without asking the model. */
export function isBlank(answer: string | undefined): boolean {
  const a = (answer ?? "").trim().toLowerCase().replace(/[’']/g, "");
  return !a || /^(i\s*)?(dont|do not) know\.?$|^idk\.?$|^no idea\.?$|^pass\.?$|^\?+$/.test(a);
}

/** Grades with unanswered questions forced to 0, whatever the model said. */
export function enforceBlanks(grades: Grade[], answers: string[]): Grade[] {
  return grades.map((g, i) =>
    isBlank(answers[i]) ? { ...g, score: 0, feedback: g.feedback || "Not answered." } : g,
  );
}

/** The code with line numbers, the way the quiz brief shows it. Cut at `maxChars`. */
export function codeListing(targets: QuizTarget[], maxChars = 24000): string {
  const out: string[] = [];
  let size = 0;
  for (const t of targets) {
    out.push(`### ${t.path} (lines ${rangesText(t.ranges)}${t.tools.length ? `, written by ${t.tools.map(toolName).join(", ")}` : ""})`);
    for (const [lo, hi] of t.ranges) {
      out.push("```");
      const width = String(hi).length;
      for (let n = lo; n <= hi; n++) {
        const text = t.lines[String(n)];
        if (text === undefined) continue;
        const row = `${String(n).padStart(width)} | ${text}`;
        size += row.length + 1;
        if (size > maxChars) {
          out.push("```", "(cut here to keep the quiz short)");
          return out.join("\n");
        }
        out.push(row);
      }
      out.push("```");
    }
  }
  return out.join("\n");
}

/** A line asking the AI to write in the person's language; nothing for English. */
function inLanguage(lang: string | undefined, what: string): string[] {
  return lang ? [`Write ${what} in ${lang}. Keep code, identifiers and the JSON keys in English.`] : [];
}

export function questionPrompt(targets: QuizTarget[], n: number, lang?: string): string {
  return [
    "You are writing a short comprehension quiz for a developer about code an AI wrote in their project.",
    "The goal: check they understand it well enough to debug it at 2am without an AI.",
    "",
    `Write exactly ${n} questions. Good questions ask why and what-if, not trivia:`,
    '- "What happens if X is empty, missing or huge?"',
    '- "Why is this done before that?"',
    '- "A user reports <symptom>. Where would you look first?"',
    '- "What would break if this line were removed?"',
    "Avoid questions answerable by re-reading a name. Do not quote the code back or hint at the answer.",
    "Each question must be answerable in two or three sentences. Cover different parts of the code.",
    "",
    'Reply with JSON only, no prose and no code fence: {"questions":[{"question":"...","lines":"12-30","topic":"two to four words"}]}',
    ...inLanguage(lang, "the questions and topics"),
    "",
    "The code:",
    codeListing(targets),
  ].join("\n");
}

export function gradePrompt(targets: QuizTarget[], questions: Question[], answers: string[], lang?: string): string {
  const qa = questions
    .map((q, i) => `Q${i + 1} (lines ${q.lines}): ${q.question}\nA${i + 1}: ${answers[i]?.trim() || "(no answer)"}`)
    .join("\n\n");
  return [
    "You are grading a developer's answers to a comprehension quiz about code in their project.",
    "Grade each answer: 1 = correct and explains why; 0.5 = partly right or vague; 0 = wrong, empty or \"I don't know\".",
    "Be fair but strict: a confident answer that is wrong scores 0. Judge only against the code below.",
    "For each, give one or two sentences of feedback addressed to the developer, and a short model answer.",
    "",
    'Reply with JSON only, no prose and no code fence: {"grades":[{"score":1,"feedback":"...","answer":"..."}]}',
    `There must be exactly ${questions.length} grades, in order.`,
    ...inLanguage(lang, "the feedback and model answers"),
    "",
    "The code:",
    codeListing(targets),
    "",
    "Questions and answers:",
    qa,
  ].join("\n");
}

export function explainPrompt(targets: QuizTarget[], explanation: string, lang?: string): string {
  return [
    "A developer explained, in their own words, code that an AI wrote in their project. Grade how well they understand it.",
    "A full score needs: what the code does, why it is built that way, and at least one edge case or failure mode.",
    "Score 1 = all of that and correct; 0.5 = mostly right but missing the why or the edge cases; 0 = wrong, vague or empty.",
    "Judge only against the code below. A fluent explanation that is wrong scores 0.",
    "",
    'Reply with JSON only, no prose and no code fence: {"score":0.5,"feedback":"one or two sentences to the developer","missing":["what they left out"],"answer":"a short model explanation"}',
    ...inLanguage(lang, "the feedback, the missing points and the model explanation"),
    "",
    "The code:",
    codeListing(targets),
    "",
    "Their explanation:",
    explanation.trim() || "(empty)",
  ].join("\n");
}

export function readExplainGrade(reply: unknown, explanation: string): Grade & { missing: string[] } {
  const r = (reply ?? {}) as Record<string, unknown>;
  const [g] = readGrades({ grades: [r] }, 1);
  const missing = Array.isArray(r.missing) ? r.missing.map(str).filter(Boolean).slice(0, 5) : [];
  return { ...(isBlank(explanation) || explanation.trim().length < 20 ? { ...g, score: 0 } : g), missing };
}

/** Commit message for the ledger after a quiz. */
export function commitMessage(targets: QuizTarget[], method: "quiz" | "explain", score: number): string {
  const files = targets.map((t) => t.path.split("/").pop());
  const what = files.length <= 2 ? files.join(" and ") : `${files.length} files`;
  const how = method === "quiz" ? "quiz" : "explanation";
  return `grokmap: understanding of ${what} (${how}, ${Math.round(score * 100)}%)`;
}

// ---------------------------------------------------------------- trend

export interface TrendJson {
  by: string;
  summary: { human: number; ai: number; ai_pct: number; tools: Record<string, number> };
  periods: { start: string; human: number; tools: Record<string, number> }[];
}

export interface TrendView {
  by: string;
  ai: number;
  human: number;
  aiPct: number;
  periods: { start: string; label: string; ai: number; human: number }[];
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** The last `max` periods of `grokmap trend --json`, with short labels. Undefined when empty. */
export function trendView(t: TrendJson | undefined, max = 12): TrendView | undefined {
  if (!t?.periods?.length) return undefined;
  const periods = t.periods.slice(-max).map((p) => {
    const ai = Object.values(p.tools ?? {}).reduce((a, b) => a + b, 0);
    const [y, m, d] = p.start.split("-").map(Number);
    const label = t.by === "month" ? `${MONTHS[(m || 1) - 1]} ${String(y).slice(2)}` : `${MONTHS[(m || 1) - 1]} ${d}`;
    return { start: p.start, label, ai, human: p.human };
  });
  if (!periods.some((p) => p.ai + p.human > 0)) return undefined;
  const ai = periods.reduce((n, p) => n + p.ai, 0);
  const human = periods.reduce((n, p) => n + p.human, 0);
  return { by: t.by, ai, human, aiPct: ai + human ? Math.round((100 * ai) / (ai + human)) : 0, periods };
}

/** Pull the first JSON object out of a model reply (it may wrap it in a fence or add a sentence). */
export function parseJsonReply(text: string): unknown {
  const cleaned = text.replace(/```(?:json)?/gi, "");
  const start = cleaned.indexOf("{");
  const end = cleaned.lastIndexOf("}");
  if (start < 0 || end <= start) throw new Error("the model did not reply with JSON");
  return JSON.parse(cleaned.slice(start, end + 1));
}

function str(v: unknown): string {
  return typeof v === "string" ? v.trim() : v === undefined || v === null ? "" : String(v).trim();
}

export function readQuestions(reply: unknown, n: number): Question[] {
  const list = (reply as { questions?: unknown[] })?.questions;
  if (!Array.isArray(list)) throw new Error("the model's reply had no questions");
  const qs = list
    .map((q) => (typeof q === "string" ? { question: q } : (q as Record<string, unknown>)))
    .map((q) => ({ question: str(q.question), lines: str(q.lines), topic: str(q.topic) }))
    .filter((q) => q.question.length > 0);
  if (!qs.length) throw new Error("the model's reply had no questions");
  return qs.slice(0, Math.max(n, 1));
}

export function readGrades(reply: unknown, n: number): Grade[] {
  const list = (reply as { grades?: unknown[] })?.grades;
  if (!Array.isArray(list)) throw new Error("the model's reply had no grades");
  const grades: Grade[] = [];
  for (let i = 0; i < n; i++) {
    const g = (list[i] ?? {}) as Record<string, unknown>;
    const raw = Number(g.score);
    // snap to the 0 / 0.5 / 1 scale the rubric uses
    const score = Number.isFinite(raw) ? Math.round(Math.min(1, Math.max(0, raw > 1 ? raw / 100 : raw)) * 2) / 2 : 0;
    grades.push({ score, feedback: str(g.feedback), answer: str(g.answer) });
  }
  return grades;
}

export function averageScore(grades: Grade[]): number {
  if (!grades.length) return 0;
  return Math.round((100 * grades.reduce((s, g) => s + g.score, 0)) / grades.length) / 100;
}

export type Verdict = "understood" | "partly" | "not-yet";

export function verdict(score: number, passScore = 0.7): Verdict {
  if (score >= passScore) return "understood";
  if (score > 0) return "partly";
  return "not-yet";
}

/** Arguments for `grokmap mark` that record the result for exactly the quizzed lines. */
export function markArgs(targets: QuizTarget[], score: number, note: string, method: "quiz" | "explain" = "quiz"): string[] {
  return [
    "mark",
    ...targets.map((t) => `${t.path}:${rangesText(t.ranges)}`),
    "--score",
    score.toFixed(2),
    "--method",
    method,
    "--note",
    note,
    "--yes", // the panel is where the person confirmed; there is no terminal to ask in
  ];
}

// ---------------------------------------------------------------- hand-off

export interface Assistant {
  id: string; // extension id, or "cursor" / "copy"
  name: string;
  /** Commands to try in order; the first that runs wins. `chat` ones get the prompt as a query. */
  commands: { command: string; chat?: boolean }[];
}

export const ASSISTANTS: Assistant[] = [
  { id: "anthropic.claude-code", name: "Claude Code", commands: [{ command: "claude-vscode.editor.open" }, { command: "claude-vscode.focus" }] },
  { id: "github.copilot-chat", name: "Copilot Chat", commands: [{ command: "workbench.action.chat.open", chat: true }] },
  {
    id: "kilocode.kilo-code",
    name: "Kilo Code",
    commands: [{ command: "kilo-code.SidebarProvider.focus" }, { command: "workbench.view.extension.kilo-code-ActivityBar" }],
  },
  { id: "saoudrizwan.claude-dev", name: "Cline", commands: [{ command: "claude-dev.SidebarProvider.focus" }] },
  { id: "rooveterinaryinc.roo-cline", name: "Roo Code", commands: [{ command: "roo-cline.SidebarProvider.focus" }] },
];

export const CURSOR: Assistant = { id: "cursor", name: "Cursor chat", commands: [{ command: "composer.newAgentChat" }] };

/** The assistants worth offering, given installed extension ids and the editor's name. */
export function availableAssistants(installed: (id: string) => boolean, appName: string): Assistant[] {
  const list = ASSISTANTS.filter((a) => installed(a.id));
  if (/cursor/i.test(appName)) list.unshift(CURSOR);
  return list;
}

export function handoffPrompt(brief: string): string {
  return [
    "Quiz me on this code using the Grok-map instructions below, one question at a time.",
    "When we're done, record my score with the grokmap MCP tool record_understanding (or run the grokmap mark command shown).",
    "",
    brief.trim(),
  ].join("\n");
}

// ---------------------------------------------------------------- tool version

/** The oldest grokmap command-line tool this extension works fully with. */
export const MIN_CLI = "0.8.0"; // mark --yes and --json, cwd-relative paths
/** What the panel installs: a release this extension is built for, not whatever is newest. */
export const CLI_REQUIREMENT = "grokmap>=0.8,<0.9";

/** "grokmap 0.7.1" (or "0.7.1") as [0, 7, 1]; undefined if it isn't a version. */
export function parseVersion(text: string): number[] | undefined {
  const m = /(\d+)\.(\d+)\.(\d+)/.exec(text ?? "");
  return m ? [Number(m[1]), Number(m[2]), Number(m[3])] : undefined;
}

/** True when `have` is older than `need`. Unknown versions are not treated as outdated. */
export function isOlder(have: string, need: string = MIN_CLI): boolean {
  const a = parseVersion(have);
  const b = parseVersion(need);
  if (!a || !b) return false;
  for (let i = 0; i < 3; i++) if (a[i] !== b[i]) return a[i] < b[i];
  return false;
}

/** An error from an older tool that doesn't know a newer command. */
export function isUnknownCommand(stderr: string): boolean {
  return /invalid choice: '(config|progress|critical|ignore|lines|hook)'/.test(stderr ?? "");
}

/**
 * Split grokmap.command into a program and its arguments, like a shell: quotes keep spaces
 * ("C:\\Program Files\\Python\\python.exe" -m grokmap). A path that exists as typed, spaces and all,
 * is the program.
 */
export function parseCommand(command: string, exists: (p: string) => boolean = existsSync): string[] {
  const text = command.trim() || "grokmap";
  if (exists(text)) return [text];
  const out: string[] = [];
  let cur = "";
  let quote: string | undefined;
  let started = false;
  for (const ch of text) {
    if (quote) {
      if (ch === quote) quote = undefined;
      else cur += ch;
    } else if (ch === '"' || ch === "'") {
      quote = ch;
      started = true;
    } else if (/\s/.test(ch)) {
      if (started || cur) out.push(cur);
      cur = "";
      started = false;
    } else {
      cur += ch;
    }
  }
  if (started || cur) out.push(cur);
  return out.length ? out : ["grokmap"];
}

