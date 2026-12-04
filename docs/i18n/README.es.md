<div align="center">

<img src="../logo.svg" alt="Grok-map" width="112">

# Grok-map

**Encuentra el código escrito por IA que nadie de tu equipo entiende y salda esa deuda con un quiz corto cada vez.**

[![PyPI](https://img.shields.io/pypi/v/grokmap-mcp?label=pypi&color=blue)](https://pypi.org/project/grokmap-mcp/)
[![VS Code](https://vsmarketplacebadges.dev/version-short/aadithya-kl.grokmap.svg?label=VS%20Code&color=0098FF)](https://marketplace.visualstudio.com/items?itemName=aadithya-kl.grokmap)
[![MCP Registry](https://img.shields.io/badge/MCP_Registry-io.github.Aadithya--kl%2Fgrokmap-6e56cf)](https://registry.modelcontextprotocol.io/v0/servers?search=io.github.Aadithya-kl/grokmap)
![python](https://img.shields.io/badge/python-3.11%2B-blue)
![license](https://img.shields.io/badge/license-MIT-lightgrey)

[English](../../README.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · **Español** · [Português (Brasil)](README.pt-BR.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Русский](README.ru.md) · [हिन्दी](README.hi.md) · [தமிழ்](README.ta.md)

<img src="../demo.gif" alt="Grok-map" width="900">

</div>

> Esta es una traducción del README en inglés. La referencia completa de comandos, CI y configuración está en el [README en inglés](../../README.md). ¿Ves un error de traducción? [Envía una corrección](https://github.com/Aadithya-kl/grokmap/blob/main/CONTRIBUTING.md#translations).

---

Hoy los agentes de programación escriben una parte enorme del código que publicamos. Las pruebas pasan, el diff se ve limpio y se fusiona. Un mes después algo se rompe a las 2 de la mañana y nadie del equipo sabe explicar cómo funciona ese módulo.

Esa brecha tiene nombre: **deuda de comprensión**, la diferencia entre cuánto código hay en tu sistema y cuánto de él entiende de verdad alguna persona. No aparece en los linters, en la cobertura ni en los paneles de revisión de código.

**Grok-map la mide.** Rastrea cada línea de tu repositorio hasta el commit que la escribió, reconoce los commits hechos por agentes de IA (Claude Code, Copilot, Cursor, Codex, Aider, Devin, Gemini…) y los compara con un registro compartido de quién ha *demostrado* entender ese código. Luego te dibuja un mapa.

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

## Cómo saldarla: tu agente te hace un quiz

Grok-map incluye una **skill para agentes**. Cuando tu agente de programación escribe algo importante, te ofrece un quiz de dos minutos justo sobre las líneas que aún no has demostrado entender, te califica con honestidad y registra el resultado:

```text
tú     > sí, hazme un quiz antes del commit
agente > (ejecuta: grokmap quiz --uncommitted)
         P1 de 3. Una petición de cobro expira después de que el proveedor ya tomó el dinero.
         ¿Qué impide que el reintento le cobre dos veces al cliente?
tú     > la clave de idempotencia: es un hash del id del pedido y el importe, así que el reintento la reutiliza
agente > Correcto (1/1). El proveedor ve la misma Idempotency-Key y devuelve el primer cobro.
         P2 de 3. Una tarjeta se rechaza con HTTP 402. ¿Cuántas veces llamamos a la API y por qué?
tú     > ¿tres veces? por el decorador de reintentos
agente > No del todo (0/1). Los errores 4xx se lanzan con retryable=False y el decorador los
         relanza de inmediato, así que es una sola llamada. Solo se reintentan los 5xx y los errores de red.
         …
agente > Puntuación 0.67. Registrado (grokmap mark … --score 0.67 --method quiz).
```

La comprensión se sigue **por línea**. Si el agente reescribe más tarde una línea sobre la que hiciste el quiz, esa línea vuelve a contar como código nuevo aún sin entender. La comprensión de hace más de 180 días aparece como *olvidándose*.

## Instalación

```bash
pipx install grokmap        # pip install grokmap
uvx grokmap status          # no install
```

Python 3.11+ y git. Sin otras dependencias, sin llamadas de red: nada sale de tu equipo.

### Añade la skill a tu agente de programación

**Claude Code:**

```text
/plugin install grokmap --marketplace Aadithya-kl/grokmap
```

(o `/plugin marketplace add Aadithya-kl/grokmap` y luego `/plugin install grokmap@grokmap`). El plugin inicia el servidor MCP con `uvx`, así que necesita [uv](https://docs.astral.sh/uv/).

**Cualquier agente que lea archivos `SKILL.md`** (Codex, Cursor, Gemini CLI, OpenCode…):

```bash
npx skills add Aadithya-kl/grokmap
```

Después basta con decir **"hazme un quiz sobre el módulo de pagos"**, o dejar que el agente lo ofrezca al terminar un cambio.

### Servidor MCP: que tu agente compruebe antes de editar

La skill enseña al agente a hacerte quizzes. El servidor MCP va más allá: antes de cambiar código, el agente puede preguntar **"¿alguien de este equipo entiende de verdad esto?"** y ser más cuidadoso si la respuesta es no.

```json
{
  "mcpServers": {
    "grokmap": { "command": "uvx", "args": ["grokmap-mcp"] }
  }
}
```

[![Install in VS Code](https://img.shields.io/badge/VS_Code-Install_grokmap-0098FF?logo=visualstudiocode&logoColor=white)](https://insiders.vscode.dev/redirect/mcp/install?name=grokmap&config=%7B%22command%22%3A%22uvx%22%2C%22args%22%3A%5B%22grokmap-mcp%22%5D%7D)
[![Add to Cursor](https://cursor.com/deeplink/mcp-install-dark.svg)](https://cursor.com/en/install-mcp?name=grokmap&config=eyJjb21tYW5kIjogInV2eCIsICJhcmdzIjogWyJncm9rbWFwLW1jcCJdfQ==)

Ese bloque funciona en Claude Desktop, Cursor (`.cursor/mcp.json`), Windsurf y la mayoría de los clientes. En los demás:

```bash
claude mcp add grokmap -- uvx grokmap-mcp      # Claude Code
codex mcp add grokmap -- uvx grokmap-mcp       # Codex CLI
code --add-mcp '{"name":"grokmap","command":"uvx","args":["grokmap-mcp"]}'   # VS Code
```

| Herramienta | Qué obtiene el agente |
|---|---|
| `comprehension_risk` | Para los archivos que va a cambiar: un nivel de riesgo de *none* a *very high*, quién los entiende y qué hacer (explicar el cambio, mantener el diff pequeño, ofrecer un quiz). |
| `repo_status` | La deuda, la parte escrita por IA y los archivos más arriesgados. |
| `who_understands` | Quién ha demostrado entender un archivo o carpeta, para saber a quién preguntar. |
| `quiz_brief` | Las líneas exactas que aún no has demostrado entender, más las reglas de calificación. |
| `record_understanding` | Registra un quiz, una explicación, una revisión o una sesión en pareja en el registro compartido. Es la única herramienta que escribe. |
| `pr_comprehension` | Las líneas escritas por IA que añade una rama y cuántas están entendidas. |
| `ai_trend` | Cuánto del código añadido cada semana o mes escribió cada agente. |

Todo se ejecuta en local sobre tu historial de git: sin llamadas de red y sin claves de API.

### Extensión de VS Code: un panel, quizzes y colores en el margen

La [extensión de Grok-map](https://marketplace.visualstudio.com/items?itemName=aadithya-kl.grokmap) añade un **panel de Grok-map** a la barra lateral, que también se puede abrir como pestaña del editor:

- **Repositorios:** elige cualquier repositorio sin abrirlo como carpeta.
- **Panel:** cuánto del código escrito por IA entiende alguien y qué archivos requieren atención.
- **Quizzes:** hazlos ahí mismo. Las preguntas las escribe y califica el modelo de IA que ya tienes en VS Code (como Copilot), y el resultado va directo al registro.
- **Esta rama:** las líneas escritas por IA que añade tu rama y que aún no has revisado, con **Evalúame antes de hacer push**.
- **Progreso y rutas críticas:** lo que tú y el equipo revisaron esta semana, la tendencia del porcentaje entendido y las carpetas críticas, que aparecen y se evalúan primero.
- **Idioma:** el panel sigue el idioma de VS Code y puedes cambiarlo en los ajustes. Las preguntas del quiz también llegan en tu idioma.

![Grok-map VS Code](../vscode-panel.png)

En el margen del editor, cada línea escrita por IA lleva un color: **rojo** donde nadie la ha revisado, **naranja** donde solo se leyó por encima, **amarillo** donde la comprensión se está olvidando y **verde** donde alguien ha demostrado entenderla. Pasa el cursor sobre un bloque para ver qué agente lo escribió, en qué commit y quién lo entiende.

Busca **Grok-map** en la vista de extensiones y pulsa Instalar, o ejecuta `code --install-extension aadithya-kl.grokmap`.

## Inicio rápido

```bash
cd your-repo
grokmap init              # .grokmap.toml + ledger
grokmap status
grokmap report --open     # HTML heatmap
grokmap quiz src/payments/client.py
```

Haz commit de `.grokmap/ledger.jsonl` para que todo el equipo comparta un mismo mapa. Tiene un objeto JSON por línea y una regla de git `merge=union`, así que las fusiones no generan conflictos.

## Cómo funciona

1. **Atribución.** Para cada archivo de texto bajo seguimiento, `git blame -w` asocia cada línea de `HEAD` con el commit que la cambió por última vez. Se ignoran las líneas en blanco y los corchetes sueltos.
2. **Detección de IA.** Un commit cuenta como escrito por IA solo cuando lleva pruebas que dejan las propias herramientas: por ejemplo `Co-Authored-By: Claude`, el agente de Copilot como autor, `cursoragent@cursor.com` o `(aider)`. También puedes añadir tus propias reglas en `.grokmap.toml`. Los squash merges conservan los trailers de coautoría, así que la detección sobrevive al flujo habitual de GitHub.
3. **Comprensión.** Cada entrada del registro guarda hashes cortos de las líneas del quiz. Una línea está *entendida* cuando alguien aprobó un quiz sobre su contenido actual, *leída por encima* con una puntuación baja o una revisión, y *olvidándose* cuando el aprobado es más antiguo que `decay_days`.
4. **Deuda** = líneas de IA sin leer + ½ × (líneas de IA leídas por encima + olvidándose), dividido entre todas las líneas significativas.

## Preguntas frecuentes

**¿Es vigilancia?** No. Grok-map mide *código*, no personas. Nadie hace un quiz si no lo pide, el registro solo guarda lo que cada persona decidió registrar y la cifra principal es sobre el código. Si tu equipo lo usaría para clasificar a la gente, no lo adoptes.

**¿Y el código de IA pegado desde una ventana de chat?** Grok-map no puede verlo, así que cuenta como escrito por personas. La detección es conservadora a propósito: solo marca commits con pruebas reales y nunca adivina por el estilo del código. Añadir un trailer `AI-Assisted:` (o tu propio patrón) lo resuelve en adelante.

**¿El quiz envía mi código a algún sitio?** Grok-map no hace ninguna llamada de red. Tu agente de programación lee las instrucciones del quiz como cualquier otro archivo con el que ya trabaja.

## Más información

La lista de comandos, el uso en CI y en comentarios de PR, las opciones de configuración y cómo contribuir están en el [README en inglés](../../README.md). Licencia: MIT.
