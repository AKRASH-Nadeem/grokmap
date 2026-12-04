<div align="center">

<img src="../logo.svg" alt="Grok-map" width="112">

# Grok-map

**Trouvez le code écrit par l’IA que personne dans votre équipe ne comprend, et remboursez cette dette un court quiz à la fois.**

[![PyPI](https://img.shields.io/pypi/v/grokmap-mcp?label=pypi&color=blue)](https://pypi.org/project/grokmap-mcp/)
[![VS Code](https://vsmarketplacebadges.dev/version-short/aadithya-kl.grokmap.svg?label=VS%20Code&color=0098FF)](https://marketplace.visualstudio.com/items?itemName=aadithya-kl.grokmap)
[![MCP Registry](https://img.shields.io/badge/MCP_Registry-io.github.Aadithya--kl%2Fgrokmap-6e56cf)](https://registry.modelcontextprotocol.io/v0/servers?search=io.github.Aadithya-kl/grokmap)
![python](https://img.shields.io/badge/python-3.11%2B-blue)
![license](https://img.shields.io/badge/license-MIT-lightgrey)

[English](../../README.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Español](README.es.md) · [Português (Brasil)](README.pt-BR.md) · [Deutsch](README.de.md) · **Français** · [Русский](README.ru.md) · [हिन्दी](README.hi.md) · [தமிழ்](README.ta.md)

<img src="../demo.gif" alt="Grok-map" width="900">

</div>

> Ceci est une traduction du README anglais. La référence complète des commandes, de la CI et de la configuration se trouve dans le [README anglais](../../README.md). Une erreur de traduction ? [Proposez une correction](https://github.com/Aadithya-kl/grokmap/blob/main/CONTRIBUTING.md#translations).

---

Les agents de code écrivent désormais une grande partie du code que nous livrons. Les tests passent, le diff a l’air propre, il est mergé. Un mois plus tard, quelque chose casse à 2 h du matin, et personne dans l’équipe ne sait expliquer comment fonctionne ce module.

Cet écart a un nom : la **dette de compréhension**, la différence entre la quantité de code dans votre système et la part que quelqu’un comprend réellement. Elle n’apparaît ni dans les linters, ni dans la couverture de tests, ni dans les tableaux de bord de revue de code.

**Grok-map la mesure.** Il remonte chaque ligne de votre dépôt jusqu’au commit qui l’a écrite, reconnaît les commits faits par des agents d’IA (Claude Code, Copilot, Cursor, Codex, Aider, Devin, Gemini…) et les confronte à un registre partagé de qui a *montré* qu’il comprend ce code. Puis il vous en dessine la carte.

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

## Comment la rembourser : votre agent vous interroge

Grok-map fournit une **skill pour agents**. Quand votre agent de code a écrit quelque chose de conséquent, il propose un quiz de deux minutes portant exactement sur les lignes que vous n’avez pas encore montré comprendre, vous note honnêtement et enregistre le résultat :

```text
vous   > oui, interroge-moi avant le commit
agent  > (lance : grokmap quiz --uncommitted)
         Q1 sur 3. Une demande de paiement expire alors que le prestataire a déjà prélevé l’argent.
         Qu’est-ce qui empêche la nouvelle tentative de débiter le client deux fois ?
vous   > la clé d’idempotence : c’est un hash de l’id de commande et du montant, donc la nouvelle tentative la réutilise
agent  > Juste (1/1). Le prestataire voit la même Idempotency-Key et renvoie le premier paiement.
         Q2 sur 3. Une carte est refusée avec un HTTP 402. Combien de fois appelons-nous l’API, et pourquoi ?
vous   > trois fois ? à cause du décorateur de retry
agent  > Pas tout à fait (0/1). Les erreurs 4xx sont levées avec retryable=False et le décorateur
         les relance aussitôt : un seul appel. Seules les erreurs 5xx et réseau sont retentées.
         …
agent  > Score 0.67. Enregistré (grokmap mark … --score 0.67 --method quiz).
```

La compréhension est suivie **ligne par ligne**. Si l’agent réécrit plus tard une ligne sur laquelle vous avez été interrogé, elle redevient du code nouveau, pas encore compris. Une compréhension de plus de 180 jours apparaît comme *qui s’estompe*.

## Installation

```bash
pipx install grokmap        # pip install grokmap
uvx grokmap status          # no install
```

Python 3.11+ et git. Aucune autre dépendance, aucun appel réseau : rien ne quitte votre machine.

### Ajouter la skill à votre agent de code

**Claude Code :**

```text
/plugin install grokmap --marketplace Aadithya-kl/grokmap
```

(ou `/plugin marketplace add Aadithya-kl/grokmap`, puis `/plugin install grokmap@grokmap`). Le plugin lance le serveur MCP avec `uvx` : il faut donc [uv](https://docs.astral.sh/uv/).

**Tout agent qui lit les fichiers `SKILL.md`** (Codex, Cursor, Gemini CLI, OpenCode…) :

```bash
npx skills add Aadithya-kl/grokmap
```

Il suffit ensuite de dire **« interroge-moi sur le module de paiement »**, ou de laisser l’agent le proposer après une modification.

### Serveur MCP : l’agent vérifie avant de modifier

La skill apprend à l’agent à vous interroger. Le serveur MCP va plus loin : avant de modifier du code, l’agent peut demander **« quelqu’un dans cette équipe comprend-il vraiment ce code ? »** et redoubler de prudence si la réponse est non.

```json
{
  "mcpServers": {
    "grokmap": { "command": "uvx", "args": ["grokmap-mcp"] }
  }
}
```

[![Install in VS Code](https://img.shields.io/badge/VS_Code-Install_grokmap-0098FF?logo=visualstudiocode&logoColor=white)](https://insiders.vscode.dev/redirect/mcp/install?name=grokmap&config=%7B%22command%22%3A%22uvx%22%2C%22args%22%3A%5B%22grokmap-mcp%22%5D%7D)
[![Add to Cursor](https://cursor.com/deeplink/mcp-install-dark.svg)](https://cursor.com/en/install-mcp?name=grokmap&config=eyJjb21tYW5kIjogInV2eCIsICJhcmdzIjogWyJncm9rbWFwLW1jcCJdfQ==)

Ce bloc fonctionne dans Claude Desktop, Cursor (`.cursor/mcp.json`), Windsurf et la plupart des autres clients. Sinon :

```bash
claude mcp add grokmap -- uvx grokmap-mcp      # Claude Code
codex mcp add grokmap -- uvx grokmap-mcp       # Codex CLI
code --add-mcp '{"name":"grokmap","command":"uvx","args":["grokmap-mcp"]}'   # VS Code
```

| Outil | Ce que l’agent obtient |
|---|---|
| `comprehension_risk` | Pour les fichiers qu’il va modifier : un niveau de risque de *none* à *very high*, qui les comprend et quoi faire (expliquer la modification, garder un petit diff, proposer un quiz). |
| `repo_status` | La dette, la part écrite par l’IA et les fichiers les plus risqués. |
| `who_understands` | Qui a montré qu’il comprend un fichier ou un dossier, pour savoir à qui s’adresser. |
| `quiz_brief` | Les lignes exactes que vous n’avez pas encore montré comprendre, avec les règles de notation. |
| `record_understanding` | Enregistre un quiz, une explication, une relecture ou une session en binôme dans le registre partagé. Le seul outil qui écrit. |
| `pr_comprehension` | Les lignes écrites par l’IA qu’ajoute une branche, et combien sont comprises. |
| `ai_trend` | La part du code ajouté chaque semaine ou chaque mois écrite par chaque agent. |

Tout tourne en local sur votre historique git : aucun appel réseau, aucune clé d’API.

### Extension VS Code : tableau de bord, quiz et couleurs dans la marge

L’[extension Grok-map](https://marketplace.visualstudio.com/items?itemName=aadithya-kl.grokmap) ajoute un **panneau Grok-map** à la barre latérale, qui peut aussi s’ouvrir dans un onglet de l’éditeur :

- **Dépôts :** choisissez n’importe quel dépôt sans l’ouvrir comme dossier.
- **Tableau de bord :** la part du code écrit par l’IA que quelqu’un comprend, et les fichiers à traiter.
- **Quiz :** faites-les sur place. Les questions sont rédigées et corrigées par le modèle d’IA que vous avez déjà dans VS Code (comme Copilot), et le résultat va directement dans le registre.
- **Cette branche :** les lignes écrites par l’IA qu’ajoute votre branche et que vous n’avez pas vérifiées, avec **Quiz avant de pousser**.
- **Progression et chemins critiques :** ce que vous et l’équipe avez vérifié cette semaine, l’évolution du pourcentage compris, et les dossiers critiques, affichés et interrogés en premier.
- **Langue :** le panneau suit la langue de VS Code, modifiable dans les réglages. Les questions du quiz arrivent aussi dans votre langue.

![Grok-map VS Code](../vscode-panel.png)

Dans la marge de l’éditeur, chaque ligne écrite par l’IA est colorée : **rouge** quand personne ne l’a vérifiée, **orange** quand elle a seulement été survolée, **jaune** quand la compréhension s’estompe, **vert** quand quelqu’un a montré qu’il la comprend. Survolez un bloc pour voir quel agent l’a écrit, dans quel commit, et qui le comprend.

Cherchez **Grok-map** dans la vue Extensions et cliquez sur Installer, ou lancez `code --install-extension aadithya-kl.grokmap`.

## Démarrage rapide

```bash
cd your-repo
grokmap init              # .grokmap.toml + ledger
grokmap status
grokmap report --open     # HTML heatmap
grokmap quiz src/payments/client.py
```

Committez `.grokmap/ledger.jsonl` pour que toute l’équipe partage une seule carte. Le fichier contient un objet JSON par ligne avec une règle git `merge=union`, donc les merges ne créent pas de conflits.

## Comment ça marche

1. **Attribution.** Pour chaque fichier texte suivi, `git blame -w` associe chaque ligne de `HEAD` au commit qui l’a modifiée en dernier. Les lignes vides et les accolades seules sont ignorées.
2. **Détection de l’IA.** Un commit ne compte comme écrit par l’IA que s’il porte des traces laissées par les outils eux-mêmes : par exemple `Co-Authored-By: Claude`, l’agent de code Copilot comme auteur, `cursoragent@cursor.com` ou `(aider)`. Vous pouvez ajouter vos propres règles dans `.grokmap.toml`. Les squash merges conservent les trailers de co-auteur, la détection survit donc au flux GitHub habituel.
3. **Compréhension.** Chaque entrée du registre stocke de courts hashs des lignes interrogées. Une ligne est *comprise* quand quelqu’un a réussi un quiz sur son contenu actuel, *survolée* après un score faible ou une relecture, et *s’estompe* quand la réussite date de plus de `decay_days`.
4. **Dette** = lignes IA non lues + ½ × (lignes IA survolées + qui s’estompent), divisé par l’ensemble des lignes significatives.

## FAQ

**Est-ce de la surveillance ?** Non. Grok-map mesure le *code*, pas les personnes. Personne n’est interrogé sans le demander, le registre ne contient que ce que chacun a choisi d’enregistrer, et le chiffre principal porte sur la base de code. Si votre équipe s’en servirait pour classer les gens, ne l’adoptez pas.

**Et le code IA collé depuis une fenêtre de chat ?** Grok-map ne peut pas le voir, il compte donc comme écrit par une personne. La détection est volontairement prudente : elle ne signale que les commits avec de vraies preuves et ne devine jamais d’après le style du code. Ajouter un trailer `AI-Assisted:` (ou votre propre motif) règle la question pour la suite.

**Le quiz envoie-t-il mon code quelque part ?** Grok-map ne fait aucun appel réseau. Votre agent de code lit les consignes du quiz comme n’importe quel autre fichier sur lequel il travaille déjà.

## Pour aller plus loin

La liste des commandes, l’usage en CI et dans les commentaires de PR, les options de configuration et la contribution sont décrits dans le [README anglais](../../README.md). Licence : MIT.
