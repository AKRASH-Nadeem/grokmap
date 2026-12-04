<div align="center">

<img src="../logo.svg" alt="Grok-map" width="112">

# Grok-map

**팀에서 아무도 이해하지 못한 AI 작성 코드를 찾고, 짧은 퀴즈로 하나씩 갚아 나가세요.**

[![PyPI](https://img.shields.io/pypi/v/grokmap-mcp?label=pypi&color=blue)](https://pypi.org/project/grokmap-mcp/)
[![VS Code](https://vsmarketplacebadges.dev/version-short/aadithya-kl.grokmap.svg?label=VS%20Code&color=0098FF)](https://marketplace.visualstudio.com/items?itemName=aadithya-kl.grokmap)
[![MCP Registry](https://img.shields.io/badge/MCP_Registry-io.github.Aadithya--kl%2Fgrokmap-6e56cf)](https://registry.modelcontextprotocol.io/v0/servers?search=io.github.Aadithya-kl/grokmap)
![python](https://img.shields.io/badge/python-3.11%2B-blue)
![license](https://img.shields.io/badge/license-MIT-lightgrey)

[English](../../README.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [日本語](README.ja.md) · **한국어** · [Español](README.es.md) · [Português (Brasil)](README.pt-BR.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Русский](README.ru.md) · [हिन्दी](README.hi.md) · [தமிழ்](README.ta.md)

<img src="../demo.gif" alt="Grok-map" width="900">

</div>

> 영어 README의 번역입니다. 명령, CI, 설정에 대한 전체 참조는 [영어 README](../../README.md)를 보세요. 번역 오류를 발견하면 [수정을 보내 주세요](https://github.com/Aadithya-kl/grokmap/blob/main/CONTRIBUTING.md#translations).

---

이제 우리가 배포하는 코드의 상당 부분을 코딩 에이전트가 작성합니다. 테스트는 통과하고 diff도 깔끔해서 병합됩니다. 그리고 한 달 뒤 새벽 2시에 장애가 나면, 그 모듈이 어떻게 동작하는지 팀의 누구도 설명하지 못합니다.

이 간극에는 이름이 있습니다. **이해 부채**(comprehension debt), 즉 시스템에 있는 코드의 양과 실제로 누군가 이해하고 있는 코드의 양의 차이입니다. 린터나 커버리지, 코드 리뷰 대시보드에는 나타나지 않습니다.

**Grok-map이 이를 측정합니다.** 저장소의 모든 줄을 그 줄을 작성한 커밋까지 추적하고, AI 에이전트가 만든 커밋(Claude Code, Copilot, Cursor, Codex, Aider, Devin, Gemini 등)을 알아본 뒤, 누가 그 코드를 이해한다고 *보여 주었는지* 기록한 공유 장부와 대조합니다. 그리고 지도를 그려 줍니다.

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

## 갚는 방법: 에이전트가 퀴즈를 냅니다

Grok-map에는 **에이전트 스킬**이 들어 있습니다. 코딩 에이전트가 의미 있는 양의 코드를 작성하고 나면, 아직 이해를 보여 주지 않은 바로 그 줄들에 대해 2분짜리 퀴즈를 제안하고, 정직하게 채점하고, 결과를 기록합니다.

```text
나       > 응, 커밋하기 전에 퀴즈 내 줘
에이전트 > (실행: grokmap quiz --uncommitted)
           Q1/3. 결제사가 이미 돈을 가져간 뒤에 결제 요청이 타임아웃되었습니다.
           재시도가 고객에게 두 번 청구하지 않게 막는 것은 무엇인가요?
나       > 멱등성 키. 주문 ID와 금액의 해시라서 재시도해도 같은 키를 써
에이전트 > 정답 (1/1). 결제사는 같은 Idempotency-Key를 보고 첫 번째 결제를 돌려줍니다.
           Q2/3. 카드가 HTTP 402로 거절되었습니다. API를 몇 번 호출하고, 왜 그런가요?
나       > 세 번? 재시도 데코레이터 때문에
에이전트 > 아쉬워요 (0/1). 4xx 오류는 retryable=False로 발생하고 데코레이터가 곧바로
           다시 던지므로 한 번만 호출합니다. 재시도는 5xx와 네트워크 오류만 합니다.
           …
에이전트 > 점수 0.67. 기록했습니다 (grokmap mark … --score 0.67 --method quiz).
```

이해는 **줄 단위**로 추적됩니다. 나중에 에이전트가 퀴즈를 본 줄을 다시 쓰면, 그 줄은 다시 아직 이해되지 않은 새 코드로 계산됩니다. 180일이 지난 이해는 *희미해지는 중*으로 표시됩니다.

## 설치

```bash
pipx install grokmap        # pip install grokmap
uvx grokmap status          # no install
```

Python 3.11 이상과 git만 있으면 됩니다. 다른 의존성도, 네트워크 호출도 없고, 어떤 데이터도 내 컴퓨터 밖으로 나가지 않습니다.

### 코딩 에이전트에 스킬 추가하기

**Claude Code:**

```text
/plugin install grokmap --marketplace Aadithya-kl/grokmap
```

(또는 `/plugin marketplace add Aadithya-kl/grokmap` 후 `/plugin install grokmap@grokmap`). 플러그인은 `uvx`로 MCP 서버를 실행하므로 [uv](https://docs.astral.sh/uv/)가 필요합니다.

**`SKILL.md` 파일을 읽는 모든 에이전트** (Codex, Cursor, Gemini CLI, OpenCode 등):

```bash
npx skills add Aadithya-kl/grokmap
```

그런 다음 **"payments 모듈로 퀴즈 내 줘"**라고 말하거나, 변경을 마친 에이전트가 먼저 제안하게 두면 됩니다.

### MCP 서버: 수정하기 전에 에이전트가 확인하게 하기

스킬은 에이전트에게 퀴즈 내는 법을 가르칩니다. MCP 서버는 한 걸음 더 나아가, 에이전트가 코드를 바꾸기 전에 **"이 팀에서 이걸 정말 이해하는 사람이 있나?"**라고 물어보고, 답이 '아니요'면 더 조심하게 합니다.

```json
{
  "mcpServers": {
    "grokmap": { "command": "uvx", "args": ["grokmap-mcp"] }
  }
}
```

[![Install in VS Code](https://img.shields.io/badge/VS_Code-Install_grokmap-0098FF?logo=visualstudiocode&logoColor=white)](https://insiders.vscode.dev/redirect/mcp/install?name=grokmap&config=%7B%22command%22%3A%22uvx%22%2C%22args%22%3A%5B%22grokmap-mcp%22%5D%7D)
[![Add to Cursor](https://cursor.com/deeplink/mcp-install-dark.svg)](https://cursor.com/en/install-mcp?name=grokmap&config=eyJjb21tYW5kIjogInV2eCIsICJhcmdzIjogWyJncm9rbWFwLW1jcCJdfQ==)

이 설정은 Claude Desktop, Cursor(`.cursor/mcp.json`), Windsurf 등 대부분의 클라이언트에서 동작합니다. 그 밖에는:

```bash
claude mcp add grokmap -- uvx grokmap-mcp      # Claude Code
codex mcp add grokmap -- uvx grokmap-mcp       # Codex CLI
code --add-mcp '{"name":"grokmap","command":"uvx","args":["grokmap-mcp"]}'   # VS Code
```

| 도구 | 에이전트가 얻는 것 |
|---|---|
| `comprehension_risk` | 곧 바꿀 파일에 대해 *none*부터 *very high*까지의 위험도, 이해한 사람, 취할 행동(변경 설명, 작은 diff 유지, 퀴즈 제안). |
| `repo_status` | 부채, AI 비율, 가장 위험한 파일. |
| `who_understands` | 파일이나 폴더를 이해한다고 보여 준 사람. 누구에게 물어야 할지 알 수 있습니다. |
| `quiz_brief` | 아직 이해를 보여 주지 않은 정확한 줄과 채점 규칙. |
| `record_understanding` | 퀴즈, 설명, 리뷰, 페어 작업 결과를 공유 장부에 기록합니다. 쓰기를 하는 유일한 도구입니다. |
| `pr_comprehension` | 브랜치가 추가하는 AI 작성 줄과 그중 이해된 수. |
| `ai_trend` | 매주 또는 매달 추가된 코드 중 각 에이전트가 작성한 양. |

모든 도구는 git 기록을 바탕으로 로컬에서 실행됩니다. 네트워크 호출도, API 키도 없습니다.

### VS Code 확장: 대시보드, 퀴즈, 여백 색 표시

[Grok-map 확장](https://marketplace.visualstudio.com/items?itemName=aadithya-kl.grokmap)은 사이드바에 **Grok-map 패널**을 추가하며, 편집기 탭으로도 열 수 있습니다.

- **저장소:** 폴더로 열지 않아도 어떤 저장소든 고를 수 있습니다.
- **대시보드:** AI가 작성한 코드 중 누군가 이해하는 비율과 주의가 필요한 파일.
- **퀴즈:** 바로 그 자리에서 볼 수 있습니다. 질문은 VS Code에 이미 있는 AI 모델(Copilot 등)이 만들고 채점하며, 결과는 곧바로 장부에 들어갑니다.
- **이 브랜치:** 브랜치가 추가했지만 아직 확인하지 않은 AI 작성 줄과 **푸시 전에 퀴즈 보기**.
- **진행 상황과 핵심 경로:** 이번 주에 나와 팀이 확인한 양, 이해 비율 추세, 맨 먼저 표시되고 먼저 퀴즈를 보는 핵심 폴더.
- **언어:** 패널은 VS Code 표시 언어를 따르며 설정에서 바꿀 수도 있습니다. 퀴즈 질문도 내 언어로 나옵니다.

![Grok-map VS Code](../vscode-panel.png)

편집기 여백에서는 AI가 작성한 모든 줄에 색이 표시됩니다. **빨강**은 아무도 확인하지 않은 줄, **주황**은 훑어보기만 한 줄, **노랑**은 이해가 희미해지는 줄, **초록**은 누군가 이해를 보여 준 줄입니다. 블록에 마우스를 올리면 어느 에이전트가 어느 커밋에서 작성했고 누가 이해하는지 볼 수 있습니다.

확장 보기에서 **Grok-map**을 검색해 설치하거나 `code --install-extension aadithya-kl.grokmap`를 실행하세요.

## 빠른 시작

```bash
cd your-repo
grokmap init              # .grokmap.toml + ledger
grokmap status
grokmap report --open     # HTML heatmap
grokmap quiz src/payments/client.py
```

`.grokmap/ledger.jsonl`을 커밋하면 팀 전체가 같은 지도를 공유합니다. 한 줄에 JSON 객체 하나씩이고 `merge=union` git 규칙이 있어서 병합 충돌이 나지 않습니다.

## 동작 방식

1. **귀속.** 추적되는 텍스트 파일마다 `git blame -w`로 `HEAD`의 각 줄을 마지막으로 바꾼 커밋에 연결합니다. 빈 줄과 괄호만 있는 줄은 무시합니다.
2. **AI 감지.** 도구 자체가 남기는 증거가 있을 때만 커밋을 AI 작성으로 봅니다. 예: `Co-Authored-By: Claude`, 작성자로서의 Copilot 코딩 에이전트, `cursoragent@cursor.com`, `(aider)` 등. `.grokmap.toml`에서 직접 규칙을 추가할 수도 있습니다. 스쿼시 병합도 공동 작성자 트레일러를 유지하므로 일반적인 GitHub 흐름에서도 감지됩니다.
3. **이해.** 장부의 각 기록에는 퀴즈를 본 줄의 짧은 해시가 저장됩니다. 현재 내용으로 퀴즈를 통과했으면 *이해함*, 점수가 낮거나 리뷰만 했으면 *훑어봄*, 통과한 지 `decay_days`가 지났으면 *희미해지는 중*입니다.
4. **부채** = 미확인 AI 줄 + ½ × (훑어봄 + 희미해지는 AI 줄)을 의미 있는 전체 줄 수로 나눈 값.

## 자주 묻는 질문

**감시 도구인가요?** 아닙니다. Grok-map은 사람이 아니라 *코드*를 측정합니다. 본인이 원하지 않으면 아무도 퀴즈를 보지 않고, 장부에는 각자 기록하기로 한 내용만 들어갑니다. 핵심 수치는 코드베이스에 관한 것입니다. 팀이 사람 순위를 매기는 데 쓰려 한다면 도입하지 마세요.

**채팅 창에서 붙여넣은 AI 코드는요?** Grok-map은 볼 수 없으므로 사람이 작성한 것으로 셉니다. 감지는 일부러 보수적입니다. 실제 증거가 있는 커밋만 표시하고 코드 스타일로 추측하지 않습니다. `AI-Assisted:` 트레일러(또는 직접 만든 패턴)를 붙이면 앞으로는 감지됩니다.

**퀴즈가 내 코드를 어딘가로 보내나요?** Grok-map 자체는 네트워크 호출을 전혀 하지 않습니다. 코딩 에이전트는 평소 다루는 다른 파일처럼 퀴즈 안내를 읽을 뿐입니다.

## 더 알아보기

명령 목록, CI와 PR 댓글에서 쓰는 법, 설정 옵션, 기여 방법은 [영어 README](../../README.md)를 보세요. 라이선스: MIT.
