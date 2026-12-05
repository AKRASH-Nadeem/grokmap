// Pure logic for the grokmap extension: no `vscode` import, so it can be unit-tested with node.

export type State = "human" | "understood" | "fading" | "skimmed" | "unread" | "uncommitted";

export interface LineInfo {
  line: number; // 1-based, as git blame reports it
  state: State;
  sha?: string;
  agent?: string;
  understood_by?: string[];
}

export interface CommitInfo {
  author: string;
  date: string;
  summary: string;
  agent: string | null;
}

export interface Summary {
  lines: number;
  human: number;
  ai: number;
  understood: number;
  fading: number;
  skimmed: number;
  unread: number;
  debt_pct: number;
  tools: Record<string, number>;
  people: Record<string, number>;
}

export interface FileData {
  path: string;
  tracked: boolean;
  note?: string;
  critical?: boolean;
  summary?: Summary;
  commits?: Record<string, CommitInfo>;
  lines: LineInfo[];
}

export interface Span {
  state: State;
  start: number; // 1-based, inclusive
  end: number; // 1-based, inclusive
  sha?: string;
  agent?: string;
  understoodBy: string[];
}

/** States that get a colour in the gutter. Human-written and uncommitted lines are left alone. */
export const DECORATED: State[] = ["unread", "skimmed", "fading", "understood"];

export const LABELS: Record<State, string> = {
  unread: "Nobody has verified this",
  skimmed: "Only skimmed",
  fading: "Understanding is fading",
  understood: "Understood",
  human: "Written by a person",
  uncommitted: "Not committed yet",
};

const EXPLAIN: Record<State, string> = {
  unread: "No one on the team has shown they understand this AI-written code.",
  skimmed: "Someone reviewed it or took a quiz with a low score, but nobody has fully shown they understand it.",
  fading: "Someone understood it, but more than 180 days ago.",
  understood: "Someone passed a quiz, explained it or paired on it.",
  human: "Written by a person.",
  uncommitted: "Grok-map will track this line once it is committed.",
};

/**
 * Group consecutive lines with the same state and commit into spans, so the editor gets one
 * decoration (and one hover) per block instead of one per line. Lines skipped by grokmap
 * (blank lines, lone brackets) inside a block are bridged so the colour does not flicker.
 */
export function toSpans(lines: LineInfo[], maxGap = 3): Span[] {
  const spans: Span[] = [];
  for (const ln of [...lines].sort((a, b) => a.line - b.line)) {
    const last = spans[spans.length - 1];
    const by = ln.understood_by ?? [];
    if (
      last &&
      last.state === ln.state &&
      last.sha === ln.sha &&
      ln.line - last.end <= maxGap &&
      sameMembers(last.understoodBy, by)
    ) {
      last.end = ln.line;
    } else {
      spans.push({ state: ln.state, start: ln.line, end: ln.line, sha: ln.sha, agent: ln.agent, understoodBy: by });
    }
  }
  return spans;
}

function sameMembers(a: string[], b: string[]): boolean {
  return a.length === b.length && a.every((x, i) => x === b[i]);
}

export function agentName(agent: string | undefined | null, t: (en: string) => string = (en) => en): string {
  if (!agent) return t("a person");
  const known: Record<string, string> = {
    claude: "Claude",
    copilot: "GitHub Copilot",
    cursor: "Cursor",
    codex: "Codex",
    aider: "Aider",
    devin: "Devin",
    gemini: "Gemini",
    crush: "Crush",
    opencode: "opencode",
    amp: "Amp",
    cline: "Cline",
    windsurf: "Windsurf",
    "amazon-q": "Amazon Q",
  };
  if (agent === "ai") return t("an AI agent");
  return known[agent] ?? agent;
}

/** Translates English text and fills {placeholders}; the default leaves it in English. */
export type Translate = (en: string, vars?: Record<string, string | number>) => string;
const english: Translate = (en, vars = {}) => en.replace(/\{(\w+)\}/g, (m, k: string) => (k in vars ? String(vars[k]) : m));

/** Markdown for the hover over a span. `quizCommand` is a command: URI, or empty to leave it out. */
export function hoverMarkdown(span: Span, commits: Record<string, CommitInfo>, quizCommand = "", t: Translate = english): string {
  // translations are escaped too, so a translated string can't add links or markup
  const tm: Translate = (en, vars) => escapeMd(t(en)).replace(/\\\{(\w+)\\\}/g, (m, k: string) => (vars && k in vars ? String(vars[k]) : m));
  const parts = [`**Grok-map · ${tm(LABELS[span.state])}**`, "", tm(EXPLAIN[span.state])];
  const c = span.sha ? commits[span.sha] : undefined;
  if (c) {
    const author = escapeMd(c.author);
    const who = span.agent ? tm("{agent} (committed by {author})", { agent: escapeMd(agentName(span.agent, t)), author }) : author;
    parts.push("", tm("Written by {who} on {date} in {sha}: {summary}", { who, date: escapeMd(c.date), sha: `\`${escapeMd(span.sha ?? "")}\``, summary: escapeMd(c.summary) }));
  }
  if (span.understoodBy.length) {
    parts.push("", tm("Understood by {people}", { people: span.understoodBy.map(escapeMd).join(", ") }));
  }
  if (quizCommand && (span.state === "unread" || span.state === "skimmed" || span.state === "fading")) {
    parts.push("", `[${tm("Quiz me on this")}](${quizCommand})`);
  }
  return parts.join("\n");
}

export function escapeMd(text: string): string {
  return text.replace(/([\\`*_{}[\]()#+!|<>])/g, "\\$1");
}

/** Text for the status bar item, or undefined when there is nothing to show. */
export function statusText(data: FileData): string | undefined {
  const s = data.summary;
  if (!data.tracked || !s || s.ai === 0) return undefined;
  return `Grok-map ${s.debt_pct}%`;
}

export function statusTooltip(data: FileData, t: Translate = english): string {
  const s = data.summary;
  if (!s) return "Grok-map";
  const lines = [
    data.critical ? t("Comprehension debt {pct}% in this file (critical path)", { pct: s.debt_pct }) : t("Comprehension debt {pct}% in this file", { pct: s.debt_pct }),
    t("{ai} of {lines} lines written by AI: {unread} unread, {skimmed} skimmed, {fading} fading, {understood} understood", {
      ai: s.ai,
      lines: s.lines,
      unread: s.unread,
      skimmed: s.skimmed,
      fading: s.fading,
      understood: s.understood,
    }),
  ];
  const people = Object.entries(s.people);
  lines.push(people.length ? t("Understood by {people}", { people: people.map(([p, n]) => `${p} (${n})`).join(", ") }) : t("Nobody has shown they understand the AI-written code here yet."));
  return lines.join("\n");
}
