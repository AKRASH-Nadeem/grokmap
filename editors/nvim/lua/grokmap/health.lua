-- :checkhealth grokmap
local M = {}

function M.check()
  local h = vim.health
  h.start("grokmap")
  if vim.fn.has("nvim-0.10") == 1 then
    h.ok("Neovim 0.10 or newer")
  else
    h.error("grokmap.nvim needs Neovim 0.10 or newer (vim.system, vim.fs.root, sign extmarks)")
  end
  local cmd = require("grokmap").config.cmd
  local ok, res = pcall(function()
    return vim.system(vim.list_extend(vim.deepcopy(cmd), { "--version" }), { text = true }):wait()
  end)
  if ok and res.code == 0 then
    h.ok(vim.trim(res.stdout))
  else
    h.error("`" .. table.concat(cmd, " ") .. " --version` failed", {
      "pip install grokmap (0.7.2 or newer)",
      "or set cmd = { 'uvx', 'grokmap' } in require('grokmap').setup()",
    })
  end
end

return M
