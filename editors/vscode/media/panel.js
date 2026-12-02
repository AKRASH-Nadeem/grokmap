// Grok-map panel front end. Renders the state the extension posts; sends user actions back.
(function () {
  "use strict";
  const vscode = typeof acquireVsCodeApi === "function" ? acquireVsCodeApi() : { postMessage() {}, getState() {}, setState() {} };
  const app = document.getElementById("app");
  const LOGO = app.dataset.logo;
  let state = null;
  // local quiz progress, kept across re-renders and webview reloads
  let local = Object.assign({ key: "", index: 0, drafts: [] }, vscode.getState() || {});

  const send = (type, data) => vscode.postMessage(Object.assign({ type }, data || {}));
  const esc = (s) =>
    String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  // escape, then show `code` spans the way the model writes them
  const rich = (s) => esc(s).replace(/`([^`\n]+)`/g, "<code>$1</code>");

  // ---- translations: English text is the key; the extension sends the table for the chosen language
  let LANG = "en";
  let STRINGS = {};
  let NUM = new Intl.NumberFormat("en");
  let RULES = new Intl.PluralRules("en");
  function setLanguage(lang, strings) {
    if (lang === LANG && strings === STRINGS) return;
    LANG = lang || "en";
    STRINGS = strings || {};
    try {
      NUM = new Intl.NumberFormat(LANG);
      RULES = new Intl.PluralRules(LANG);
    } catch {
      NUM = new Intl.NumberFormat("en");
      RULES = new Intl.PluralRules("en");
    }
    document.documentElement.lang = LANG;
  }
  // a translated string, escaped, with {placeholders} filled by values that are already HTML-safe
  const fill = (text, vars) => esc(text).replace(/\{(\w+)\}/g, (m, k) => (vars && k in vars ? String(vars[k]) : m));
  const t = (en, vars) => fill(typeof STRINGS[en] === "string" && STRINGS[en] ? STRINGS[en] : en, vars);
  // plural: the key is "one|other"; a translation may give {one, few, many, other, ...} for its language's rules
  const tn = (n, one, other, vars) => {
    const tr = STRINGS[`${one}|${other}`];
    let text;
    if (tr && typeof tr === "object") text = tr[RULES.select(n)] || tr.other || (n === 1 ? one : other);
    else text = n === 1 ? one : other;
    return fill(text, Object.assign({ n: fmt(n) }, vars || {}));
  };
  const fmt = (n) => NUM.format(Number(n || 0));
  const pct = (n) => `${NUM.format(Math.round(Number(n || 0)))}%`;
  const day = (iso) => {
    try {
      return new Intl.DateTimeFormat(LANG, { month: "short", day: "numeric", timeZone: "UTC" }).format(new Date(`${iso}T00:00:00Z`));
    } catch {
      return iso;
    }
  };
  const month = (iso) => {
    try {
      return new Intl.DateTimeFormat(LANG, { month: "short", year: "2-digit", timeZone: "UTC" }).format(new Date(`${iso}T00:00:00Z`));
    } catch {
      return iso;
    }
  };
  const ago = (iso) => {
    const m = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
    let rtf;
    try {
      rtf = new Intl.RelativeTimeFormat(LANG, { numeric: "auto" });
    } catch {
      rtf = new Intl.RelativeTimeFormat("en", { numeric: "auto" });
    }
    if (!(m >= 1)) return rtf.format(0, "minute");
    if (m < 60) return rtf.format(-m, "minute");
    const h = Math.round(m / 60);
    return h < 24 ? rtf.format(-h, "hour") : rtf.format(-Math.round(h / 24), "day");
  };

  const ICON = {
    refresh: '<svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"><path d="M13.5 8a5.5 5.5 0 1 1-1.6-3.9"/><path d="M13.5 2.5v3h-3"/></svg>',
    expand: '<svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M9.5 2.5h4v4M13.5 2.5 8.5 7.5M6.5 13.5h-4v-4M2.5 13.5l5-5"/></svg>',
    repo: '<svg width="13" height="13" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"><path d="M3 2.5h8.5a1 1 0 0 1 1 1v10H4.5A1.5 1.5 0 0 1 3 12V2.5Z"/><path d="M3 12a1.5 1.5 0 0 1 1.5-1.5h8"/></svg>',
    back: '<svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M10 3 5 8l5 5"/></svg>',
    quiz: '<svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M8 2 1.5 5.2 8 8.4l6.5-3.2L8 2Z"/><path d="M4 6.6v3.2c0 1 1.8 2.2 4 2.2s4-1.2 4-2.2V6.6"/></svg>',
    open: '<svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"><path d="M4 1.5h5.5L13 5v9.5H4z"/><path d="M9.5 1.5V5H13"/></svg>',
    check: '<svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="m3 8.5 3.2 3L13 4.5"/></svg>',
    copy: '<svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5"><rect x="5" y="5" width="8.5" height="8.5" rx="1.5"/><path d="M11 5V3.5A1.5 1.5 0 0 0 9.5 2h-6A1.5 1.5 0 0 0 2 3.5v6A1.5 1.5 0 0 0 3.5 11H5"/></svg>',
    gear: '<svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linejoin="round"><path d="M6.9 1.5h2.2l.4 1.8 1.2.5 1.6-1 1.6 1.6-1 1.6.5 1.2 1.8.4v2.2l-1.8.4-.5 1.2 1 1.6-1.6 1.6-1.6-1-1.2.5-.4 1.8H6.9l-.4-1.8-1.2-.5-1.6 1-1.6-1.6 1-1.6-.5-1.2-1.8-.4V6.9l1.8-.4.5-1.2-1-1.6 1.6-1.6 1.6 1 1.2-.5z"/><circle cx="8" cy="8" r="2"/></svg>',
    flame: '<svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"><path d="M8 14.5c2.8 0 4.5-1.9 4.5-4.4C12.5 6.9 9.5 5.6 9 1.5 6.8 3 6.3 5.2 6.5 6.6 5.6 6.1 5.2 5 5.2 4.3 3.9 5.6 3.5 7.6 3.5 10.1c0 2.5 1.7 4.4 4.5 4.4Z"/></svg>',
    eyeOff: '<svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"><path d="M2 2l12 12"/><path d="M6.6 3.6A6.9 6.9 0 0 1 8 3.5c3.6 0 6 4.5 6 4.5a11 11 0 0 1-1.8 2.3M4.1 4.9C2.8 6 2 8 2 8s2.4 4.5 6 4.5c1 0 1.9-.3 2.7-.7"/></svg>',
    eye: '<svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M2 8s2.4-4.5 6-4.5S14 8 14 8s-2.4 4.5-6 4.5S2 8 2 8Z"/><circle cx="8" cy="8" r="1.8"/></svg>',
    branch: '<svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"><circle cx="4.5" cy="3.5" r="1.5"/><circle cx="4.5" cy="12.5" r="1.5"/><circle cx="11.5" cy="5.5" r="1.5"/><path d="M4.5 5v6M11.5 7c0 2.5-2 3-5 4"/></svg>',
    folder: '<svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"><path d="M1.5 4a1 1 0 0 1 1-1h3.6l1.5 1.6h5.9a1 1 0 0 1 1 1V12a1 1 0 0 1-1 1h-11a1 1 0 0 1-1-1V4Z"/></svg>',
  };

  // ------------------------------------------------------------ pieces

  function ring(value, size, caption, label) {
    const r = 42;
    const c = 2 * Math.PI * r;
    const v = Math.max(0, Math.min(100, Number(value) || 0));
    return `<div class="ring" style="width:${size}px;height:${size}px" role="img" aria-label="${esc(label)}">
      <svg viewBox="0 0 100 100" aria-hidden="true">
        <defs><linearGradient id="mintGrad" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="var(--mint-hi)"/><stop offset="1" stop-color="var(--mint)"/></linearGradient></defs>
        <circle class="track" cx="50" cy="50" r="${r}" fill="none" stroke-width="8"/>
        <circle class="value" cx="50" cy="50" r="${r}" fill="none" stroke-width="8" stroke-linecap="round"
          stroke-dasharray="${c.toFixed(2)}" stroke-dashoffset="${(c * (1 - v / 100)).toFixed(2)}"/>
      </svg>
      <div class="center"><div class="big">${pct(v)}</div><div class="cap">${caption}</div></div>
    </div>`;
  }

  function stateBar(s, thin) {
    const total = (s.understood || 0) + (s.fading || 0) + (s.skimmed || 0) + (s.unread || 0);
    if (!total) return `<div class="bar${thin ? " thin" : ""}"></div>`;
    const seg = (k) => (s[k] ? `<i class="s-${k}" style="flex:${s[k]}" title="${label(k)}: ${tn(s[k], "{n} line", "{n} lines")}"></i>` : "");
    return `<div class="bar${thin ? " thin" : ""}" aria-hidden="true">${seg("understood")}${seg("fading")}${seg("skimmed")}${seg("unread")}</div>`;
  }
  const label = (k) => ({ understood: t("Understood"), fading: t("Fading"), skimmed: t("Only skimmed"), unread: t("Unchecked") })[k];

  function legend(s) {
    return `<div class="legend">${["unread", "skimmed", "fading", "understood"]
      .map((k) => `<div><span class="sw s-${k}"></span><span>${label(k)}</span><span class="n">${fmt(s[k])}</span></div>`)
      .join("")}</div>`;
  }

  function debtPill(debt) {
    const cls = debt >= 35 ? "bad" : debt >= 15 ? "warn" : "good";
    const word = debt >= 35 ? t("High debt") : debt >= 15 ? t("Some debt") : t("Low debt");
    return `<span class="pill ${cls}"><span class="dot"></span>${word} · ${pct(debt)}</span>`;
  }

  const PALETTE = ["#6e7bf2", "#c2358f", "#14919b", "#e07a3a", "#7c4dcc", "#3b6fe0", "#2e9d5b", "#b8860b"];
  function avatar(name) {
    let h = 0;
    for (const ch of name) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
    const base = name.split("@")[0].replace(/[._-]+/g, " ").trim();
    const parts = base.split(/\s+/);
    const initials = ((parts[0] || "?")[0] + (parts[1] ? parts[1][0] : (parts[0] || "")[1] || "")).toUpperCase();
    return `<span class="avatar" style="background:${PALETTE[h % PALETTE.length]}" aria-hidden="true">${esc(initials)}</span>`;
  }

  function header() {
    const repo = state && state.repo;
    return `<div class="top">
      <div class="brand"><img src="${esc(LOGO)}" alt=""><span class="word">Grok-map</span>
        ${repo ? `<button class="repo-chip" data-act="switchRepo" title="${t("{path}: switch or close", { path: esc(repo.path) })}" aria-haspopup="menu">${ICON.repo}<span>${esc(repo.name)}</span><svg width="10" height="10" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m4 6 4 4 4-4"/></svg></button>` : ""}
      </div>
      ${state && state.refreshing ? `<span class="fresh" title="${t("Showing the last numbers while new ones load")}">${t("refreshing…")}</span>` : ""}
      ${repo ? `<button class="icon-btn${state && state.refreshing ? " spin" : ""}" data-act="refresh" title="${state && state.updated ? t("Refresh (updated {when})", { when: esc(ago(state.updated)) }) : t("Refresh")}" aria-label="${t("Refresh")}">${ICON.refresh}</button>` : ""}
      <button class="icon-btn" data-act="settings" title="${t("Settings")}" aria-label="${t("Settings")}">${ICON.gear}</button>
      <button class="icon-btn" data-act="openInEditor" title="${t("Open in an editor tab")}" aria-label="${t("Open in an editor tab")}">${ICON.expand}</button>
    </div>`;
  }

  // ------------------------------------------------------------ screens

  function noRepo() {
    const recent = (state.recent || []).slice(0, 4);
    const ws = state.workspace || [];
    const options = [...ws.map((r) => ({ ...r, sub: t("Open in this window") })), ...recent.filter((r) => !ws.some((w) => w.path === r.path)).map((r) => ({ ...r, sub: esc(r.path) }))];
    return `<div class="empty fade-in">
      <img class="logo" src="${esc(LOGO)}" alt="">
      <h2>${t("Who understands your code?")}</h2>
      <p>${t("Pick a git repository. Grok-map finds the AI-written code nobody on your team has checked, then quizzes you on it.")}</p>
      <button class="btn primary" data-act="chooseRepo">${ICON.folder} ${t("Choose a repository")}</button>
    </div>
    ${options.length ? `<div class="section-title">${t("Recent")}</div>${options
      .map((r) => `<button class="list-btn" data-act="useRepo" data-path="${esc(r.path)}">${ICON.repo}<span class="grow"><div class="ellipsis">${esc(r.name)}</div><div class="sub ellipsis">${r.sub}</div></span></button>`)
      .join("")}` : ""}`;
  }

  function noCli() {
    const inst = state.install;
    if (inst && inst.phase === "running") {
      return `<div class="card thinking fade-in"><div class="orb"></div><div><div style="font-weight:600">${esc(inst.message)}</div><div class="muted small">${t("This takes under a minute")}</div></div></div>`;
    }
    return `<div class="card fade-in">
      <h3>${t("One-time setup")}</h3>
      <p style="margin:0 0 12px">${t("Grok-map reads your git history with a small command-line tool. Install it with one click (uses uv or pip):")}</p>
      ${inst && inst.phase === "failed" ? `<div class="saved" style="margin:0 0 12px;color:var(--fg)"><span>${esc(inst.message)} <a data-act="showLog">${t("Show details")}</a></span></div>` : ""}
      <button class="btn primary block" data-act="installCli">${t("Install for me")}</button>
      <p class="note" style="margin-top:14px">${t("Or run it yourself, then press {refresh}:", { refresh: `<a data-act="refresh">${t("Refresh")}</a>` })}</p>
      <div class="code"><span>pip install grokmap</span><button class="icon-btn" data-act="copy" data-text="pip install grokmap" title="${t("Copy")}">${ICON.copy}</button></div>
      <p class="note">${t("Installed somewhere else? Set the path in {settings}, or {uvx}. Now using {command}.", {
        settings: `<a data-act="vscodeSettings">${t("Grok-map settings")}</a>`,
        uvx: `<a data-act="useUvx">${t("run it with uvx")}</a>`,
        command: `<span class="mono">${esc(state.command)}</span>`,
      })}</p>
    </div>`;
  }

  function errorView() {
    return `<div class="card error fade-in">
      <h3>${t("Couldn't read this repository")}</h3>
      <pre>${state.error ? esc(state.error) : t("Unknown error")}</pre>
      <div class="row" style="margin-top:12px">
        <button class="btn primary" data-act="chooseRepo">${t("Choose another")}</button>
        <button class="btn" data-act="refresh">${t("Try again")}</button>
      </div>
    </div>`;
  }

  function loading() {
    return `<div class="card hero"><div class="skel" style="width:92px;height:92px;border-radius:50%"></div>
      <div class="grow"><div class="skel" style="height:10px;width:40%"></div><div class="skel" style="height:16px;width:85%;margin-top:9px"></div><div class="skel" style="height:16px;width:55%;margin-top:7px"></div></div></div>
      <div class="card"><div class="skel" style="height:8px"></div><div class="skel" style="height:12px;width:70%;margin-top:14px"></div><div class="skel" style="height:12px;width:60%;margin-top:8px"></div></div>
      <p class="muted small" style="text-align:center">${state.repo ? t("Reading the git history of {repo}…", { repo: esc(state.repo.name) }) : t("Reading the git history…")}</p>`;
  }

  function dashboardView() {
    const d = state.dash;
    if (!d.ai) {
      return `<div class="card empty fade-in">
        <img class="logo" src="${esc(LOGO)}" alt="" style="width:48px;height:48px">
        <h2>${t("No AI-written code found yet")}</h2>
        <p>${t("Grok-map spots AI code by the trailers and authors coding agents leave in commits, such as {example}.", { example: `<span class="mono">Co-Authored-By: Claude</span>` })} ${tn(d.lines, "{n} line checked.", "{n} lines checked.")}</p>
        <button class="btn" data-act="link" data-url="https://github.com/Aadithya-kl/grokmap#how-it-tells-ai-code-from-human-code">${t("How detection works")}</button>
      </div>${activeCard()}`;
    }
    const nobody = d.open;
    const hero = `<div class="card hero fade-in">
      ${ring(d.understoodPct, 92, t("understood"), t("{pct} of AI-written code understood", { pct: pct(d.understoodPct) }))}
      <div class="hero-text">
        <div class="kicker">${t("Comprehension")}</div>
        <div class="headline">${nobody ? tn(nobody, "{n} AI-written line nobody fully understands", "{n} AI-written lines nobody fully understands", { n: `<b>${fmt(nobody)}</b>` }) : t("Every AI-written line is understood")}</div>
        <div class="row" style="flex-wrap:wrap;gap:6px">${debtPill(d.debtPct)}<span class="muted small">${tn(d.lines, "{ai} of {n} line by AI", "{ai} of {n} lines by AI", { ai: fmt(d.ai) })}</span></div>
      </div>
    </div>`;
    const breakdown = `<div class="card fade-in">
      <h3>${t("AI-written code")}<button class="toggle ${d.codeOnly ? "on" : ""}" role="switch" aria-checked="${!!d.codeOnly}" data-act="codeOnly" title="${t("Leave out tests, docs, data and generated files")}"><span class="knob"></span>${t("Code only")}</button></h3>
      ${stateBar(d)}${legend(d)}
      <div class="more">${d.codeOnly ? t("{pct} of the code was written by AI", { pct: pct(d.aiPct) }) : t("{pct} of the repository was written by AI", { pct: pct(d.aiPct) })}${
        d.codeOnly && d.hiddenFiles ? ` · ${tn(d.hiddenFiles, "hiding {n} test, doc or data file", "hiding {n} test, doc or data files")}` : ""
      }</div>
      <div class="cta">
        <button class="btn primary block" data-act="quiz" data-path="" ${nobody ? "" : "disabled"}>${ICON.quiz} ${t("Quiz me on code nobody checked")}</button>
        <div class="hint">${t("About 2 minutes · 3 to 6 questions")}</div>
      </div>
    </div>`;
    const view = local.attn === "folders" ? "folders" : "files";
    const rows = view === "folders" ? d.folders : d.risky;
    const more = view === "folders" ? d.foldersMore : d.riskyMore;
    const rowHtml = (f) => {
      const folder = view === "folders";
      const owner = !folder && f.owners && f.owners.length ? ` · ${t("owner {who}", { who: esc(f.owners.slice(0, 2).join(", ")) })}` : "";
      const sub = folder ? `${f.dir ? esc(f.dir) + " · " : ""}${tn(f.files, "{n} file", "{n} files")}` : esc(f.dir || "/") + owner;
      return `<div class="file has-actions" tabindex="0" data-act="${folder ? "quiz" : "openFile"}" data-path="${esc(f.path)}" title="${esc(f.path)}${folder ? "/" : ""}">
        <div class="grow"><div class="name ellipsis">${folder ? `${ICON.folder} ` : ""}${esc(f.name)}${folder ? "/" : ""}${f.critical ? ` <span class="ctag" title="${t("Critical path")}">${ICON.flame}${t("critical")}</span>` : ""}</div><div class="dir ellipsis">${sub}</div></div>
        <div class="count"><b>${fmt(f.open)}</b> / ${fmt(f.ai)}</div>
        <div class="actions">
          <button class="btn sm" data-act="quiz" data-path="${esc(f.path)}" title="${folder ? t("Quiz me on this folder") : t("Quiz me on this file")}">${ICON.quiz} ${t("Quiz")}</button>
          <button class="btn sm ghost" data-act="review" data-path="${esc(f.path)}" title="${t("I reviewed it (counts as half understood)")}" aria-label="${t("Mark as reviewed")}">${ICON.eye}</button>
          ${f.critical ? "" : `<button class="btn sm ghost" data-act="critical" data-path="${esc(f.path)}" title="${t("Mark as a critical path: listed first, quizzed first")}" aria-label="${t("Mark critical")}">${ICON.flame}</button>`}
          <button class="btn sm ghost" data-act="ignore" data-path="${esc(f.path)}" data-folder="${folder ? "1" : ""}" title="${t("Ignore: leave it out of Grok-map")}" aria-label="${t("Ignore")}">${ICON.eyeOff}</button>
        </div>
        ${stateBar(f, true)}
      </div>`;
    };
    const risky = d.risky.length
      ? `<div class="card fade-in"><h3>${t("Needs attention")}
          <span class="tabs" role="tablist"><button role="tab" aria-selected="${view === "files"}" class="${view === "files" ? "on" : ""}" data-act="attn" data-view="files">${t("Files")}</button><button role="tab" aria-selected="${view === "folders"}" class="${view === "folders" ? "on" : ""}" data-act="attn" data-view="folders">${t("Folders")}</button></span></h3>
        <div class="files">${rows.map(rowHtml).join("")}</div>
        ${more ? `<div class="more">${view === "folders" ? tn(more, "and {n} more folder", "and {n} more folders") : tn(more, "and {n} more file", "and {n} more files")}</div>` : ""}
        <div class="more">${t("Hover a row: {quiz} quiz · {eye} reviewed · {flame} critical · {eyeOff} ignore", { quiz: ICON.quiz, eye: ICON.eye, flame: ICON.flame, eyeOff: ICON.eyeOff })}</div></div>`
      : "";
    const people = `<div class="card fade-in"><h3>${t("Who understands it")}</h3>${
      d.people.length
        ? `<div class="people">${d.people
            .slice(0, 6)
            .map((p) => `<div class="person">${avatar(p.name)}<span class="ellipsis">${esc(p.name)}</span><span class="n">${tn(p.lines, "{n} line", "{n} lines")}</span></div>`)
            .join("")}</div>`
        : `<p class="muted small" style="margin:0">${t("Nobody yet. Take the first quiz and you'll show up here.")}</p>`
    }</div>`;
    const tools = d.tools.length
      ? `<div class="card fade-in"><h3>${t("Written by")}</h3><div class="chips">${d.tools.map((x) => `<span class="chip">${x.name === "Other AI" ? t("Other AI") : esc(x.name)}<span class="n">${fmt(x.lines)}</span></span>`).join("")}</div></div>`
      : "";
    return `${updateBanner()}${hero}${branchCard()}<div class="grid"><div>${criticalCard()}${breakdown}${progressCard()}${activeCard()}${trendCard()}</div><div>${risky}${people}${tools}</div></div>`;
  }

  function trendCard() {
    const tr = state.trend;
    if (!tr) return "";
    const monthly = tr.by === "month";
    const lab = (p) => (monthly ? month(p.start) : day(p.start));
    const max = Math.max(1, ...tr.periods.map((p) => p.ai + p.human));
    const cols = tr.periods
      .map((p) => {
        const total = p.ai + p.human;
        const tip = `${monthly ? t("{period}: {ai} by AI, {human} by people", { period: esc(lab(p)), ai: tn(p.ai, "{n} line", "{n} lines"), human: fmt(p.human) }) : t("Week of {period}: {ai} by AI, {human} by people", { period: esc(lab(p)), ai: tn(p.ai, "{n} line", "{n} lines"), human: fmt(p.human) })}${total ? ` (${t("{pct} AI", { pct: pct((100 * p.ai) / total) })})` : ""}`;
        return `<div class="tcol" data-tip="${tip}" tabindex="0" aria-label="${tip}">
          <div class="tstack" style="height:${((100 * total) / max).toFixed(1)}%">
            ${p.human ? `<i class="t-people" style="flex:${p.human}"></i>` : ""}${p.ai ? `<i class="t-ai" style="flex:${p.ai}"></i>` : ""}
          </div></div>`;
      })
      .join("");
    const first = lab(tr.periods[0]);
    const last = tr.periods.length > 1 ? lab(tr.periods[tr.periods.length - 1]) : "";
    const few = tr.periods.length < 6 ? " few" : "";
    return `<div class="card fade-in">
      <h3>${monthly ? t("New code by month") : t("New code by week")}<span class="aside">${t("{pct} by AI", { pct: pct(tr.aiPct) })}</span></h3>
      <div class="tchart${few}" role="img" aria-label="${monthly ? tn(tr.periods.length, "Lines added in the last month: {ai} by AI, {human} by people", "Lines added in the last {n} months: {ai} by AI, {human} by people", { ai: fmt(tr.ai), human: fmt(tr.human) }) : tn(tr.periods.length, "Lines added in the last week: {ai} by AI, {human} by people", "Lines added in the last {n} weeks: {ai} by AI, {human} by people", { ai: fmt(tr.ai), human: fmt(tr.human) })}">${cols}</div>
      <div class="taxis${few}">${
        few
          ? `<span>${tr.periods.length === 1 ? (monthly ? esc(first) : t("Week of {period}", { period: esc(first) })) : t("{from} to {to}", { from: esc(first), to: esc(last) })}</span>`
          : `<span>${esc(first)}</span><span>${esc(last)}</span>`
      }</div>
      <div class="legend" style="grid-template-columns:1fr 1fr">
        <div><span class="sw t-ai"></span><span>${t("AI")}</span><span class="n">${fmt(tr.ai)}</span></div>
        <div><span class="sw t-people"></span><span>${t("People")}</span><span class="n">${fmt(tr.human)}</span></div>
      </div>
      <table class="sr-only"><caption>${monthly ? t("Lines added per month") : t("Lines added per week")}</caption><tr><th>${monthly ? t("Month") : t("Week")}</th><th>${t("AI")}</th><th>${t("People")}</th></tr>${tr.periods
        .map((p) => `<tr><td>${esc(lab(p))}</td><td>${fmt(p.ai)}</td><td>${fmt(p.human)}</td></tr>`)
        .join("")}</table>
    </div>`;
  }

  function updateBanner() {
    const o = state.cliOutdated;
    if (!o) return "";
    const inst = state.install;
    if (inst && inst.phase === "running") {
      return `<div class="card thinking fade-in"><div class="orb"></div><div><div style="font-weight:600">${esc(inst.message)}</div><div class="muted small">${t("Updating the Grok-map tool")}</div></div></div>`;
    }
    return `<div class="card update fade-in">
      <div class="row" style="align-items:flex-start">
        <div class="grow"><div style="font-weight:600">${t("Update the Grok-map tool")}</div>
        <div class="muted small">${t("You have {have}; this extension needs {need} or newer for progress, critical paths and settings.", { have: esc(o.have), need: esc(o.need) })}</div></div>
      </div>
      ${inst && inst.phase === "failed" ? `<div class="more" style="color:var(--fg)">${esc(inst.message)} <a data-act="showLog">${t("Show details")}</a></div>` : ""}
      <div class="row" style="margin-top:10px">
        <button class="btn primary grow" data-act="installCli">${t("Update now")}</button>
        <button class="btn" data-act="copy" data-text="pip install -U grokmap grokmap-mcp" title="${t("Copy the command")}">${ICON.copy} ${t("Copy command")}</button>
      </div>
    </div>`;
  }

  function progressCard() {
    const p = state.progress;
    if (!p) return "";
    const pts = p.points;
    const W = 300, H = 70, PADX = 6, PADY = 8;
    const max = Math.max(10, ...pts.map((x) => x.pct));
    const top = Math.min(100, Math.ceil(max / 10) * 10);
    const xy = (i, v) => [PADX + (i * (W - 2 * PADX)) / Math.max(1, pts.length - 1), H - PADY - ((H - 2 * PADY) * v) / top];
    const line = pts.map((x, i) => xy(i, x.pct).map((n) => n.toFixed(1)).join(",")).join(" ");
    const area = `${xy(0, 0).join(",")} ${line} ${xy(pts.length - 1, 0).join(",")}`;
    const [lx, ly] = xy(pts.length - 1, pts[pts.length - 1].pct);
    const cols = pts
      .map((x, i) => {
        const [cx] = xy(i, x.pct);
        const tip = `${t("Week of {period}: {pct} of today's AI code understood (whole repository)", { period: esc(day(x.start)), pct: pct(x.pct) })} · ${tn(x.checked, "{n} line checked that week", "{n} lines checked that week")}${x.me ? `, ${t("{n} by you", { n: fmt(x.me) })}` : ""}`;
        return `<div class="pcol" style="left:${((100 * (cx - (W - 2 * PADX) / pts.length / 2)) / W).toFixed(2)}%;width:${(100 / pts.length).toFixed(2)}%" data-tip="${tip}" tabindex="0" aria-label="${tip}"></div>`;
      })
      .join("");
    const pts1 = NUM.format(Math.abs(p.change));
    const change = p.change > 0 ? `<span class="up">▲ ${t("{n} pts", { n: pts1 })}</span>` : p.change < 0 ? `<span class="down">▼ ${t("{n} pts", { n: pts1 })}</span>` : `<span class="muted">${t("no change")}</span>`;
    return `<div class="card fade-in">
      <h3>${t("Your progress")}${p.streak > 1 ? `<span class="aside">🔥 ${tn(p.streak, "{n} week in a row", "{n} weeks in a row")}</span>` : ""}</h3>
      <div class="pstats">
        <div><b>${fmt(p.me)}</b><span>${t("lines you checked this week")}${p.meLastWeek ? ` · ${t("{n} last week", { n: fmt(p.meLastWeek) })}` : ""}</span></div>
        <div><b>${fmt(p.team)}</b><span>${t("by the team")}${p.teamPeople ? ` · ${tn(p.teamPeople, "{n} person", "{n} people")}` : ""}</span></div>
      </div>
      <div class="pchart" role="img" aria-label="${tn(pts.length, "Share of today's AI-written code (whole repository) understood at the end of the last week: from {from} to {to}", "Share of today's AI-written code (whole repository) understood at the end of each of the last {n} weeks: from {from} to {to}", { from: pct(pts[0].pct), to: pct(p.nowPct) })}">
        <svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" aria-hidden="true">
          <line class="grid" x1="0" x2="${W}" y1="${H - PADY}" y2="${H - PADY}"/>
          <polygon class="parea" points="${area}"/>
          <polyline class="pline" points="${line}" vector-effect="non-scaling-stroke"/>
        </svg>
        <span class="pdot" style="left:${((100 * lx) / W).toFixed(2)}%;top:${((100 * ly) / H).toFixed(2)}%"></span>
        ${cols}
      </div>
      <div class="taxis"><span>${esc(day(pts[0].start))}</span><span>${t("{change} since {date}", { change, date: esc(day(pts[0].start)) })}</span></div>
      <table class="sr-only"><caption>${t("Understood share by week")}</caption><tr><th>${t("Week")}</th><th>${t("Understood")}</th><th>${t("Lines checked")}</th></tr>${pts
        .map((x) => `<tr><td>${esc(day(x.start))}</td><td>${pct(x.pct)}</td><td>${fmt(x.checked)}</td></tr>`)
        .join("")}</table>
      ${!p.me && !p.team ? `<div class="more">${t("Nobody has checked any code this week yet. A quick quiz takes about two minutes.")}</div>` : ""}
    </div>`;
  }

  function criticalCard() {
    const c = state.dash && state.dash.critical;
    if (!c) return "";
    return `<div class="card critical fade-in">
      <h3>${ICON.flame} ${t("Critical paths")}<span class="aside">${tn(c.files, "{n} file", "{n} files")}</span></h3>
      <div class="headline-sm">${c.ai ? (c.open ? tn(c.ai, "{open} of {n} AI-written line not fully understood", "{open} of {n} AI-written lines not fully understood", { open: `<b>${fmt(c.open)}</b>` }) : tn(c.ai, "The {n} AI-written line is understood", "All {n} AI-written lines understood")) : t("No AI-written code on the critical paths")}</div>
      ${c.ai ? `<div style="margin-top:9px">${stateBar(c)}</div><div class="more">${t("{pct} understood", { pct: pct(c.understoodPct) })}</div>` : ""}
      ${c.open ? `<button class="btn primary block" style="margin-top:11px" data-act="quiz" data-path="critical:">${ICON.quiz} ${t("Quiz me on critical code first")}</button>` : ""}
    </div>`;
  }

  function branchCard() {
    const b = state.branch;
    if (!b) return "";
    const onDefault = b.base === `origin/${b.name}`;
    return `<div class="card branch fade-in">
      <h3>${ICON.branch} ${onDefault ? t("Not pushed yet") : t("This branch")}<span class="aside mono">${t("{branch} vs {base}", { branch: esc(b.name), base: esc(b.base) })}</span></h3>
      <div class="headline-sm">${b.open ? tn(b.ai, "{open} of {n} AI-written line you haven't checked", "{open} of {n} AI-written lines you haven't checked", { open: `<b>${fmt(b.open)}</b>` }) : tn(b.ai, "The {n} AI-written line is checked", "All {n} AI-written lines checked")}</div>
      <div class="more" style="margin-top:2px">${tn(b.commits, "{n} commit", "{n} commits")} · ${b.files.map((f) => esc(f.name)).slice(0, 3).join(", ")}${b.files.length > 3 ? "…" : ""}</div>
      ${b.open ? `<button class="btn primary block" style="margin-top:11px" data-act="quiz" data-path="diff:${esc(b.base)}">${ICON.quiz} ${t("Quiz me before I push")}</button>` : ""}
    </div>`;
  }

  function activeCard() {
    const a = state.active;
    if (!a) return "";
    const s = a.summary;
    if (!a.tracked || !s) {
      return `<div class="card active-file fade-in"><h3>${t("This file")}</h3><div class="title ellipsis">${esc(a.name)}</div><div class="meta">${a.note ? esc(a.note) : t("Not tracked by git yet.")}</div></div>`;
    }
    const open = (s.unread || 0) + (s.skimmed || 0) + (s.fading || 0);
    const people = Object.keys(s.people || {});
    return `<div class="card active-file fade-in">
      <h3>${t("This file")}${a.critical ? `<span class="aside" style="color:var(--unread)">${t("critical path")}</span>` : ""}</h3>
      <div class="title ellipsis" title="${esc(a.path)}">${esc(a.name)}</div>
      <div class="meta">${s.ai ? `${tn(s.lines, "{ai} of {n} line by AI", "{ai} of {n} lines by AI", { ai: fmt(s.ai) })} · ${t("debt {pct}", { pct: pct(s.debt_pct) })}${people.length ? ` · ${t("understood by {people}", { people: esc(people.slice(0, 2).join(", ")) + (people.length > 2 ? ` +${people.length - 2}` : "") })}` : ""}` : tn(s.lines, "{n} line, written by a person", "{n} lines, all written by people")}</div>
      ${s.ai ? stateBar(s) : ""}
      ${s.ai ? `<div class="row" style="margin-top:11px"><button class="btn ${open ? "primary" : ""} grow" data-act="quiz" data-path="${esc(a.path)}">${ICON.quiz} ${open ? t("Quiz me on this file") : t("Quiz me again")}</button></div>` : ""}
    </div>`;
  }

  // ------------------------------------------------------------ settings

  function settingsView() {
    const st = state.settings;
    const repo = state.repo;
    // labels are already HTML-safe (from t(), tn(), pct() or esc())
    const opt = (v, cur, text) => `<option value="${esc(v)}" ${String(v) === String(cur) ? "selected" : ""}>${text}</option>`;
    const list = (items, act, attr, empty) =>
      items && items.length
        ? `<div class="chips">${items.map((g) => `<span class="chip mono">${esc(g)}<button class="x" data-act="${act}" data-${attr}="${esc(g)}" title="${t("Remove")}" aria-label="${t("Remove {item}", { item: esc(g) })}">×</button></span>`).join("")}</div>`
        : `<div class="more" style="margin-top:0">${empty}</div>`;
    const repoPart = !repo
      ? `<p class="muted small" style="margin:0">${t("Pick a repository to change its settings.")}</p>`
      : st.loading
        ? `<div class="skel" style="height:90px"></div>`
        : st.outdated
          ? `<p class="muted small" style="margin:0 0 10px">${t("These settings need a newer Grok-map tool.")}</p>${updateBanner() || `<button class="btn primary" data-act="installCli">${t("Update the Grok-map tool")}</button>`}`
          : st.error
            ? `<pre class="muted small">${esc(st.error)}</pre>`
          : `<div class="srow"><div><b>${t("Pass score")}</b><span>${t("A quiz score at least this high counts as understood.")}</span></div>
              <select data-setting="pass_score">${[0.5, 0.6, 0.7, 0.8, 0.9].map((v) => opt(v, st.passScore, pct(v * 100))).join("")}${[0.5, 0.6, 0.7, 0.8, 0.9].includes(st.passScore) ? "" : opt(st.passScore, st.passScore, pct(st.passScore * 100))}</select></div>
            <div class="srow"><div><b>${t("Understanding fades after")}</b><span>${t("Then the code turns yellow until someone quizzes again.")}</span></div>
              <select data-setting="decay_days">${[30, 90, 180, 365].map((v) => opt(v, st.decayDays, tn(v, "{n} day", "{n} days"))).join("")}${[30, 90, 180, 365].includes(st.decayDays) ? "" : opt(st.decayDays, st.decayDays, tn(st.decayDays, "{n} day", "{n} days"))}</select></div>
            <div class="sblock"><b>${ICON.flame} ${t("Critical paths")}</b><span>${t("Listed first, with their own quiz. Add one from a row in Needs attention.")}</span>${list(st.critical, "uncritical", "glob", t("None yet."))}</div>
            <div class="sblock"><b>${ICON.eyeOff} ${t("Ignored")}</b><span>${t("Left out of Grok-map everywhere.")}</span>${list(st.exclude, "unignore", "glob", t("Nothing ignored."))}</div>
            <div class="more">${t("Saved in {file}. Commit it so your team uses the same settings.", { file: `<span class="mono">${esc(st.source || ".grokmap.toml")}</span>` })}</div>`;
    return `<div class="quiz-head">
        <button class="icon-btn" data-act="closeSettings" title="${t("Back")}" aria-label="${t("Back")}">${ICON.back}</button>
        <div class="grow"><div class="t">${t("Settings")}</div><div class="s">${repo ? esc(repo.name) : "&nbsp;"}</div></div>
      </div>
      <div class="card fade-in"><h3>${t("This repository")}<span class="aside">${t("shared with your team")}</span></h3>${repoPart}</div>
      <div class="card fade-in"><h3>${t("Just you")}<span class="aside">${t("this computer")}</span></h3>
        <div class="srow"><div><b>${t("Language")}</b><span>${t("For this panel, the quizzes and the gutter.")}</span></div>
          <select data-setting="language">${(st.languages || [])
            .map((l) => opt(l.id, st.language, l.id === "auto" ? t("Same as VS Code ({name})", { name: esc(l.name) }) : esc(l.name)))
            .join("")}</select></div>
        <div class="srow"><div><b>${t("Quiz length")}</b><span>${t("What the start screen picks first.")}</span></div>
          <select data-setting="depth">${opt("quick", st.depth, t("Quick · 3 questions"))}${opt("thorough", st.depth, t("Thorough · 4 to 6"))}</select></div>
        <div class="srow"><div><b>${t("Code only")}</b><span>${t("Leave tests, docs and data out of the numbers.")}</span></div>
          <button class="toggle ${st.codeOnly ? "on" : ""}" role="switch" aria-checked="${!!st.codeOnly}" data-act="setToggle" data-key="codeOnly" data-on="${st.codeOnly ? "" : "1"}"><span class="knob"></span></button></div>
        <div class="srow"><div><b>${t("Gutter colours")}</b><span>${t("Colour AI-written lines in the editor margin.")}</span></div>
          <button class="toggle ${st.gutter ? "on" : ""}" role="switch" aria-checked="${!!st.gutter}" data-act="setToggle" data-key="gutter" data-on="${st.gutter ? "" : "1"}"><span class="knob"></span></button></div>
        <div class="srow"><div><b>${t("AI model for quizzes")}</b><span>${st.models.length ? t("From the models VS Code has.") : t("No model in VS Code: quizzes go to your assistant.")}</span></div>
          ${st.models.length ? `<select data-setting="model">${st.models.map((m) => opt(m.id, st.model, esc(m.name))).join("")}</select>` : ""}</div>
        <div class="srow"><div><b>${t("Command")}</b><span class="mono">${esc(st.command)}</span></div><button class="btn sm" data-act="vscodeSettings">${t("Change")}</button></div>
      </div>
      <p class="note" style="text-align:center"><a data-act="link" data-url="https://github.com/Aadithya-kl/grokmap#readme">${t("Documentation")}</a> · <a data-act="link" data-url="https://github.com/Aadithya-kl/grokmap/issues/new">${t("Report a problem")}</a> · <a data-act="link" data-url="https://github.com/Aadithya-kl/grokmap/blob/main/CONTRIBUTING.md#translations">${t("Improve this translation")}</a></p>`;
  }

  // ------------------------------------------------------------ quiz screens

  function quizView() {
    const q = state.quiz;
    const head = `<div class="quiz-head">
      <button class="icon-btn" data-act="closeQuiz" title="${t("Back to the overview")}" aria-label="${t("Back")}">${ICON.back}</button>
      <div class="grow"><div class="t ellipsis">${t("Quiz · {title}", { title: esc(q.title) })}</div><div class="s">${q.lines ? `${tn(q.lines, "{n} line", "{n} lines")}${q.span ? ` · ${esc(q.span)}` : ""}` : "&nbsp;"}</div></div>
    </div>`;
    let body = "";
    if (q.phase === "loading" || q.phase === "grading") {
      body = `<div class="card thinking fade-in"><div class="orb"></div><div><div style="font-weight:600">${q.message ? esc(q.message) : t("Working…")}</div><div class="muted small">${q.model ? t("Using {model}", { model: esc(q.model) }) : t("This takes a few seconds")}</div></div></div>
        ${q.phase === "loading" ? `<div class="card"><div class="skel" style="height:10px;width:30%"></div><div class="skel" style="height:15px;margin-top:12px"></div><div class="skel" style="height:15px;width:70%;margin-top:7px"></div><div class="skel" style="height:90px;margin-top:14px"></div></div>` : ""}`;
    } else if (q.phase === "start") {
      body = startView(q);
    } else if (q.phase === "explain") {
      body = explainView(q);
    } else if (q.phase === "nothing") {
      body = `<div class="card result fade-in">${ring(100, 96, t("covered"), t("All of it understood"))}
        <h2>${t("Nothing left to quiz")}</h2><p>${t("You've already shown you understand every AI-written line here.")}</p>
        <button class="btn" style="margin-top:14px" data-act="closeQuiz">${t("Back to overview")}</button></div>`;
    } else if (q.phase === "choose") {
      body = chooseAssistant(q);
    } else if (q.phase === "error") {
      body = `<div class="card error fade-in"><h3>${t("The quiz didn't start")}</h3><pre>${esc(q.message)}</pre>
        <div class="row" style="margin-top:12px"><button class="btn primary" data-act="quiz" data-path="${esc(q.scope)}">${t("Try again")}</button><button class="btn" data-act="closeQuiz">${t("Back")}</button></div></div>
        ${state.assistants.length ? chooseAssistant(Object.assign({}, q, { message: undefined, orRun: true })) : ""}`;
    } else if (q.phase === "asking") {
      body = asking(q);
    } else if (q.phase === "done") {
      body = done(q);
    }
    return head + body;
  }

  function startView(q) {
    const depth = local.depth || q.depth || "quick";
    const files = q.files || [];
    const shown = files.slice(0, 4);
    const models = q.models || [];
    return `<div class="card fade-in">
      <h3>${t("You'll be quizzed on")}</h3>
      <div class="files">${shown
        .map(
          (f) => `<div class="file" tabindex="0" data-act="openFile" data-path="${esc(f.path)}" title="${t("Open {file}", { file: esc(f.path) })}">
            <div class="grow"><div class="name ellipsis">${esc(f.path.split("/").pop())}</div><div class="dir ellipsis">${esc(f.path.includes("/") ? f.path.slice(0, f.path.lastIndexOf("/")) : "/")} · ${t("lines {range}", { range: esc(f.span) })}</div></div>
            <div class="count">${tn(f.lines, "{n} line", "{n} lines", { n: `<b>${fmt(f.lines)}</b>` })}</div>
          </div>`,
        )
        .join("")}</div>
      ${files.length > shown.length ? `<div class="more">${tn(files.length - shown.length, "and {n} more file", "and {n} more files")}</div>` : ""}
      ${q.truncated ? `<div class="more">${tn(q.lines, "Cut to the riskiest line to keep it short. Quiz again afterwards for the rest.", "Cut to the riskiest {n} lines to keep it short. Quiz again afterwards for the rest.")}</div>` : ""}
      ${files.length && files[0].tools && files[0].tools.length ? `<div class="more">${t("Written by {tools}", { tools: esc([...new Set(files.flatMap((f) => f.tools))].join(", ")) })}</div>` : ""}
    </div>
    <div class="card fade-in">
      <h3>${t("How deep?")}</h3>
      <div class="seg" role="radiogroup" aria-label="${t("Quiz length")}">
        <button role="radio" aria-checked="${depth === "quick"}" class="${depth === "quick" ? "on" : ""}" data-act="depth" data-depth="quick"><b>${t("Quick")}</b><span>${tn(q.counts ? q.counts.quick : 3, "{n} question", "{n} questions")}</span><span>${t("about 2 min")}</span></button>
        <button role="radio" aria-checked="${depth === "thorough"}" class="${depth === "thorough" ? "on" : ""}" data-act="depth" data-depth="thorough"><b>${t("Thorough")}</b><span>${tn(q.counts ? q.counts.thorough : 5, "{n} question", "{n} questions")}</span><span>${t("about 5 min")}</span></button>
      </div>
      <button class="btn primary block" style="margin-top:12px" data-act="begin" data-mode="quiz">${ICON.quiz} ${t("Start the quiz")}</button>
      <div class="row" style="margin-top:8px">
        <button class="btn grow" data-act="begin" data-mode="explain" title="${t("Describe the code in a paragraph instead of answering questions")}">${t("Explain it instead")}</button>
        <button class="btn grow" data-act="closeQuiz">${t("Pick another file")}</button>
      </div>
      ${
        q.hasModel
          ? models.length > 1
            ? `<div class="model">${t("Graded by {model}", { model: `<select id="model" aria-label="${t("Model")}">${models.map((m) => `<option value="${esc(m.id)}" ${m.name === q.model ? "selected" : ""}>${esc(m.name)}</option>`).join("")}</select>` })}</div>`
            : `<div class="model">${t("Graded by {model}", { model: q.model ? esc(q.model) : t("VS Code's AI") })}</div>`
          : `<div class="model">${t("No AI model in VS Code: you'll pick your coding assistant next.")}</div>`
      }
    </div>`;
  }

  function explainView(q) {
    const key = `explain|${quizKey(q)}`;
    if (local.key !== key) local = { key, index: 0, drafts: [""], depth: local.depth };
    return `<div class="card qcard fade-in">
        <div class="qnum">${t("Explain it in your own words")}</div>
        <div class="qtext">${t("What does this code do, why is it built this way, and how could it fail?")}</div>
        <div class="qmeta">${esc(q.span || "")} · ${t("a paragraph is plenty")}</div>
        <textarea id="answer" style="min-height:170px" placeholder="${t("For example: it retries a payment when the network fails, waiting longer each time so…")}" aria-label="${t("Your explanation")}">${esc(local.drafts[0] || "")}</textarea>
        <div class="qactions">
          <button class="btn ghost" data-act="retake">${t("Back")}</button>
          <button class="btn primary" data-act="submitExplain">${ICON.check} ${t("Check my explanation")}</button>
        </div>
      </div>
      <div class="model">${t("Graded by {model}", { model: q.model ? esc(q.model) : t("VS Code's AI") })}</div>`;
  }

  function chooseAssistant(q) {
    const list = state.assistants || [];
    const COLORS = { "anthropic.claude-code": "#d97757", "github.copilot-chat": "#6e7bf2", "kilocode.kilo-code": "#e6b800", cursor: "#2b2b2b", "saoudrizwan.claude-dev": "#14919b", "rooveterinaryinc.roo-cline": "#7c4dcc" };
    const sub = (id) => (id === "github.copilot-chat" ? t("Fills in the chat for you") : t("Copies the quiz, opens the chat"));
    return `<div class="card fade-in">
      <h3>${t("Run the quiz with your assistant")}</h3>
      <p style="margin:0">${q.orRun ? t("Or run it with your assistant:") : q.message ? esc(q.message) : t("VS Code has no AI model to run the quiz here, so let your coding assistant ask the questions. It records your score in Grok-map when you're done.")}</p>
      <div class="assist">
        ${list
          .map(
            (a) => `<button data-act="handoff" data-id="${esc(a.id)}"><span class="mark" style="background:${COLORS[a.id] || "#555"}">${esc(a.name[0])}</span><span><div class="nm">${esc(a.name)}</div><div class="sub">${sub(a.id)}</div></span></button>`,
          )
          .join("")}
        <button data-act="handoff" data-id="copy"><span class="mark" style="background:var(--card-hi);color:var(--fg)">${ICON.copy}</span><span><div class="nm">${t("Copy the quiz")}</div><div class="sub">${t("Paste it into any AI chat")}</div></span></button>
      </div>
      <p class="note">${t("Want quizzes right here? Install an extension that adds a model to VS Code, such as {copilot}.", { copilot: `<a data-act="link" data-url="https://marketplace.visualstudio.com/items?itemName=GitHub.copilot-chat">GitHub Copilot</a>` })}</p>
    </div>`;
  }

  function quizKey(q) {
    return `${state.repo ? state.repo.path : ""}|${q.scope}|${(q.questions || []).map((x) => x.question).join("|")}`;
  }

  function asking(q) {
    const key = quizKey(q);
    if (local.key !== key) local = { key, index: 0, drafts: q.questions.map(() => "") };
    const i = Math.min(local.index, q.questions.length - 1);
    const item = q.questions[i];
    const last = i === q.questions.length - 1;
    const answered = local.drafts.filter((d) => d && d.trim() && d !== SKIP).length;
    return `<div class="steps" aria-hidden="true">${q.questions.map((_, k) => `<i class="${k <= i ? "on" : ""}"></i>`).join("")}</div>
      <div class="card qcard fade-in">
        <div class="qnum">${t("Question {n} of {total}", { n: fmt(i + 1), total: fmt(q.questions.length) })}${item.topic ? ` · ${esc(item.topic)}` : ""}</div>
        <div class="qtext">${rich(item.question)}</div>
        <div class="qmeta">${item.lines ? t("Lines {range}", { range: esc(item.lines) }) : ""}</div>
        <textarea id="answer" placeholder="${t("Answer in your own words. Two or three sentences is plenty.")}" aria-label="${t("Your answer")}">${esc(shown(local.drafts[i]))}</textarea>
        <div class="qactions">
          <span class="kbd">${t("{key}+Enter to continue", { key: navigator.platform.includes("Mac") ? "⌘" : "Ctrl" })}</span>
          ${i > 0 ? `<button class="btn ghost" data-act="prevQ">${t("Back")}</button>` : ""}
          ${!last && (answered > 0 || i > 0) ? `<button class="btn ghost" data-act="finishNow" title="${t("Grade now; questions you haven't answered count as \"I don't know\"")}">${t("Finish now")}</button>` : ""}
          <button class="btn" data-act="skipQ">${t("I don't know")}</button>
          <button class="btn primary" data-act="nextQ">${last ? `${ICON.check} ${t("Check my answers")}` : t("Next")}</button>
        </div>
      </div>
      ${q.model ? `<div class="model">${t("Questions by {model}", { model: esc(q.model) })}</div>` : ""}`;
  }

  function done(q) {
    const score = Math.round((q.score || 0) * 100);
    const titles = { understood: t("You understand this code"), partly: t("Partly there"), "not-yet": t("Not yet") };
    const subs = {
      understood: t("This code now counts as understood, by you."),
      partly: t("It's recorded as skimmed. Read the explanations below, then try again later."),
      "not-yet": t("Nothing changes for this code. Read the explanations below, then try again."),
    };
    const v = (s) => (s >= 1 ? ["v1", t("Correct")] : s > 0 ? ["v05", t("Partly")] : ["v0", t("Missed")]);
    return `<div class="card result fade-in">
        ${ring(score, 108, t("score"), t("Score {pct}", { pct: pct(score) }))}
        <h2>${titles[q.verdict] || t("Done")}</h2><p>${subs[q.verdict] || ""}</p>
        ${q.saved ? `<div class="saved">${ICON.check}<span>${esc(q.saved)}</span></div>` : `<div class="saved"><div class="orb" style="width:14px;height:14px"></div><span>${t("Saving your result…")}</span></div>`}
        ${q.committed ? `<div class="saved">${ICON.check}<span>${esc(q.committed)}</span></div>` : ""}
        <div class="stack" style="margin-top:12px">
          ${q.canCommit ? `<button class="btn primary block" data-act="commitLedger" title="${t("Commits only .grokmap/ledger.jsonl. Nothing is pushed.")}">${ICON.check} ${t("Commit to git")}</button>` : ""}
          <button class="btn block" data-act="retake">${q.verdict === "understood" ? t("Quiz me again") : t("Retake with new questions")}</button>
        </div>
      </div>
      ${q.missing && q.missing.length ? `<div class="card answer-card fade-in"><div class="ans-label" style="margin-top:0">${t("What your explanation left out")}</div><ul class="missing">${q.missing.map((m) => `<li>${rich(m)}</li>`).join("")}</ul></div>` : ""}
      ${(q.questions || [])
        .map((item, i) => {
          const g = (q.grades || [])[i] || { score: 0, feedback: "", answer: "" };
          const [cls, word] = v(g.score);
          return `<div class="card answer-card fade-in">
            <div class="row" style="align-items:flex-start"><div class="q grow">${i + 1}. ${rich(item.question)}</div><span class="verdict ${cls}">${word}</span></div>
            ${g.feedback ? `<div class="ans">${rich(g.feedback)}</div>` : ""}
            <div class="ans-label">${q.mode === "explain" ? t("Your explanation") : t("Your answer")}</div><div class="ans yours">${(q.answers || [])[i] && (q.answers || [])[i] !== SKIP ? esc(q.answers[i]) : (q.answers || [])[i] === SKIP ? t("I don't know") : t("(no answer)")}</div>
            ${g.answer ? `<div class="ans-label">${q.mode === "explain" ? t("A good explanation") : t("A good answer")}</div><div class="ans">${rich(g.answer)}</div>` : ""}
          </div>`;
        })
        .join("")}
      <div class="row"><button class="btn primary grow" data-act="closeQuiz">${t("Back to overview")}</button></div>`;
  }

  // "I don't know" is sent to the extension in English, so grading treats it as blank in any language
  const SKIP = "I don't know";
  const shown = (draft) => (draft === SKIP ? "" : draft || "");

  // ------------------------------------------------------------ render + events

  function render() {
    if (!state) {
      app.innerHTML = header() + `<div class="card"><div class="skel" style="height:80px"></div></div>`;
      return;
    }
    let body;
    if (state.settings) body = settingsView();
    else if (state.quiz) body = quizView();
    else if (state.phase === "norepo") body = noRepo();
    else if (state.phase === "nocli") body = noCli();
    else if (state.phase === "error") body = errorView();
    else if (state.phase === "loading" || !state.dash) body = loading();
    else body = dashboardView();
    const focusAnswer = document.activeElement && document.activeElement.id === "answer";
    app.innerHTML = header() + body;
    const ta = document.getElementById("answer");
    if (ta) {
      ta.addEventListener("input", () => {
        local.drafts[local.index] = ta.value;
        vscode.setState(local);
      });
      ta.addEventListener("keydown", (e) => {
        if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) {
          e.preventDefault();
          act(state.quiz && state.quiz.phase === "explain" ? "submitExplain" : "nextQ");
        }
      });
      if (focusAnswer || !ta.value) ta.focus();
    }
    app.querySelectorAll("select[data-setting]").forEach((el) =>
      el.addEventListener("change", () => send("saveSetting", { key: el.dataset.setting, value: el.value })),
    );
    const sel = document.getElementById("model");
    if (sel) sel.addEventListener("change", () => send("pickModel", { id: sel.value }));
  }

  function act(name, el) {
    const q = state && state.quiz;
    switch (name) {
      case "nextQ":
      case "skipQ": {
        if (!q || !q.questions) return;
        if (name === "skipQ") local.drafts[local.index] = SKIP;
        if (local.index < q.questions.length - 1) {
          local.index++;
          vscode.setState(local);
          render();
        } else {
          vscode.setState(local);
          send("answers", { answers: q.questions.map((_, k) => local.drafts[k] || "") });
        }
        return;
      }
      case "finishNow":
        if (!q || !q.questions) return;
        vscode.setState(local);
        send("answers", { answers: q.questions.map((_, k) => local.drafts[k] || "") });
        return;
      case "depth":
        local.depth = el.dataset.depth;
        vscode.setState(local);
        render();
        return;
      case "begin":
        send("begin", { depth: local.depth || (q && q.depth) || "quick", mode: el.dataset.mode });
        return;
      case "submitExplain":
        send("explanation", { text: local.drafts[0] || "" });
        return;
      case "prevQ":
        local.index = Math.max(0, local.index - 1);
        vscode.setState(local);
        render();
        return;
      case "quiz":
        local = { key: "", index: 0, drafts: [], depth: local.depth, attn: local.attn };
        vscode.setState(local);
        send("quiz", { path: el ? el.dataset.path || "" : "" });
        return;
      case "attn":
        local.attn = el.dataset.view;
        vscode.setState(local);
        render();
        return;
      case "codeOnly":
        send("codeOnly", { on: !(state.dash && state.dash.codeOnly) });
        return;
      case "ignore":
        send("ignore", { path: el.dataset.path, folder: !!el.dataset.folder });
        return;
      case "critical":
        send("critical", { path: el.dataset.path });
        return;
      case "uncritical":
        send("critical", { path: el.dataset.glob, remove: true });
        return;
      case "unignore":
        send("unignore", { glob: el.dataset.glob });
        return;
      case "setToggle":
        send("saveSetting", { key: el.dataset.key, value: !!el.dataset.on });
        return;
      case "review":
        send("review", { path: el.dataset.path });
        return;
      case "useRepo":
      case "openFile":
        send(name, { path: el.dataset.path });
        return;
      case "handoff":
        send("handoff", { id: el.dataset.id });
        return;
      case "copy":
        send("copy", { text: el.dataset.text });
        return;
      case "link":
        send("link", { url: el.dataset.url });
        return;
      default:
        send(name);
    }
  }

  app.addEventListener("click", (e) => {
    const el = e.target.closest("[data-act]");
    if (!el || el.disabled) return;
    e.preventDefault();
    e.stopPropagation();
    act(el.dataset.act, el);
  });
  app.addEventListener("keydown", (e) => {
    if ((e.key === "Enter" || e.key === " ") && e.target.classList && e.target.classList.contains("file")) {
      e.preventDefault();
      act("openFile", e.target);
    }
  });
  // hover tooltip for the trend chart
  const tip = document.createElement("div");
  tip.className = "tip";
  tip.setAttribute("role", "tooltip");
  document.body.appendChild(tip);
  const showTip = (el) => {
    tip.textContent = el.dataset.tip;
    const r = el.getBoundingClientRect();
    tip.style.display = "block";
    const w = tip.offsetWidth;
    tip.style.left = `${Math.max(6, Math.min(window.innerWidth - w - 6, r.left + r.width / 2 - w / 2))}px`;
    tip.style.top = `${r.top + window.scrollY - tip.offsetHeight - 8}px`;
  };
  const hideTip = () => (tip.style.display = "none");
  app.addEventListener("mouseover", (e) => {
    const el = e.target.closest(".tcol, .pcol");
    if (el) showTip(el);
    else hideTip();
  });
  app.addEventListener("focusin", (e) => (e.target.classList && (e.target.classList.contains("tcol") || e.target.classList.contains("pcol")) ? showTip(e.target) : hideTip()));
  app.addEventListener("mouseleave", hideTip);

  window.addEventListener("message", (e) => {
    if (e.data && e.data.type === "state") {
      state = e.data.state;
      if (state.i18n) setLanguage(state.i18n.lang, state.i18n.strings);
      render();
    }
  });
  render();
  send("ready");
})();
