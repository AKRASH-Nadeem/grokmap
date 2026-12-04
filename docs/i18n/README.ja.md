<div align="center">

<img src="../logo.svg" alt="Grok-map" width="112">

# Grok-map

**チームの誰も理解していない AI が書いたコードを見つけ、短いクイズを一つずつ受けて返済していきましょう。**

[![PyPI](https://img.shields.io/pypi/v/grokmap-mcp?label=pypi&color=blue)](https://pypi.org/project/grokmap-mcp/)
[![VS Code](https://vsmarketplacebadges.dev/version-short/aadithya-kl.grokmap.svg?label=VS%20Code&color=0098FF)](https://marketplace.visualstudio.com/items?itemName=aadithya-kl.grokmap)
[![MCP Registry](https://img.shields.io/badge/MCP_Registry-io.github.Aadithya--kl%2Fgrokmap-6e56cf)](https://registry.modelcontextprotocol.io/v0/servers?search=io.github.Aadithya-kl/grokmap)
![python](https://img.shields.io/badge/python-3.11%2B-blue)
![license](https://img.shields.io/badge/license-MIT-lightgrey)

[English](../../README.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · **日本語** · [한국어](README.ko.md) · [Español](README.es.md) · [Português (Brasil)](README.pt-BR.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Русский](README.ru.md) · [हिन्दी](README.hi.md) · [தமிழ்](README.ta.md)

<img src="../demo.gif" alt="Grok-map" width="900">

</div>

> これは英語版 README の翻訳です。コマンド、CI、設定の完全なリファレンスは[英語版 README](../../README.md)をご覧ください。翻訳の誤りを見つけたら、ぜひ[修正をお送りください](https://github.com/Aadithya-kl/grokmap/blob/main/CONTRIBUTING.md#translations)。

---

いまや、私たちが出荷するコードのかなりの部分をコーディングエージェントが書いています。テストは通り、diff もきれいなのでマージされる。ところが 1 か月後の深夜 2 時に障害が起きると、そのモジュールの仕組みをチームの誰も説明できません。

このギャップには名前があります。**理解負債**（comprehension debt）、つまりシステムにあるコードの量と、実際に誰かが理解しているコードの量の差です。linter にもカバレッジにもコードレビューのダッシュボードにも現れません。

**Grok-map はそれを測ります。** リポジトリのすべての行を、それを書いたコミットまでたどり、AI エージェントによるコミット（Claude Code、Copilot、Cursor、Codex、Aider、Devin、Gemini など）を見分け、そのコードを理解していると*示した*のは誰かを記録した共有台帳と照合します。そして地図を描きます。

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

## 返済のしかた：エージェントがあなたにクイズを出す

Grok-map には**エージェントスキル**が付いています。コーディングエージェントがまとまった量のコードを書いたあと、あなたがまだ理解を示していない行だけを対象に 2 分のクイズを出し、正直に採点して結果を記録します。

```text
あなた     > うん、コミット前にクイズして
エージェント > （実行: grokmap quiz --uncommitted）
             Q1/3。決済事業者がすでに引き落とした後に、課金リクエストがタイムアウトしました。
             リトライで顧客に二重課金しないのはなぜですか？
あなた     > 冪等キーがあるから。注文 ID と金額のハッシュなので、リトライでも同じキーを使う
エージェント > 正解 (1/1)。事業者は同じ Idempotency-Key を見て、最初の課金を返します。
             Q2/3。カードが HTTP 402 で拒否されました。API は何回呼ばれますか？その理由は？
あなた     > 3 回？リトライのデコレーターがあるから
エージェント > 惜しい (0/1)。4xx エラーは retryable=False で送出され、デコレーターはすぐに
             再送出するので 1 回だけです。リトライされるのは 5xx とネットワークエラーだけです。
             …
エージェント > スコア 0.67。記録しました（grokmap mark … --score 0.67 --method quiz）。
```

理解は**行ごと**に追跡されます。あとでエージェントが、あなたがクイズを受けた行を書き換えると、その行は再び「まだ理解されていない新しいコード」として数えられます。180 日より古い理解は*薄れつつある*と表示されます。

## インストール

```bash
pipx install grokmap        # pip install grokmap
uvx grokmap status          # no install
```

必要なのは Python 3.11 以降と git だけです。ほかの依存関係はなく、ネットワーク通信もせず、何もあなたのマシンの外に出ません。

### コーディングエージェントにスキルを追加する

**Claude Code:**

```text
/plugin install grokmap --marketplace Aadithya-kl/grokmap
```

(または `/plugin marketplace add Aadithya-kl/grokmap` の後に `/plugin install grokmap@grokmap`)。プラグインは MCP サーバーを `uvx` で起動するため、[uv](https://docs.astral.sh/uv/) が必要です。

**`SKILL.md` を読むすべてのエージェント**（Codex、Cursor、Gemini CLI、OpenCode など）:

```bash
npx skills add Aadithya-kl/grokmap
```

あとは **「payments モジュールについてクイズして」** と言うか、変更が終わったときにエージェントから提案させるだけです。

### MCP サーバー：編集前にエージェントに確認させる

スキルはエージェントにクイズの出し方を教えます。MCP サーバーはさらに一歩進み、エージェントがコードを変更する前に **「このチームで、これを本当に理解している人はいる？」** と確認し、答えが「いいえ」なら慎重に振る舞えるようにします。

```json
{
  "mcpServers": {
    "grokmap": { "command": "uvx", "args": ["grokmap-mcp"] }
  }
}
```

[![Install in VS Code](https://img.shields.io/badge/VS_Code-Install_grokmap-0098FF?logo=visualstudiocode&logoColor=white)](https://insiders.vscode.dev/redirect/mcp/install?name=grokmap&config=%7B%22command%22%3A%22uvx%22%2C%22args%22%3A%5B%22grokmap-mcp%22%5D%7D)
[![Add to Cursor](https://cursor.com/deeplink/mcp-install-dark.svg)](https://cursor.com/en/install-mcp?name=grokmap&config=eyJjb21tYW5kIjogInV2eCIsICJhcmdzIjogWyJncm9rbWFwLW1jcCJdfQ==)

この設定は Claude Desktop、Cursor（`.cursor/mcp.json`）、Windsurf など多くのクライアントで動きます。それ以外では:

```bash
claude mcp add grokmap -- uvx grokmap-mcp      # Claude Code
codex mcp add grokmap -- uvx grokmap-mcp       # Codex CLI
code --add-mcp '{"name":"grokmap","command":"uvx","args":["grokmap-mcp"]}'   # VS Code
```

| ツール | エージェントが得られるもの |
|---|---|
| `comprehension_risk` | これから変更するファイルについて、*none* から *very high* までのリスク、理解している人、取るべき行動（変更の説明、diff を小さく保つ、クイズを提案）。 |
| `repo_status` | 負債、AI の割合、最もリスクの高いファイル。 |
| `who_understands` | ファイルやフォルダーを理解していると示した人。誰に聞けばよいかがわかります。 |
| `quiz_brief` | あなたがまだ理解を示していない行と、採点ルール。 |
| `record_understanding` | クイズ、説明、レビュー、ペア作業の結果を共有台帳に記録します。書き込みをする唯一のツールです。 |
| `pr_comprehension` | ブランチが追加する AI のコード行と、そのうち理解済みの数。 |
| `ai_trend` | 毎週・毎月追加されたコードのうち、各エージェントが書いた量。 |

すべて git の履歴をもとにローカルで動きます。ネットワーク通信も API キーも不要です。

### VS Code 拡張機能：ダッシュボード、クイズ、余白の色付け

[Grok-map 拡張機能](https://marketplace.visualstudio.com/items?itemName=aadithya-kl.grokmap)は、サイドバーに **Grok-map パネル**を追加します。エディターのタブでも開けます。

- **リポジトリ:** フォルダーとして開かなくても、任意のリポジトリを選べます。
- **ダッシュボード:** AI が書いたコードのうち誰かが理解している割合と、対応が必要なファイル。
- **クイズ:** その場で受けられます。質問は VS Code にある AI モデル（Copilot など）が作成・採点し、結果はそのまま台帳に入ります。
- **このブランチ:** ブランチが追加した、まだ確認していない AI の行と、**プッシュ前にクイズ**。
- **進捗とクリティカルパス:** 今週あなたとチームが確認した量、理解済み割合の推移、先頭に表示され優先的にクイズされる重要なフォルダー。
- **言語:** パネルは VS Code の表示言語に従い、設定で変更もできます。クイズの質問もあなたの言語で出題されます。

![Grok-map VS Code](../vscode-panel.png)

エディターの余白では、AI が書いたすべての行に色が付きます。**赤**は誰も確認していない、**オレンジ**は流し読みのみ、**黄**は理解が薄れつつある、**緑**は誰かが理解を示した行です。ブロックにカーソルを合わせると、どのエージェントがどのコミットで書いたか、誰が理解しているかがわかります。

拡張機能ビューで **Grok-map** を検索してインストールするか、`code --install-extension aadithya-kl.grokmap` を実行してください。

## クイックスタート

```bash
cd your-repo
grokmap init              # .grokmap.toml + ledger
grokmap status
grokmap report --open     # HTML heatmap
grokmap quiz src/payments/client.py
```

`.grokmap/ledger.jsonl` をコミットすれば、チーム全員が同じ地図を共有できます。1 行に 1 つの JSON オブジェクトで、`merge=union` の git ルールがあるので、マージで衝突しません。

## しくみ

1. **帰属。** 追跡されているテキストファイルごとに、`git blame -w` で `HEAD` の各行を、それを最後に変更したコミットに対応付けます。空行や括弧だけの行は無視します。
2. **AI の検出。** コミットが AI 作成とみなされるのは、ツール自身が残す証拠があるときだけです。たとえば `Co-Authored-By: Claude`、作成者としての Copilot コーディングエージェント、`cursoragent@cursor.com`、`(aider)` など。`.grokmap.toml` で独自のルールも追加できます。スカッシュマージでも共同作成者のトレーラーは残るので、一般的な GitHub のワークフローでも検出できます。
3. **理解。** 台帳の各レコードには、クイズの対象になった行の短いハッシュが保存されます。現在の内容でクイズに合格していれば*理解済み*、低いスコアやレビューだけなら*流し読み*、合格が `decay_days` より古ければ*薄れつつある*になります。
4. **負債** ＝ 未確認の AI 行 ＋ ½ ×（流し読み ＋ 薄れつつある AI 行）を、意味のあるすべての行で割ったもの。

## よくある質問

**これは監視ですか？** いいえ。Grok-map が測るのは*コード*であって、人ではありません。本人が望まない限り誰もクイズを受けませんし、台帳には本人が記録を選んだものしか入りません。主な数値はコードベースについてのものです。チームが人をランク付けするために使うなら、導入しないでください。

**チャット画面から貼り付けた AI のコードは？** Grok-map には見えないので、人が書いたものとして数えます。検出は意図的に保守的で、実際の証拠があるコミットだけを対象にし、コードのスタイルから推測することはありません。`AI-Assisted:` トレーラー（または独自のパターン）を付ければ、今後は検出されます。

**クイズで私のコードがどこかに送られますか？** Grok-map 自体はネットワーク通信を一切行いません。コーディングエージェントは、ふだん扱っているほかのファイルと同じようにクイズの指示を読むだけです。

## さらに詳しく

コマンド一覧、CI と PR コメントでの使い方、設定項目、コントリビューションについては[英語版 README](../../README.md)をご覧ください。ライセンス: MIT。
