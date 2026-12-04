<div align="center">

<img src="../logo.svg" alt="Grok-map" width="112">

# Grok-map

**Encontre o código escrito por IA que ninguém da sua equipe entende e pague essa dívida um quiz curto de cada vez.**

[![PyPI](https://img.shields.io/pypi/v/grokmap-mcp?label=pypi&color=blue)](https://pypi.org/project/grokmap-mcp/)
[![VS Code](https://vsmarketplacebadges.dev/version-short/aadithya-kl.grokmap.svg?label=VS%20Code&color=0098FF)](https://marketplace.visualstudio.com/items?itemName=aadithya-kl.grokmap)
[![MCP Registry](https://img.shields.io/badge/MCP_Registry-io.github.Aadithya--kl%2Fgrokmap-6e56cf)](https://registry.modelcontextprotocol.io/v0/servers?search=io.github.Aadithya-kl/grokmap)
![python](https://img.shields.io/badge/python-3.11%2B-blue)
![license](https://img.shields.io/badge/license-MIT-lightgrey)

[English](../../README.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Español](README.es.md) · **Português (Brasil)** · [Deutsch](README.de.md) · [Français](README.fr.md) · [Русский](README.ru.md) · [हिन्दी](README.hi.md) · [தமிழ்](README.ta.md)

<img src="../demo.gif" alt="Grok-map" width="900">

</div>

> Esta é uma tradução do README em inglês. A referência completa de comandos, CI e configuração está no [README em inglês](../../README.md). Encontrou um erro de tradução? [Envie uma correção](https://github.com/Aadithya-kl/grokmap/blob/main/CONTRIBUTING.md#translations).

---

Hoje os agentes de programação escrevem uma boa parte do código que entregamos. Os testes passam, o diff parece limpo e vai para o merge. Um mês depois algo quebra às 2 da manhã, e ninguém da equipe consegue explicar como aquele módulo funciona.

Essa lacuna tem nome: **dívida de compreensão**, a diferença entre quanto código existe no seu sistema e quanto dele alguém de fato entende. Ela não aparece em linters, na cobertura de testes nem nos painéis de revisão de código.

**O Grok-map mede essa dívida.** Ele rastreia cada linha do seu repositório até o commit que a escreveu, reconhece commits feitos por agentes de IA (Claude Code, Copilot, Cursor, Codex, Aider, Devin, Gemini…) e cruza com um registro compartilhado de quem já *mostrou* que entende aquele código. Depois desenha um mapa para você.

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

## Como pagar: seu agente faz um quiz com você

O Grok-map vem com uma **skill para agentes**. Depois que seu agente de programação escreve algo relevante, ele oferece um quiz de dois minutos exatamente sobre as linhas que você ainda não mostrou que entende, corrige com honestidade e registra o resultado:

```text
você   > sim, faz um quiz antes do commit
agente > (executa: grokmap quiz --uncommitted)
         P1 de 3. Uma cobrança dá timeout depois que o provedor já pegou o dinheiro.
         O que impede a nova tentativa de cobrar o cliente duas vezes?
você   > a chave de idempotência: é um hash do id do pedido e do valor, então a nova tentativa usa a mesma
agente > Certo (1/1). O provedor vê a mesma Idempotency-Key e devolve a primeira cobrança.
         P2 de 3. Um cartão é recusado com HTTP 402. Quantas vezes chamamos a API, e por quê?
você   > três vezes? por causa do decorator de retry
agente > Não exatamente (0/1). Erros 4xx são lançados com retryable=False e o decorator os
         relança na hora, então é uma chamada só. Só erros 5xx e de rede são repetidos.
         …
agente > Nota 0.67. Registrado (grokmap mark … --score 0.67 --method quiz).
```

A compreensão é acompanhada **por linha**. Se depois o agente reescrever uma linha sobre a qual você fez o quiz, ela volta a contar como código novo, ainda não entendido. Compreensão com mais de 180 dias aparece como *sendo esquecida*.

## Instalação

```bash
pipx install grokmap        # pip install grokmap
uvx grokmap status          # no install
```

Python 3.11+ e git. Nenhuma outra dependência, nenhuma chamada de rede: nada sai da sua máquina.

### Adicione a skill ao seu agente de programação

**Claude Code:**

```text
/plugin install grokmap --marketplace Aadithya-kl/grokmap
```

(ou `/plugin marketplace add Aadithya-kl/grokmap` e depois `/plugin install grokmap@grokmap`). O plugin inicia o servidor MCP com `uvx`, então precisa do [uv](https://docs.astral.sh/uv/).

**Qualquer agente que leia arquivos `SKILL.md`** (Codex, Cursor, Gemini CLI, OpenCode…):

```bash
npx skills add Aadithya-kl/grokmap
```

Depois é só dizer **"faz um quiz comigo sobre o módulo de pagamentos"**, ou deixar o agente oferecer quando terminar uma alteração.

### Servidor MCP: o agente verifica antes de editar

A skill ensina o agente a fazer quizzes com você. O servidor MCP vai além: antes de alterar o código, o agente pode perguntar **"alguém desta equipe realmente entende isso?"** e ser mais cuidadoso quando a resposta é não.

```json
{
  "mcpServers": {
    "grokmap": { "command": "uvx", "args": ["grokmap-mcp"] }
  }
}
```

[![Install in VS Code](https://img.shields.io/badge/VS_Code-Install_grokmap-0098FF?logo=visualstudiocode&logoColor=white)](https://insiders.vscode.dev/redirect/mcp/install?name=grokmap&config=%7B%22command%22%3A%22uvx%22%2C%22args%22%3A%5B%22grokmap-mcp%22%5D%7D)
[![Add to Cursor](https://cursor.com/deeplink/mcp-install-dark.svg)](https://cursor.com/en/install-mcp?name=grokmap&config=eyJjb21tYW5kIjogInV2eCIsICJhcmdzIjogWyJncm9rbWFwLW1jcCJdfQ==)

Esse bloco funciona no Claude Desktop, no Cursor (`.cursor/mcp.json`), no Windsurf e na maioria dos outros clientes. Nos demais:

```bash
claude mcp add grokmap -- uvx grokmap-mcp      # Claude Code
codex mcp add grokmap -- uvx grokmap-mcp       # Codex CLI
code --add-mcp '{"name":"grokmap","command":"uvx","args":["grokmap-mcp"]}'   # VS Code
```

| Ferramenta | O que o agente recebe |
|---|---|
| `comprehension_risk` | Para os arquivos que ele vai alterar: um nível de risco de *none* a *very high*, quem os entende e o que fazer (explicar a mudança, manter o diff pequeno, oferecer um quiz). |
| `repo_status` | A dívida, a parte escrita por IA e os arquivos mais arriscados. |
| `who_understands` | Quem mostrou que entende um arquivo ou pasta, para saber a quem perguntar. |
| `quiz_brief` | As linhas exatas que você ainda não mostrou que entende, mais as regras de correção. |
| `record_understanding` | Registra um quiz, explicação, revisão ou programação em par no registro compartilhado. É a única ferramenta que escreve. |
| `pr_comprehension` | As linhas escritas por IA que um branch adiciona e quantas estão entendidas. |
| `ai_trend` | Quanto do código adicionado a cada semana ou mês cada agente escreveu. |

Tudo roda localmente sobre seu histórico do git: sem chamadas de rede e sem chaves de API.

### Extensão do VS Code: painel, quizzes e cores na margem

A [extensão do Grok-map](https://marketplace.visualstudio.com/items?itemName=aadithya-kl.grokmap) adiciona um **painel do Grok-map** à barra lateral, que também pode ser aberto como aba do editor:

- **Repositórios:** escolha qualquer repositório sem abri-lo como pasta.
- **Painel:** quanto do código escrito por IA alguém entende e os arquivos que precisam de atenção.
- **Quizzes:** faça ali mesmo. As perguntas são escritas e corrigidas pelo modelo de IA que você já tem no VS Code (como o Copilot), e o resultado vai direto para o registro.
- **Este branch:** as linhas escritas por IA que seu branch adiciona e que você ainda não verificou, com **Quiz antes do push**.
- **Progresso e caminhos críticos:** o que você e a equipe verificaram nesta semana, a tendência do percentual entendido e as pastas críticas, mostradas e testadas primeiro.
- **Idioma:** o painel segue o idioma do VS Code, e você pode mudar nas configurações. As perguntas do quiz também vêm no seu idioma.

![Grok-map VS Code](../vscode-panel.png)

Na margem do editor, cada linha escrita por IA ganha uma cor: **vermelho** onde ninguém verificou, **laranja** onde só foi lida por cima, **amarelo** onde a compreensão está sendo esquecida e **verde** onde alguém mostrou que entende. Passe o mouse sobre um bloco para ver qual agente o escreveu, em qual commit e quem o entende.

Procure **Grok-map** na visualização de extensões e clique em Instalar, ou rode `code --install-extension aadithya-kl.grokmap`.

## Início rápido

```bash
cd your-repo
grokmap init              # .grokmap.toml + ledger
grokmap status
grokmap report --open     # HTML heatmap
grokmap quiz src/payments/client.py
```

Faça commit de `.grokmap/ledger.jsonl` para que toda a equipe compartilhe o mesmo mapa. É um objeto JSON por linha, com uma regra de git `merge=union`, então os merges não dão conflito.

## Como funciona

1. **Atribuição.** Para cada arquivo de texto acompanhado, `git blame -w` liga cada linha do `HEAD` ao commit que a alterou por último. Linhas em branco e chaves soltas são ignoradas.
2. **Detecção de IA.** Um commit só conta como escrito por IA quando traz evidências deixadas pelas próprias ferramentas: por exemplo `Co-Authored-By: Claude`, o agente do Copilot como autor, `cursoragent@cursor.com` ou `(aider)`. Você também pode adicionar suas próprias regras no `.grokmap.toml`. Squash merges mantêm os trailers de coautoria, então a detecção sobrevive ao fluxo comum do GitHub.
3. **Compreensão.** Cada registro guarda hashes curtos das linhas do quiz. Uma linha está *entendida* quando alguém passou num quiz sobre o conteúdo atual dela, *lida por cima* com nota baixa ou uma revisão, e *sendo esquecida* quando a aprovação é mais antiga que `decay_days`.
4. **Dívida** = linhas de IA não lidas + ½ × (linhas de IA lidas por cima + sendo esquecidas), dividido por todas as linhas relevantes.

## Perguntas frequentes

**Isso é vigilância?** Não. O Grok-map mede *código*, não pessoas. Ninguém faz quiz sem pedir, o registro só guarda o que cada pessoa escolheu registrar e o número principal é sobre a base de código. Se sua equipe usaria isso para ranquear pessoas, não adote.

**E o código de IA colado de uma janela de chat?** O Grok-map não consegue ver, então conta como escrito por pessoas. A detecção é conservadora de propósito: só marca commits com evidências reais e nunca adivinha pelo estilo do código. Adicionar um trailer `AI-Assisted:` (ou seu próprio padrão) resolve daqui para frente.

**O quiz envia meu código para algum lugar?** O Grok-map não faz nenhuma chamada de rede. Seu agente de programação lê as instruções do quiz como qualquer outro arquivo com que já trabalha.

## Saiba mais

A lista de comandos, o uso em CI e em comentários de PR, as opções de configuração e como contribuir estão no [README em inglês](../../README.md). Licença: MIT.
