-- Commands for grokmap.nvim. Colours start once you call require("grokmap").setup().
if vim.g.loaded_grokmap then
  return
end
vim.g.loaded_grokmap = true

local function gm()
  local m = require("grokmap")
  if not m._setup then
    m.setup()
  end
  return m
end

vim.api.nvim_create_user_command("GrokmapRefresh", function()
  gm().refresh(0, true)
end, { desc = "Grok-map: re-check this file" })
vim.api.nvim_create_user_command("GrokmapToggle", function()
  gm().toggle()
end, { desc = "Grok-map: turn the sign-column colours on or off" })
vim.api.nvim_create_user_command("GrokmapHover", function()
  gm().hover()
end, { desc = "Grok-map: who wrote this line, and does anyone understand it?" })
vim.api.nvim_create_user_command("GrokmapQuiz", function(o)
  gm().quiz(o.args)
end, { nargs = "?", complete = "file", desc = "Grok-map: a quiz brief for this file (or a path)" })
