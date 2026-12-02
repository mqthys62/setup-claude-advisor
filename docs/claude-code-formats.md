# Claude Code formats used, and where they were checked

Checked against the official documentation on 2026-12-02. Formats change between versions: if
something does not load, read the page again before changing the files.

| Mechanism | Used in | Page | What was relied on |
|---|---|---|---|
| Sub-agent files | `.claude/agents/worker.md`, `scout.md` | https://code.claude.com/docs/en/sub-agents | `.claude/agents/<name>.md`; YAML front matter with `name`, `description` (required), `tools`, `disallowedTools`, `model` (`sonnet`, `opus`, `haiku`, `fable`, full id or `inherit`), `isolation: worktree`, `color`; unknown fields are ignored silently; a sub-agent can spawn sub-agents unless `Agent` is removed from its tools (here: `disallowedTools: Agent`) |
| Worktree isolation | worker, gate, hand-back location | https://code.claude.com/docs/en/worktrees | sub-agent worktrees go under `.claude/worktrees/`; they branch from the default branch unless `worktree.baseRef` is `"head"`; edits by an isolated agent into the main checkout are blocked (hence hand-backs outside the checkout); add `.claude/worktrees/` to `.gitignore`; a clean worktree may be removed when the agent ends |
| Skills | `.claude/skills/<name>/SKILL.md` | https://code.claude.com/docs/en/skills | front matter `name`, `description`, `argument-hint`, `disable-model-invocation`; `$ARGUMENTS`; custom commands were merged into skills and `.claude/commands/*.md` still works |
| Built-in command names | skill names | https://code.claude.com/docs/en/commands | `/resume` is built-in and `/checkpoint` is an alias of `/rewind`: hence `/resume-project` and `/checkpoint-project`; `/usage` shows plan usage limits |
| `/loop` | periodic check-in | https://code.claude.com/docs/en/scheduled-tasks | `/loop 3h /check-in` runs a skill on an interval while the session is open; a skill with `disable-model-invocation: true` is not run by a scheduled fire (so `check-in` does not set it); recurring tasks expire after 30 days |
| Hooks | `settings.example.json`, `advisor_guard.py`, SessionStart line | https://code.claude.com/docs/en/hooks | `hooks.<Event>[].matcher` + `hooks[].type/command`; `PreToolUse` input has `tool_name`, `tool_input.command` / `tool_input.file_path`, `cwd`; exit 2 blocks and stderr goes to Claude; other non-zero codes are non-blocking errors; `SessionStart` plain stdout is added to the context; `${CLAUDE_PROJECT_DIR}` in double quotes in shell form; an omitted matcher matches everything |
| Settings files and permissions | `settings.example.json`, `settings.local.example.json` | https://code.claude.com/docs/en/settings and https://code.claude.com/docs/en/permissions | `.claude/settings.json` (shared) vs `.claude/settings.local.json` (personal); `$schema` URL; `allow`/`ask`/`deny`, evaluated deny then ask then allow; `Bash(cmd *)` wildcard syntax; `Read(./.env)`; `Edit(~/path/**)` anchored at home; strict JSON (no comments) |
| `CLAUDE.md` imports | the installed block | https://code.claude.com/docs/en/memory | `@path` imports, relative to the importing file, up to four hops; paths inside backticks are not imported; imports outside the working directory need a one-time approval (none are used) |
| Status line | `statusline_tap.py` | https://code.claude.com/docs/en/statusline | `statusLine: {type: "command", command, refreshInterval}`; stdin JSON with `rate_limits.five_hour` / `rate_limits.seven_day` (`used_percentage`, `resets_at` in epoch seconds), present only for claude.ai subscribers and after the first answer; `workspace.project_dir`, `cwd`, `model.display_name` |

## Not verified, so not relied on

- **Plugins and marketplaces.** Not used: a plain installer copying files into the project is
  simpler to read and to review. Packaging this kit as a plugin is possible but was not checked.
- **`${CLAUDE_PROJECT_DIR}` in a status line command.** Not documented for status lines, so the
  status line is configured with an absolute path in the personal `settings.local.json`.
- **Sub-agent transcript location** (`~/.claude/projects/*/*/subagents/agent-<id>.jsonl`), used by
  `lot_cost.py`. Internal, undocumented; configurable, and the tool falls back to quota points.
- **Hook input fields telling a worker from the main session.** Not used: the guard applies the
  same rules to everyone.
- **How an isolated worker's writes outside the checkout are prompted.** The kit proposes an
  `Edit(~/.claude-advisor-work/**)` allow rule; whether a background worker can answer a prompt
  depends on your permission mode.
