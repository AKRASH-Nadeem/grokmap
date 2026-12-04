<div align="center">

<img src="../logo.svg" alt="Grok-map" width="112">

# Grok-map

**找出團隊裡沒有人真正理解的 AI 編寫程式碼，並用一次次簡短的測驗把這筆債還上。**

[![PyPI](https://img.shields.io/pypi/v/grokmap-mcp?label=pypi&color=blue)](https://pypi.org/project/grokmap-mcp/)
[![VS Code](https://vsmarketplacebadges.dev/version-short/aadithya-kl.grokmap.svg?label=VS%20Code&color=0098FF)](https://marketplace.visualstudio.com/items?itemName=aadithya-kl.grokmap)
[![MCP Registry](https://img.shields.io/badge/MCP_Registry-io.github.Aadithya--kl%2Fgrokmap-6e56cf)](https://registry.modelcontextprotocol.io/v0/servers?search=io.github.Aadithya-kl/grokmap)
![python](https://img.shields.io/badge/python-3.11%2B-blue)
![license](https://img.shields.io/badge/license-MIT-lightgrey)

[English](../../README.md) · [简体中文](README.zh-CN.md) · **繁體中文** · [日本語](README.ja.md) · [한국어](README.ko.md) · [Español](README.es.md) · [Português (Brasil)](README.pt-BR.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Русский](README.ru.md) · [हिन्दी](README.hi.md) · [தமிழ்](README.ta.md)

<img src="../demo.gif" alt="Grok-map" width="900">

</div>

> 這是英文 README 的翻譯。命令、CI 和配置的完整參考請見 [英文 README](../../README.md)。翻譯有誤？歡迎[提交修改](https://github.com/Aadithya-kl/grokmap/blob/main/CONTRIBUTING.md#translations)。

---

如今，我們發布的程式碼有很大一部分是程式設計代理寫的。測試通過了，diff 看起來很乾淨，於是合併了。一個月後，凌晨兩點出了故障，團隊裡卻沒有人能解釋那個模組是怎麼工作的。

這個差距有一個名字：**理解債務**（comprehension debt），即系統中的程式碼量與真正有人理解的程式碼量之間的差額。它不會出現在 linter、覆蓋率或程式碼審查面板裡。

**Grok-map 來衡量它。** 它把存放庫中的每一行追溯到寫下它的那次提交，識別由 AI 代理完成的提交（Claude Code、Copilot、Cursor、Codex、Aider、Devin、Gemini……），再與一份共享帳本核對：誰已經*證明*自己理解了這段程式碼。然後為你畫出一張地圖。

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

## 如何償還：讓你的代理來測驗你

Grok-map 附帶一個**代理技能**（skill）。當程式設計代理寫完一段較大的程式碼後，它會針對你尚未證明理解的那些行，提供一個兩分鐘的測驗，如實評分並記錄結果：

```text
你     > 好，提交之前先測驗我
代理 > （執行：grokmap quiz --uncommitted）
         第 1/3 題。支付服務商已經扣款後，扣款請求超時了。
         是什麼阻止了重試再向客戶扣一次款？
你     > 冪等鍵——它是訂單號和金額的雜湊，所以重試會複用它
代理 > 正確 (1/1)。服務商看到相同的 Idempotency-Key，會返回第一次的扣款結果。
         第 2/3 題。銀行卡以 HTTP 402 被拒。我們會呼叫 API 幾次，為什麼？
你     > 三次？因為有重試裝飾器
代理 > 不太對 (0/1)。4xx 錯誤帶有 retryable=False，裝飾器會立即重新丟擲，
         所以只呼叫一次。只有 5xx 和網路錯誤才會重試。
         ……
代理 > 得分 0.67。已記錄（grokmap mark … --score 0.67 --method quiz）。
```

理解是**按行**追蹤的。如果代理之後改寫了你被測驗過的某一行，那一行就重新算作尚未理解的新程式碼。超過 180 天的理解會顯示為*正在淡忘*。

## 安裝

```bash
pipx install grokmap        # pip install grokmap
uvx grokmap status          # no install
```

需要 Python 3.11+ 和 git。沒有其他依賴，不發起網路請求，任何資料都不會離開你的電腦。

### 把技能新增到你的程式設計代理

**Claude Code：**

```text
/plugin install grokmap --marketplace Aadithya-kl/grokmap
```

(或先執行 `/plugin marketplace add Aadithya-kl/grokmap`,再執行 `/plugin install grokmap@grokmap`)。外掛用 `uvx` 啟動 MCP 伺服器,因此需要 [uv](https://docs.astral.sh/uv/)。

**任何讀取 `SKILL.md` 的代理**（Codex、Cursor、Gemini CLI、OpenCode……）：

```bash
npx skills add Aadithya-kl/grokmap
```

然後只要說 **「就 payments 模組測驗我」**，或者讓代理在完成修改後主動提出。

### MCP 伺服器：讓代理在修改前先檢查

技能教代理測驗你。MCP 伺服器更進一步：在代理修改程式碼之前，它可以問一句 **「團隊裡有人真正理解這段程式碼嗎？」**，答案是否定時就更加謹慎。

```json
{
  "mcpServers": {
    "grokmap": { "command": "uvx", "args": ["grokmap-mcp"] }
  }
}
```

[![Install in VS Code](https://img.shields.io/badge/VS_Code-Install_grokmap-0098FF?logo=visualstudiocode&logoColor=white)](https://insiders.vscode.dev/redirect/mcp/install?name=grokmap&config=%7B%22command%22%3A%22uvx%22%2C%22args%22%3A%5B%22grokmap-mcp%22%5D%7D)
[![Add to Cursor](https://cursor.com/deeplink/mcp-install-dark.svg)](https://cursor.com/en/install-mcp?name=grokmap&config=eyJjb21tYW5kIjogInV2eCIsICJhcmdzIjogWyJncm9rbWFwLW1jcCJdfQ==)

這段配置適用於 Claude Desktop、Cursor（`.cursor/mcp.json`）、Windsurf 和大多數其他客戶端。其他情況：

```bash
claude mcp add grokmap -- uvx grokmap-mcp      # Claude Code
codex mcp add grokmap -- uvx grokmap-mcp       # Codex CLI
code --add-mcp '{"name":"grokmap","command":"uvx","args":["grokmap-mcp"]}'   # VS Code
```

| 工具 | 代理得到什麼 |
|---|---|
| `comprehension_risk` | 針對即將修改的檔案：從 *none* 到 *very high* 的風險等級、誰理解它們、以及應該怎麼做（解釋修改、保持 diff 小、提供測驗）。 |
| `repo_status` | 債務、AI 佔比和風險最高的檔案。 |
| `who_understands` | 誰證明過自己理解某個檔案或資料夾，從而知道該去問誰。 |
| `quiz_brief` | 你尚未證明理解的具體程式碼行，以及評分規則。 |
| `record_understanding` | 把測驗、解釋、審閱或結對的結果記錄到共享帳本。唯一會寫入的工具。 |
| `pr_comprehension` | 一個分支新增的 AI 程式碼行，以及其中有多少已被理解。 |
| `ai_trend` | 每週或每月新增的程式碼中，各個代理寫了多少。 |

所有工具都在本地基於你的 git 歷史執行：不聯網，不需要 API 金鑰。

### VS Code 擴充套件：儀表盤、測驗和邊欄著色

[Grok-map 擴充套件](https://marketplace.visualstudio.com/items?itemName=aadithya-kl.grokmap)會在側邊欄新增一個 **Grok-map 面板**，也可以在編輯器標籤頁中開啟：

- **存放庫：** 選擇任意存放庫，無需把它作為資料夾開啟。
- **儀表盤：** AI 編寫的程式碼中有多少被人理解，以及需要關注的檔案。
- **測驗：** 直接在面板裡進行。題目由你在 VS Code 中已有的 AI 模型（例如 Copilot）編寫和評分，結果直接寫入帳本。
- **此分支：** 你的分支新增、而你還沒檢查過的 AI 程式碼行，以及 **推送前先測驗我**。
- **進度和關鍵路徑：** 你和團隊本週檢查了多少、已理解比例的趨勢，以及優先列出、優先測驗的關鍵資料夾。
- **語言：** 面板跟隨 VS Code 的顯示語言，也可以在設定中選擇。測驗題目也會用你的語言出題。

![Grok-map VS Code](../vscode-panel.png)

在編輯器邊欄中，每一行 AI 程式碼都會著色：**紅色**表示無人檢查，**橙色**表示只是粗讀過，**黃色**表示理解正在淡忘，**綠色**表示有人證明過自己理解。滑鼠停留可以看到是哪個代理在哪次提交中寫的，以及誰理解它。

在擴充套件檢視中搜尋 **Grok-map** 並點選安裝，或執行 `code --install-extension aadithya-kl.grokmap`。

## 快速開始

```bash
cd your-repo
grokmap init              # .grokmap.toml + ledger
grokmap status
grokmap report --open     # HTML heatmap
grokmap quiz src/payments/client.py
```

提交 `.grokmap/ledger.jsonl`，整個團隊就共享同一張地圖。它每行一個 JSON 物件，並帶有 `merge=union` 的 git 規則，所以合並不會衝突。

## 工作原理

1. **歸屬。** 對每個被追蹤的文字檔案，`git blame -w` 把 `HEAD` 上的每一行對應到最後修改它的提交。空行和單獨的括號會被忽略。
2. **AI 識別。** 只有當提交帶有工具本身留下的證據時，才算作 AI 編寫：例如 `Co-Authored-By: Claude`、Copilot 程式設計代理作為作者、`cursoragent@cursor.com`、`(aider)` 等。也可以在 `.grokmap.toml` 中新增你自己的規則。Squash 合併會保留共同作者結尾標記，所以識別在常見的 GitHub 流程中依然有效。
3. **理解。** 每條帳本記錄儲存被測驗程式碼行的短雜湊。有人在某行當前內容上通過測驗，它就是*已理解*；低分或僅審閱算*粗讀*；透過時間早於 `decay_days` 則是*正在淡忘*。
4. **債務** = 未讀 AI 行 + ½ ×（粗讀 + 正在淡忘的 AI 行），再除以所有有意義的行。

## 常見問題

**這是監控嗎？** 不是。Grok-map 衡量的是*程式碼*，不是人。除非本人要求，否則沒有人會被測驗；帳本只儲存人們自己選擇記錄的內容；核心數字關於程式碼庫。如果你的團隊會用它給人排名，請不要採用。

**從聊天視窗貼上的 AI 程式碼怎麼辦？** Grok-map 看不到，因此算作人工編寫。識別刻意保持保守：只標記有真實證據的提交，從不根據程式碼風格猜測。加上 `AI-Assisted:` 結尾標記（或你自己的規則）就能解決。

**測驗會把我的程式碼發到別處嗎？** Grok-map 本身不發起任何網路請求。你的程式設計代理讀取測驗說明，就像讀取它已經在處理的其他檔案一樣。

## 更多內容

命令列表、在 CI 和 PR 評論中使用、配置選項和貢獻指南，請見 [英文 README](../../README.md)。許可證：MIT。
