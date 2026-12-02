-- Headless smoke test for grokmap.nvim (run in CI):
--   nvim --headless -u NONE -l editors/nvim/tests/smoke.lua <repo> <file>
local repo, file = arg[1], arg[2]
assert(repo and file, "usage: smoke.lua <repo> <file>")

vim.opt.rtp:append(vim.fn.getcwd() .. "/editors/nvim")
vim.cmd("runtime plugin/grokmap.lua")
local gm = require("grokmap")
gm.setup({ cmd = { vim.env.GROKMAP or "grokmap" }, debounce_ms = 50 })

for _, name in ipairs({ "GrokmapHover", "GrokmapQuiz", "GrokmapRefresh", "GrokmapToggle" }) do
  assert(vim.fn.exists(":" .. name) == 2, "missing command " .. name)
end

vim.cmd("edit " .. vim.fn.fnameescape(repo .. "/" .. file))
local ns = vim.api.nvim_get_namespaces().grokmap
local function signs()
  return vim.api.nvim_buf_get_extmarks(0, ns, 0, -1, { details = true })
end

assert(vim.wait(30000, function()
  return #signs() > 0
end, 100), "no signs after opening " .. file)
local first = signs()[1][4]
assert(first.sign_text and first.sign_hl_group:match("^Grokmap"), vim.inspect(first))
assert(gm.status():match("^Grok%-map %d+%%$"), "status() = " .. gm.status())

-- an unsaved edit: the new line is uncommitted, so it gets no sign, and the others move down
local before = #signs()
vim.api.nvim_buf_set_lines(0, 0, 0, false, { "# a new line" })
gm.refresh(0, true)
assert(vim.wait(30000, function()
  local marks = signs()
  return #marks > 0 and marks[1][2] >= 1
end, 100), "signs didn't follow the unsaved edit")
assert(#signs() <= before, "the new line should not get a sign")

gm.toggle()
assert(#signs() == 0, "toggle off should clear the signs")
gm.toggle()
assert(#signs() > 0, "toggle on should draw them again")

print(string.format("grokmap.nvim smoke ok: %d signs, %s", #signs(), gm.status()))
vim.cmd("qa!")
