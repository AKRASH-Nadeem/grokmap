# grokmap.nvim

Colours the sign column by how well your team understands AI-written code, like the [Grok-map](https://github.com/Aadithya-kl/grokmap) VS Code extension:

- **red**: nobody has verified it
- **orange**: only skimmed
- **yellow**: understanding is fading
- **green**: someone has shown they understand it

It needs Neovim 0.10+ and the `grokmap` command (`pip install grokmap`, or use `uvx grokmap`).

## Install

The plugin lives in `editors/nvim` of the Grok-map repository.

**lazy.nvim**

```lua
{
  "Aadithya-kl/grokmap",
  config = function(plugin)
    vim.opt.rtp:append(plugin.dir .. "/editors/nvim")
    require("grokmap").setup()
  end,
}
```

**Any other plugin manager, or by hand**: clone the repository, add `editors/nvim` to your `runtimepath`, then call `require("grokmap").setup()`.

## Use

| | |
|---|---|
| `:GrokmapHover` | Who wrote the line under the cursor (which agent, which commit) and who understands the file |
| `:GrokmapQuiz [path]` | A quiz brief for this file in a scratch buffer, also copied to the `+` register. Paste it into your coding agent's chat; it asks the questions and records your result |
| `:GrokmapRefresh` | Re-check the file now |
| `:GrokmapToggle` | Turn the colours on or off |
| `:checkhealth grokmap` | Check that the `grokmap` command works |

A handy mapping: `vim.keymap.set("n", "<leader>gk", require("grokmap").hover)`.

For your statusline, `require("grokmap").status()` returns `Grok-map 52%` for files with AI-written code, and an empty string otherwise.

## Options

```lua
require("grokmap").setup({
  cmd = { "grokmap" },   -- or { "uvx", "grokmap" }
  sign = "▎",
  live = true,           -- re-check unsaved edits after you stop typing
  debounce_ms = 600,
  states = { "unread", "skimmed", "fading", "understood" },  -- leave out "understood" to only see what needs work
})
```

The colours use the highlight groups `GrokmapUnread`, `GrokmapSkimmed`, `GrokmapFading` and `GrokmapUnderstood`; override them in your colorscheme.

Everything runs locally: the plugin calls `grokmap lines`, which reads your git history and `.grokmap/ledger.jsonl`.
