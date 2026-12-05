# Grok-map for JetBrains IDEs

Shows which AI-written lines anyone on your team has shown they understand, in IntelliJ IDEA, PyCharm, WebStorm, GoLand and the other IntelliJ-based IDEs (2025.3 or newer).

- **Gutter:** a strip beside each AI-written block. Red means not verified, amber means skimmed or fading, green means understood. Hover it for the agent, the commit and who understands it. The colours follow unsaved edits.
- **Grok-map tool window** (right side): the repository's comprehension debt and its riskiest files. Double-click a file to open it.
- **Tools > Grok-map > Quiz Me on This File** (also in the editor and project view menus): writes the quiz brief for your coding agent and copies it, so you can paste it into Claude Code, Copilot, Junie or another agent's chat.

It runs the `grokmap` command-line tool locally, version 0.8 or newer:

```bash
pipx install grokmap      # or set the command to "uvx grokmap" in Settings > Tools > Grok-map
```

## Install

From the JetBrains Marketplace once it is listed, or from the zip attached to each [GitHub release](https://github.com/Aadithya-kl/grokmap/releases/latest): *Settings > Plugins > ⚙ > Install Plugin from Disk*.

## Build

Needs JDK 21 and Gradle 9:

```bash
gradle test buildPlugin       # the zip lands in build/distributions/
gradle runIde                 # a sandbox IDE with the plugin loaded
gradle verifyPlugin           # the JetBrains Plugin Verifier against recent IDEs
```
