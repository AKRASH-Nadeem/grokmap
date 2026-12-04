<div align="center">

<img src="../logo.svg" alt="Grok-map" width="112">

# Grok-map

**找出团队里没有人真正理解的 AI 编写代码，并用一次次简短的测验把这笔债还上。**

[![PyPI](https://img.shields.io/pypi/v/grokmap-mcp?label=pypi&color=blue)](https://pypi.org/project/grokmap-mcp/)
[![VS Code](https://vsmarketplacebadges.dev/version-short/aadithya-kl.grokmap.svg?label=VS%20Code&color=0098FF)](https://marketplace.visualstudio.com/items?itemName=aadithya-kl.grokmap)
[![MCP Registry](https://img.shields.io/badge/MCP_Registry-io.github.Aadithya--kl%2Fgrokmap-6e56cf)](https://registry.modelcontextprotocol.io/v0/servers?search=io.github.Aadithya-kl/grokmap)
![python](https://img.shields.io/badge/python-3.11%2B-blue)
![license](https://img.shields.io/badge/license-MIT-lightgrey)

[English](../../README.md) · **简体中文** · [繁體中文](README.zh-TW.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Español](README.es.md) · [Português (Brasil)](README.pt-BR.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Русский](README.ru.md) · [हिन्दी](README.hi.md) · [தமிழ்](README.ta.md)

<img src="../demo.gif" alt="Grok-map" width="900">

</div>

> 这是英文 README 的翻译。命令、CI 和配置的完整参考请见 [英文 README](../../README.md)。翻译有误？欢迎[提交修改](https://github.com/Aadithya-kl/grokmap/blob/main/CONTRIBUTING.md#translations)。

---

如今，我们发布的代码有很大一部分是编码智能体写的。测试通过了，diff 看起来很干净，于是合并了。一个月后，凌晨两点出了故障，团队里却没有人能解释那个模块是怎么工作的。

这个差距有一个名字：**理解债务**（comprehension debt），即系统中的代码量与真正有人理解的代码量之间的差额。它不会出现在 linter、覆盖率或代码审查面板里。

**Grok-map 来衡量它。** 它把仓库中的每一行追溯到写下它的那次提交，识别由 AI 智能体完成的提交（Claude Code、Copilot、Cursor、Codex、Aider、Devin、Gemini……），再与一份共享台账核对：谁已经*证明*自己理解了这段代码。然后为你画出一张地图。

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

## 如何偿还：让你的智能体来测验你

Grok-map 附带一个**智能体技能**（skill）。当编码智能体写完一段较大的代码后，它会针对你尚未证明理解的那些行，提供一个两分钟的测验，如实评分并记录结果：

```text
你     > 好，提交之前先测验我
智能体 > （运行：grokmap quiz --uncommitted）
         第 1/3 题。支付服务商已经扣款后，扣款请求超时了。
         是什么阻止了重试再向客户扣一次款？
你     > 幂等键——它是订单号和金额的哈希，所以重试会复用它
智能体 > 正确 (1/1)。服务商看到相同的 Idempotency-Key，会返回第一次的扣款结果。
         第 2/3 题。银行卡以 HTTP 402 被拒。我们会调用 API 几次，为什么？
你     > 三次？因为有重试装饰器
智能体 > 不太对 (0/1)。4xx 错误带有 retryable=False，装饰器会立即重新抛出，
         所以只调用一次。只有 5xx 和网络错误才会重试。
         ……
智能体 > 得分 0.67。已记录（grokmap mark … --score 0.67 --method quiz）。
```

理解是**按行**跟踪的。如果智能体之后改写了你被测验过的某一行，那一行就重新算作尚未理解的新代码。超过 180 天的理解会显示为*正在淡忘*。

## 安装

```bash
pipx install grokmap        # pip install grokmap
uvx grokmap status          # no install
```

需要 Python 3.11+ 和 git。没有其他依赖，不发起网络请求，任何数据都不会离开你的电脑。

### 把技能添加到你的编码智能体

**Claude Code：**

```text
/plugin install grokmap --marketplace Aadithya-kl/grokmap
```

(或先运行 `/plugin marketplace add Aadithya-kl/grokmap`,再运行 `/plugin install grokmap@grokmap`)。插件用 `uvx` 启动 MCP 服务器,因此需要 [uv](https://docs.astral.sh/uv/)。

**任何读取 `SKILL.md` 的智能体**（Codex、Cursor、Gemini CLI、OpenCode……）：

```bash
npx skills add Aadithya-kl/grokmap
```

然后只要说 **“就 payments 模块测验我”**，或者让智能体在完成修改后主动提出。

### MCP 服务器：让智能体在修改前先检查

技能教智能体测验你。MCP 服务器更进一步：在智能体修改代码之前，它可以问一句 **“团队里有人真正理解这段代码吗？”**，答案是否定时就更加谨慎。

```json
{
  "mcpServers": {
    "grokmap": { "command": "uvx", "args": ["grokmap-mcp"] }
  }
}
```

[![Install in VS Code](https://img.shields.io/badge/VS_Code-Install_grokmap-0098FF?logo=visualstudiocode&logoColor=white)](https://insiders.vscode.dev/redirect/mcp/install?name=grokmap&config=%7B%22command%22%3A%22uvx%22%2C%22args%22%3A%5B%22grokmap-mcp%22%5D%7D)
[![Add to Cursor](https://cursor.com/deeplink/mcp-install-dark.svg)](https://cursor.com/en/install-mcp?name=grokmap&config=eyJjb21tYW5kIjogInV2eCIsICJhcmdzIjogWyJncm9rbWFwLW1jcCJdfQ==)

这段配置适用于 Claude Desktop、Cursor（`.cursor/mcp.json`）、Windsurf 和大多数其他客户端。其他情况：

```bash
claude mcp add grokmap -- uvx grokmap-mcp      # Claude Code
codex mcp add grokmap -- uvx grokmap-mcp       # Codex CLI
code --add-mcp '{"name":"grokmap","command":"uvx","args":["grokmap-mcp"]}'   # VS Code
```

| 工具 | 智能体得到什么 |
|---|---|
| `comprehension_risk` | 针对即将修改的文件：从 *none* 到 *very high* 的风险等级、谁理解它们、以及应该怎么做（解释修改、保持 diff 小、提供测验）。 |
| `repo_status` | 债务、AI 占比和风险最高的文件。 |
| `who_understands` | 谁证明过自己理解某个文件或文件夹，从而知道该去问谁。 |
| `quiz_brief` | 你尚未证明理解的具体代码行，以及评分规则。 |
| `record_understanding` | 把测验、解释、审阅或结对的结果记录到共享台账。唯一会写入的工具。 |
| `pr_comprehension` | 一个分支新增的 AI 代码行，以及其中有多少已被理解。 |
| `ai_trend` | 每周或每月新增的代码中，各个智能体写了多少。 |

所有工具都在本地基于你的 git 历史运行：不联网，不需要 API 密钥。

### VS Code 扩展：仪表盘、测验和边栏着色

[Grok-map 扩展](https://marketplace.visualstudio.com/items?itemName=aadithya-kl.grokmap)会在侧边栏添加一个 **Grok-map 面板**，也可以在编辑器标签页中打开：

- **仓库：** 选择任意仓库，无需把它作为文件夹打开。
- **仪表盘：** AI 编写的代码中有多少被人理解，以及需要关注的文件。
- **测验：** 直接在面板里进行。题目由你在 VS Code 中已有的 AI 模型（例如 Copilot）编写和评分，结果直接写入台账。
- **此分支：** 你的分支新增、而你还没检查过的 AI 代码行，以及 **推送前先测验我**。
- **进度和关键路径：** 你和团队本周检查了多少、已理解比例的趋势，以及优先列出、优先测验的关键文件夹。
- **语言：** 面板跟随 VS Code 的显示语言，也可以在设置中选择。测验题目也会用你的语言出题。

![Grok-map VS Code](../vscode-panel.png)

在编辑器边栏中，每一行 AI 代码都会着色：**红色**表示无人检查，**橙色**表示只是粗读过，**黄色**表示理解正在淡忘，**绿色**表示有人证明过自己理解。悬停可以看到是哪个智能体在哪次提交中写的，以及谁理解它。

在扩展视图中搜索 **Grok-map** 并点击安装，或运行 `code --install-extension aadithya-kl.grokmap`。

## 快速开始

```bash
cd your-repo
grokmap init              # .grokmap.toml + ledger
grokmap status
grokmap report --open     # HTML heatmap
grokmap quiz src/payments/client.py
```

提交 `.grokmap/ledger.jsonl`，整个团队就共享同一张地图。它每行一个 JSON 对象，并带有 `merge=union` 的 git 规则，所以合并不会冲突。

## 工作原理

1. **归属。** 对每个被跟踪的文本文件，`git blame -w` 把 `HEAD` 上的每一行对应到最后修改它的提交。空行和单独的括号会被忽略。
2. **AI 识别。** 只有当提交带有工具本身留下的证据时，才算作 AI 编写：例如 `Co-Authored-By: Claude`、Copilot 编码智能体作为作者、`cursoragent@cursor.com`、`(aider)` 等。也可以在 `.grokmap.toml` 中添加你自己的规则。Squash 合并会保留共同作者尾注，所以识别在常见的 GitHub 流程中依然有效。
3. **理解。** 每条台账记录保存被测验代码行的短哈希。有人在某行当前内容上通过测验，它就是*已理解*；低分或仅审阅算*粗读*；通过时间早于 `decay_days` 则是*正在淡忘*。
4. **债务** = 未读 AI 行 + ½ ×（粗读 + 正在淡忘的 AI 行），再除以所有有意义的行。

## 常见问题

**这是监控吗？** 不是。Grok-map 衡量的是*代码*，不是人。除非本人要求，否则没有人会被测验；台账只保存人们自己选择记录的内容；核心数字关于代码库。如果你的团队会用它给人排名，请不要采用。

**从聊天窗口粘贴的 AI 代码怎么办？** Grok-map 看不到，因此算作人工编写。识别刻意保持保守：只标记有真实证据的提交，从不根据代码风格猜测。加上 `AI-Assisted:` 尾注（或你自己的规则）就能解决。

**测验会把我的代码发到别处吗？** Grok-map 本身不发起任何网络请求。你的编码智能体读取测验说明，就像读取它已经在处理的其他文件一样。

## 更多内容

命令列表、在 CI 和 PR 评论中使用、配置选项和贡献指南，请见 [英文 README](../../README.md)。许可证：MIT。
