<div align="center">

<img src="../logo.svg" alt="Grok-map" width="112">

# Grok-map

**Finde den KI-geschriebenen Code, den niemand in deinem Team versteht, und bau diese Schuld Quiz für Quiz ab.**

[![PyPI](https://img.shields.io/pypi/v/grokmap-mcp?label=pypi&color=blue)](https://pypi.org/project/grokmap-mcp/)
[![VS Code](https://vsmarketplacebadges.dev/version-short/aadithya-kl.grokmap.svg?label=VS%20Code&color=0098FF)](https://marketplace.visualstudio.com/items?itemName=aadithya-kl.grokmap)
[![MCP Registry](https://img.shields.io/badge/MCP_Registry-io.github.Aadithya--kl%2Fgrokmap-6e56cf)](https://registry.modelcontextprotocol.io/v0/servers?search=io.github.Aadithya-kl/grokmap)
![python](https://img.shields.io/badge/python-3.11%2B-blue)
![license](https://img.shields.io/badge/license-MIT-lightgrey)

[English](../../README.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Español](README.es.md) · [Português (Brasil)](README.pt-BR.md) · **Deutsch** · [Français](README.fr.md) · [Русский](README.ru.md) · [हिन्दी](README.hi.md) · [தமிழ்](README.ta.md)

<img src="../demo.gif" alt="Grok-map" width="900">

</div>

> Dies ist eine Übersetzung des englischen README. Die vollständige Referenz zu Befehlen, CI und Konfiguration steht im [englischen README](../../README.md). Übersetzungsfehler gefunden? [Schick gern eine Korrektur](https://github.com/Aadithya-kl/grokmap/blob/main/CONTRIBUTING.md#translations).

---

Coding-Agents schreiben inzwischen einen großen Teil des Codes, den wir ausliefern. Die Tests laufen durch, der Diff sieht sauber aus, er wird gemergt. Einen Monat später geht nachts um zwei etwas kaputt, und niemand im Team kann erklären, wie dieses Modul funktioniert.

Diese Lücke hat einen Namen: **Verständnisschuld** (comprehension debt), die Differenz zwischen der Menge an Code in deinem System und dem Teil davon, den tatsächlich jemand versteht. Sie taucht weder in Lintern noch in der Testabdeckung oder in Code-Review-Dashboards auf.

**Grok-map misst sie.** Es verfolgt jede Zeile deines Repositorys bis zu dem Commit, der sie geschrieben hat, erkennt Commits von KI-Agents (Claude Code, Copilot, Cursor, Codex, Aider, Devin, Gemini …) und gleicht sie mit einem gemeinsamen Ledger ab, in dem steht, wer *gezeigt* hat, dass er diesen Code versteht. Dann zeichnet es dir eine Karte.

```
$ grokmap status
Grok-map · shopcart @ c3088b29ff

  Comprehension debt   34.5%
  Lines scanned        255 in 12 files
  Written by AI        218 lines (85.5%)  — claude 141, copilot 56, cursor 21
    understood         83  (38%)
    fading             21
    skimmed            73
    nobody checked     41
  Critical paths       40.7% debt over 86 lines
  Understood by        alex@example.com (53), priya@example.com (51)
```

## So baust du sie ab: Dein Agent fragt dich ab

Grok-map bringt einen **Agent-Skill** mit. Wenn dein Coding-Agent etwas Größeres geschrieben hat, bietet er ein Zwei-Minuten-Quiz genau zu den Zeilen an, bei denen du dein Verständnis noch nicht gezeigt hast, bewertet ehrlich und speichert das Ergebnis:

```text
du     > ja, frag mich vor dem Commit ab
agent  > (führt aus: grokmap quiz --uncommitted)
         Frage 1 von 3. Eine Zahlungsanfrage läuft in einen Timeout, nachdem der Anbieter das Geld schon abgebucht hat.
         Was verhindert, dass der Retry den Kunden ein zweites Mal belastet?
du     > der Idempotency-Key: ein Hash aus Bestell-ID und Betrag, also nutzt der Retry denselben
agent  > Richtig (1/1). Der Anbieter sieht denselben Idempotency-Key und gibt die erste Buchung zurück.
         Frage 2 von 3. Eine Karte wird mit HTTP 402 abgelehnt. Wie oft rufen wir die API auf, und warum?
du     > dreimal? wegen des Retry-Decorators
agent  > Nicht ganz (0/1). 4xx-Fehler werden mit retryable=False geworfen, und der Decorator wirft sie
         sofort weiter, also genau ein Aufruf. Nur 5xx- und Netzwerkfehler werden wiederholt.
         …
agent  > Ergebnis 0.67. Gespeichert (grokmap mark … --score 0.67 --method quiz).
```

Verständnis wird **pro Zeile** erfasst. Schreibt der Agent später eine Zeile um, zu der du ein Quiz gemacht hast, zählt sie wieder als neuer, noch nicht verstandener Code. Verständnis, das älter als 180 Tage ist, wird als *verblassend* angezeigt.

## Installation

```bash
pipx install grokmap        # pip install grokmap
uvx grokmap status          # no install
```

Python 3.11+ und git. Keine weiteren Abhängigkeiten, keine Netzwerkaufrufe, nichts verlässt deinen Rechner.

### Den Skill zu deinem Coding-Agent hinzufügen

**Claude Code:**

```text
/plugin install grokmap --marketplace Aadithya-kl/grokmap
```

(oder `/plugin marketplace add Aadithya-kl/grokmap`, dann `/plugin install grokmap@grokmap`). Das Plugin startet den MCP-Server mit `uvx` und braucht daher [uv](https://docs.astral.sh/uv/).

**Jeder Agent, der `SKILL.md`-Dateien liest** (Codex, Cursor, Gemini CLI, OpenCode …):

```bash
npx skills add Aadithya-kl/grokmap
```

Dann einfach sagen: **„Frag mich zum Payments-Modul ab“**, oder den Agent nach einer Änderung von selbst fragen lassen.

### MCP-Server: Der Agent prüft, bevor er etwas ändert

Der Skill bringt dem Agent bei, dich abzufragen. Der MCP-Server geht weiter: Bevor der Agent Code ändert, kann er fragen: **„Versteht in diesem Team überhaupt jemand diesen Code?“**, und vorsichtiger vorgehen, wenn die Antwort Nein lautet.

```json
{
  "mcpServers": {
    "grokmap": { "command": "uvx", "args": ["grokmap-mcp"] }
  }
}
```

[![Install in VS Code](https://img.shields.io/badge/VS_Code-Install_grokmap-0098FF?logo=visualstudiocode&logoColor=white)](https://insiders.vscode.dev/redirect/mcp/install?name=grokmap&config=%7B%22command%22%3A%22uvx%22%2C%22args%22%3A%5B%22grokmap-mcp%22%5D%7D)
[![Add to Cursor](https://cursor.com/deeplink/mcp-install-dark.svg)](https://cursor.com/en/install-mcp?name=grokmap&config=eyJjb21tYW5kIjogInV2eCIsICJhcmdzIjogWyJncm9rbWFwLW1jcCJdfQ==)

Dieser Block funktioniert in Claude Desktop, Cursor (`.cursor/mcp.json`), Windsurf und den meisten anderen Clients. Ansonsten:

```bash
claude mcp add grokmap -- uvx grokmap-mcp      # Claude Code
codex mcp add grokmap -- uvx grokmap-mcp       # Codex CLI
code --add-mcp '{"name":"grokmap","command":"uvx","args":["grokmap-mcp"]}'   # VS Code
```

| Tool | Was der Agent bekommt |
|---|---|
| `comprehension_risk` | Für die Dateien, die er ändern will: eine Risikostufe von *none* bis *very high*, wer sie versteht und was zu tun ist (Änderung erklären, Diff klein halten, ein Quiz anbieten). |
| `repo_status` | Schuld, KI-Anteil und die riskantesten Dateien. |
| `who_understands` | Wer gezeigt hat, dass er eine Datei oder einen Ordner versteht, damit der Agent weiß, wen er fragen kann. |
| `quiz_brief` | Genau die Zeilen, bei denen du dein Verständnis noch nicht gezeigt hast, plus die Bewertungsregeln. |
| `record_understanding` | Speichert ein Quiz, eine Erklärung, ein Review oder Pairing im gemeinsamen Ledger. Das einzige Tool, das schreibt. |
| `pr_comprehension` | Die KI-geschriebenen Zeilen, die ein Branch hinzufügt, und wie viele davon verstanden sind. |
| `ai_trend` | Wie viel des pro Woche oder Monat hinzugefügten Codes welcher Agent geschrieben hat. |

Alles läuft lokal auf deiner git-Historie: keine Netzwerkaufrufe, keine API-Keys.

### VS-Code-Erweiterung: Dashboard, Quizze und Farben im Editorrand

Die [Grok-map-Erweiterung](https://marketplace.visualstudio.com/items?itemName=aadithya-kl.grokmap) fügt der Seitenleiste ein **Grok-map-Panel** hinzu, das sich auch als Editor-Tab öffnen lässt:

- **Repositorys:** Wähle ein beliebiges Repository, ohne es als Ordner zu öffnen.
- **Dashboard:** wie viel des KI-geschriebenen Codes irgendjemand versteht, und welche Dateien Aufmerksamkeit brauchen.
- **Quizze:** direkt dort. Die Fragen schreibt und bewertet das KI-Modell, das du schon in VS Code hast (etwa Copilot), und das Ergebnis landet direkt im Ledger.
- **Dieser Branch:** die KI-geschriebenen Zeilen, die dein Branch hinzufügt und die du noch nicht geprüft hast, mit **Quiz vor dem Push**.
- **Fortschritt und kritische Pfade:** was du und das Team diese Woche geprüft habt, der Verlauf des verstandenen Anteils und kritische Ordner, die zuerst angezeigt und abgefragt werden.
- **Sprache:** Das Panel folgt der Anzeigesprache von VS Code und lässt sich in den Einstellungen umstellen. Auch die Quizfragen kommen in deiner Sprache.

![Grok-map VS Code](../vscode-panel.png)

Im Editorrand bekommt jede KI-geschriebene Zeile eine Farbe: **Rot**, wo sie niemand geprüft hat, **Orange**, wo sie nur überflogen wurde, **Gelb**, wo das Verständnis verblasst, und **Grün**, wo jemand gezeigt hat, dass er sie versteht. Fahr mit der Maus über einen Block, um zu sehen, welcher Agent ihn in welchem Commit geschrieben hat und wer ihn versteht.

Such in der Erweiterungsansicht nach **Grok-map** und klick auf Installieren, oder führ `code --install-extension aadithya-kl.grokmap` aus.

## Schnellstart

```bash
cd your-repo
grokmap init              # .grokmap.toml + ledger
grokmap status
grokmap report --open     # HTML heatmap
grokmap quiz src/payments/client.py
```

Committe `.grokmap/ledger.jsonl`, damit dein ganzes Team eine gemeinsame Karte hat. Die Datei enthält ein JSON-Objekt pro Zeile und eine git-Regel `merge=union`, daher gibt es beim Mergen keine Konflikte.

## So funktioniert es

1. **Zuordnung.** Für jede erfasste Textdatei ordnet `git blame -w` jede Zeile in `HEAD` dem Commit zu, der sie zuletzt geändert hat. Leerzeilen und einzelne Klammern werden ignoriert.
2. **KI-Erkennung.** Ein Commit zählt nur dann als KI-geschrieben, wenn er Spuren trägt, die die Tools selbst hinterlassen: etwa `Co-Authored-By: Claude`, den Copilot-Coding-Agent als Autor, `cursoragent@cursor.com` oder `(aider)`. Eigene Regeln kannst du in `.grokmap.toml` ergänzen. Squash-Merges behalten die Co-Author-Trailer, die Erkennung übersteht also den üblichen GitHub-Workflow.
3. **Verständnis.** Jeder Ledger-Eintrag speichert kurze Hashes der abgefragten Zeilen. Eine Zeile ist *verstanden*, wenn jemand ein Quiz zu ihrem aktuellen Inhalt bestanden hat, *überflogen* bei niedrigem Ergebnis oder einem Review, und *verblassend*, wenn das Bestehen länger als `decay_days` zurückliegt.
4. **Schuld** = ungelesene KI-Zeilen + ½ × (überflogene + verblassende KI-Zeilen), geteilt durch alle relevanten Zeilen.

## FAQ

**Ist das Überwachung?** Nein. Grok-map misst *Code*, nicht Menschen. Niemand wird abgefragt, der es nicht möchte, das Ledger enthält nur, was Leute selbst eintragen wollten, und die zentrale Zahl betrifft die Codebasis. Wenn dein Team damit Leute ranken würde, setz es nicht ein.

**Was ist mit KI-Code, der aus einem Chatfenster eingefügt wurde?** Den sieht Grok-map nicht, also zählt er als von Menschen geschrieben. Die Erkennung ist bewusst vorsichtig: Sie markiert nur Commits mit echten Belegen und rät nie anhand des Codestils. Ein Trailer `AI-Assisted:` (oder ein eigenes Muster) löst das für die Zukunft.

**Schickt das Quiz meinen Code irgendwohin?** Grok-map selbst macht keine Netzwerkaufrufe. Dein Coding-Agent liest das Quiz-Briefing wie jede andere Datei, mit der er ohnehin arbeitet.

## Mehr dazu

Die Befehlsliste, die Nutzung in CI und PR-Kommentaren, die Konfigurationsoptionen und Hinweise zum Mitmachen stehen im [englischen README](../../README.md). Lizenz: MIT.
