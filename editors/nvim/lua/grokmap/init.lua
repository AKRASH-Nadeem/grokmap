-- Grok-map for Neovim: colour AI-written lines in the sign column by how well the team understands them.
-- https://github.com/Aadithya-kl/grokmap  ·  needs Neovim 0.10+ and the `grokmap` command (pip install grokmap)

local M = {}

local ns = vim.api.nvim_create_namespace("grokmap")
local group = vim.api.nvim_create_augroup("grokmap", { clear = true })

M.config = {
  cmd = { "grokmap" }, -- or { "uvx", "grokmap" }
  sign = "▎",
  enabled = true,
  live = true, -- re-check unsaved edits (sends the buffer on stdin) after you stop typing
  debounce_ms = 600,
  states = { "unread", "skimmed", "fading", "understood" }, -- which states get a sign
}

local LABELS = {
  unread = "Nobody has verified this",
  skimmed = "Only skimmed",
  fading = "Understanding is fading",
  understood = "Understood",
  human = "Written by a person",
  uncommitted = "Not committed yet",
}

local EXPLAIN = {
  unread = "No one on the team has shown they understand this AI-written code.",
  skimmed = "Someone reviewed it or took a quiz with a low score, but nobody has fully shown they understand it.",
  fading = "Someone understood it, but more than 180 days ago.",
  understood = "Someone passed a quiz, explained it or paired on it.",
  human = "Written by a person.",
  uncommitted = "Grok-map will track this line once it is committed.",
}

local HL = {
  unread = { name = "GrokmapUnread", fg = "#e5534b" },
  skimmed = { name = "GrokmapSkimmed", fg = "#ec8a54" },
  fading = { name = "GrokmapFading", fg = "#e0b324" },
  understood = { name = "GrokmapUnderstood", fg = "#3fb950" },
}

-- per-buffer results: { data = <grokmap lines --json>, by_line = { [n] = line }, job = <vim.SystemObj> }
local state = {}

local function define_highlights()
  for _, h in pairs(HL) do
    vim.api.nvim_set_hl(0, h.name, { fg = h.fg, default = true })
  end
end

local function repo_and_path(buf)
  local file = vim.api.nvim_buf_get_name(buf)
  if file == "" or vim.bo[buf].buftype ~= "" then
    return nil
  end
  local root = vim.fs.root(file, ".git")
  if not root then
    return nil
  end
  local rel = vim.fs.normalize(file):sub(#vim.fs.normalize(root) + 2)
  return root, rel
end

local function draw(buf)
  if not vim.api.nvim_buf_is_valid(buf) then
    return
  end
  vim.api.nvim_buf_clear_namespace(buf, ns, 0, -1)
  local s = state[buf]
  if not (M.config.enabled and s and s.data and s.data.tracked) then
    return
  end
  local wanted = {}
  for _, st in ipairs(M.config.states) do
    wanted[st] = true
  end
  local count = vim.api.nvim_buf_line_count(buf)
  for _, ln in ipairs(s.data.lines or {}) do
    local hl = HL[ln.state]
    if hl and wanted[ln.state] and ln.line <= count then
      vim.api.nvim_buf_set_extmark(buf, ns, ln.line - 1, 0, {
        sign_text = M.config.sign,
        sign_hl_group = hl.name,
        priority = 8, -- below git signs (gitsigns uses 6..), above nothing important
      })
    end
  end
end

local function notify_missing(err)
  if M._warned then
    return
  end
  M._warned = true
  vim.schedule(function()
    vim.notify(
      "grokmap: couldn't run `" .. table.concat(M.config.cmd, " ") .. "` (" .. err .. ").\n"
        .. "Install it with `pip install grokmap`, or set cmd = { 'uvx', 'grokmap' } in setup().",
      vim.log.levels.WARN
    )
  end)
end

--- Ask grokmap about the buffer's file and redraw the signs.
function M.refresh(buf, with_contents)
  buf = (buf == nil or buf == 0) and vim.api.nvim_get_current_buf() or buf
  local root, rel = repo_and_path(buf)
  if not root then
    return
  end
  local s = state[buf] or {}
  state[buf] = s
  if s.job then
    pcall(function()
      s.job:kill(15)
    end)
  end
  local args = vim.list_extend(vim.deepcopy(M.config.cmd), { "-C", root, "lines", rel, "--json" })
  local opts = { text = true, cwd = root }
  if with_contents and vim.bo[buf].modified then
    table.insert(args, "--stdin")
    opts.stdin = table.concat(vim.api.nvim_buf_get_lines(buf, 0, -1, false), "\n") .. "\n"
  end
  local ok, job = pcall(vim.system, args, opts, function(res)
    vim.schedule(function()
      if state[buf] ~= s then
        return
      end
      s.job = nil
      if res.code ~= 0 then
        return -- not tracked, outside the repo, or an old grokmap: just show nothing
      end
      local decoded_ok, data = pcall(vim.json.decode, res.stdout)
      if not decoded_ok or type(data) ~= "table" then
        return
      end
      s.data = data
      s.by_line = {}
      for _, ln in ipairs(data.lines or {}) do
        s.by_line[ln.line] = ln
      end
      draw(buf)
    end)
  end)
  if ok then
    s.job = job
  else
    notify_missing(tostring(job))
  end
end

local function agent_name(agent)
  local names = { claude = "Claude", copilot = "Copilot", cursor = "Cursor", codex = "Codex", gemini = "Gemini" }
  return names[agent] or agent
end

--- Show who wrote the line under the cursor, and whether anyone understands it.
function M.hover()
  local buf = vim.api.nvim_get_current_buf()
  local s = state[buf]
  local lnum = vim.api.nvim_win_get_cursor(0)[1]
  local ln = s and s.by_line and s.by_line[lnum]
  if not ln then
    vim.notify("grokmap: nothing recorded for this line (blank, human-written, or not scanned yet)", vim.log.levels.INFO)
    return
  end
  local lines = { "Grok-map · " .. (LABELS[ln.state] or ln.state), "", EXPLAIN[ln.state] or "" }
  local c = ln.sha and s.data.commits and s.data.commits[ln.sha]
  if c then
    local who = ln.agent and (agent_name(ln.agent) .. " (committed by " .. c.author .. ")") or c.author
    vim.list_extend(lines, { "", "Written by " .. who .. " on " .. c.date .. " in " .. ln.sha .. ":", "  " .. c.summary })
  end
  local people = s.data.summary and s.data.summary.people or {}
  local names = vim.tbl_keys(people)
  if #names > 0 then
    table.sort(names)
    vim.list_extend(lines, { "", "Understood by (in this file): " .. table.concat(names, ", ") })
  end
  if ln.state ~= "understood" and ln.state ~= "human" then
    vim.list_extend(lines, { "", ":GrokmapQuiz puts a quiz on this file in a scratch buffer." })
  end
  vim.lsp.util.open_floating_preview(lines, "markdown", { border = "rounded", focus_id = "grokmap" })
end

--- Open a quiz brief for the current file (or a path) in a scratch buffer, ready to paste into an AI chat.
function M.quiz(path)
  local buf = vim.api.nvim_get_current_buf()
  local root, rel = repo_and_path(buf)
  if not root then
    vim.notify("grokmap: open a file in a git repository first", vim.log.levels.WARN)
    return
  end
  local target = (path and path ~= "") and path or rel
  local args = vim.list_extend(vim.deepcopy(M.config.cmd), { "-C", root, "quiz", target })
  vim.system(args, { text = true, cwd = root }, function(res)
    vim.schedule(function()
      if res.code ~= 0 then
        vim.notify("grokmap quiz failed: " .. (res.stderr or ""), vim.log.levels.ERROR)
        return
      end
      vim.cmd("botright new")
      local out = vim.api.nvim_get_current_buf()
      vim.bo[out].buftype = "nofile"
      vim.bo[out].bufhidden = "wipe"
      vim.bo[out].filetype = "markdown"
      vim.api.nvim_buf_set_lines(out, 0, -1, false, vim.split(res.stdout, "\n", { plain = true }))
      pcall(vim.fn.setreg, "+", res.stdout)
      vim.notify("grokmap: quiz brief opened (and copied). Paste it into your coding agent's chat.", vim.log.levels.INFO)
    end)
  end)
end

--- "Grok-map 52%" for the current file, for your statusline. Empty when there's no AI-written code.
function M.status(buf)
  local s = state[(buf == nil or buf == 0) and vim.api.nvim_get_current_buf() or buf]
  local sum = s and s.data and s.data.summary
  if not (sum and sum.ai and sum.ai > 0) then
    return ""
  end
  return string.format("Grok-map %d%%", math.floor(sum.debt_pct + 0.5))
end

function M.toggle()
  M.config.enabled = not M.config.enabled
  for buf, _ in pairs(state) do
    draw(buf)
  end
  vim.notify("grokmap: colours " .. (M.config.enabled and "on" or "off"))
end

function M.setup(opts)
  M.config = vim.tbl_deep_extend("force", M.config, opts or {})
  M._setup = true
  define_highlights()
  vim.api.nvim_clear_autocmds({ group = group })
  vim.api.nvim_create_autocmd("ColorScheme", { group = group, callback = define_highlights })
  vim.api.nvim_create_autocmd({ "BufReadPost", "BufWritePost" }, {
    group = group,
    callback = function(ev)
      M.refresh(ev.buf, false)
    end,
  })
  vim.api.nvim_create_autocmd("BufWipeout", {
    group = group,
    callback = function(ev)
      state[ev.buf] = nil
    end,
  })
  if M.config.live then
    local timers = {}
    vim.api.nvim_create_autocmd({ "TextChanged", "InsertLeave" }, {
      group = group,
      callback = function(ev)
        if not state[ev.buf] then
          return
        end
        if timers[ev.buf] then
          timers[ev.buf]:stop()
        end
        timers[ev.buf] = vim.defer_fn(function()
          timers[ev.buf] = nil
          M.refresh(ev.buf, true)
        end, M.config.debounce_ms)
      end,
    })
  end
  -- buffers already open when setup runs
  for _, buf in ipairs(vim.api.nvim_list_bufs()) do
    if vim.api.nvim_buf_is_loaded(buf) then
      M.refresh(buf, false)
    end
  end
end

return M
