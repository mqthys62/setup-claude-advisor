# Claude Code formats used, and where they were checked

Checked against the official documentation on 2026-12-02 (MCP, artifacts and the sub-agent and
skill tool fields: checked again the same day for the tools and tracker additions). Formats change between versions: if
something does not load, read the page again before changing the files.

| Mechanism | Used in | Page | What was relied on |
|---|---|---|---|
| Sub-agent files | `.claude/agents/worker.md`, `scout.md` | https://code.claude.com/docs/en/sub-agents | `.claude/agents/<name>.md`; YAML front matter with `name`, `description` (required), `tools`, `disallowedTools`, `model` (`sonnet`, `opus`, `haiku`, `fable`, full id or `inherit`), `isolation: worktree`, `color`; unknown fields are ignored silently; a sub-agent can spawn sub-agents unless `Agent` is removed from its tools; `tools` is an allowlist and, when omitted, the sub-agent inherits every tool of the session including MCP tools; `disallowedTools` is applied first; MCP entries: `mcp__<server>__*` (allow every tool of a server), `mcp__<server>` or `mcp__*` (withhold one server, or all); `mcpServers:` (names or inline definitions) exists but is not used here. The worker has `disallowedTools: Agent, Artifact, mcp__*` |
| Worktree isolation | worker, gate, hand-back location | https://code.claude.com/docs/en/worktrees | sub-agent worktrees go under `.claude/worktrees/`; they branch from the default branch unless `worktree.baseRef` is `"head"`; edits by an isolated agent into the main checkout are blocked (hence hand-backs outside the checkout); add `.claude/worktrees/` to `.gitignore`; a clean worktree may be removed when the agent ends |
| Skills | `.claude/skills/<name>/SKILL.md`, `templates/skill.md` | https://code.claude.com/docs/en/skills | front matter `name`, `description`, `argument-hint`, `disable-model-invocation`, `allowed-tools` (tools usable without a prompt while the skill runs), all optional; unknown fields ignored silently; `$ARGUMENTS`; `/skills` lists the loaded skills; custom commands were merged into skills and `.claude/commands/*.md` still works |
| MCP servers | `mcp.example.json`, `docs/tools.md`, `docs/study.md`, kickoff and resume | https://code.claude.com/docs/en/mcp | project scope is `.mcp.json` at the project root, `{"mcpServers": {"<name>": {...}}}`; stdio entries `{"type": "stdio", "command", "args", "env"}`, remote ones `{"type": "http", "url", "headers"}`; `${VAR}` and `${VAR:-default}` expanded in `command`, `args`, `env`, `url`, `headers`; local and user scopes live in `~/.claude.json`; interactive sessions ask before using a project server; `disabledMcpjsonServers` in a settings file rejects one; `/mcp` and `claude mcp list` show the servers; MCP tools are named `mcp__<server>__<tool>` |
| MCP permission rules | `docs/tools.md` | https://code.claude.com/docs/en/permissions | `mcp__<server>` and `mcp__<server>__*` match every tool of a server, `mcp__<server>__<tool>` one tool; a deny rule `mcp__*` covers every MCP tool |
| Artifacts (the tracker's publishing) | `/tracker` skill, `docs/tracker.md` | https://code.claude.com/docs/en/artifacts | Claude Code publishes an HTML file from the session as a page on claude.ai, private until the owner shares it, through the Artifact tool; an update from another session needs the page's address (hence `tracker.url`); plan mode or a scheduled-task turn asks before the first publish of a page; not available with an API key, in `-p` runs, or on some plans and providers, and then Claude writes a local file; the owner can turn it off (`enableArtifact: false`, or `Artifact` in `permissions.deny`); comments on a page can be read by Claude, and an editor's "Send to Claude" comment reaches the session that published it (Claude Code v2.1.221 / v2.1.228 or later); the page runs under a strict content policy (no external request but a few script CDNs and Google Fonts), at most 16 MiB |
| A published page's store, and who is viewing (the tracker's answering layer) | `tracker_build.py` (`ANSWER_JS`, `CAPABILITIES`), `tracker_answers.py`, `/tracker`, `docs/tracker.md` | **Not on the public documentation.** Read on 2026-12-02 in the session's own capability reference (in Claude Code, the bundled `artifact-capabilities` skill, runtime contract 0.2.100, with its type definitions `claude.d.ts`, `db.d.ts`, `user.d.ts`) and in the descriptions of the session's `ArtifactData` and `ArtifactComments` tools | Publishing: a page declares runtime capabilities with `capabilities: {name: config}`; a redeploy that omits them keeps the stored declaration, `{}` clears it; **the roster depends on the account** ("anything not listed is unavailable to this user"). Page side: a capability is reached only through `await window.claude.use(name)`, which resolves `null` when the view cannot run it (and after 10 s when no host answers); a saved copy of the page has no `window.claude`. `db`: one store per artifact, JSON documents at `collection/doc` paths (segments of letters, digits and `_ - . ~ : @ +`), `collection(path).onSnapshot(next, error)`, `doc(id).set(body)` (whole replace, last writer wins, one write at a time per document), bodies up to 256 KiB, 25,000 documents at most; per-path rules with levels `view` < `interact` < `admin` < `owner`, a write level never below the read level, a root rule at path `""`; `owner` is the artifact's own owner (on an artifact made in a shared project, its posting members); a write below the rule rejects `invalid_argument`; an editor can later publish looser rules. `user.isOwner()` needs no declaration and never rejects (`user` is declared anyway). Session side: `ArtifactData` reads the store as the user (`list` with `collection`, `query.limit` / `query.cursor`, and `out_dir`, which saves each document as `<out_dir>/<collection>/<doc_id>.json`); `ArtifactComments` reads threads, and a comment sent to Claude wakes only a main-loop session that watches the page with replies armed (never a sub-agent) |
| Built-in command names | skill names | https://code.claude.com/docs/en/commands | `/resume` is built-in and `/checkpoint` is an alias of `/rewind`: hence `/resume-project` and `/checkpoint-project`; `/usage` shows plan usage limits |
| `/loop` | periodic check-in | https://code.claude.com/docs/en/scheduled-tasks | `/loop 3h /check-in` runs a skill on an interval while the session is open; a skill with `disable-model-invocation: true` is not run by a scheduled fire (so `check-in` does not set it); recurring tasks expire after 30 days |
| Hooks | `settings.example.json`, `advisor_guard.py`, SessionStart line | https://code.claude.com/docs/en/hooks | `hooks.<Event>[].matcher` + `hooks[].type/command`; `PreToolUse` input has `tool_name`, `tool_input.command` / `tool_input.file_path`, `cwd`; exit 2 blocks and stderr goes to Claude; other non-zero codes are non-blocking errors; `SessionStart` plain stdout is added to the context; `${CLAUDE_PROJECT_DIR}` in double quotes in shell form; an omitted matcher matches everything |
| Settings files and permissions | `settings.example.json`, `settings.local.example.json` | https://code.claude.com/docs/en/settings and https://code.claude.com/docs/en/permissions | `.claude/settings.json` (shared) vs `.claude/settings.local.json` (personal); `$schema` URL; `allow`/`ask`/`deny`, evaluated deny then ask then allow; `Bash(cmd *)` wildcard syntax; `Read(./.env)`; `Edit(~/path/**)` anchored at home; strict JSON (no comments) |
| `CLAUDE.md` imports | the installed block | https://code.claude.com/docs/en/memory | `@path` imports, relative to the importing file, up to four hops; paths inside backticks are not imported; imports outside the working directory need a one-time approval (none are used) |
| Status line | `statusline_tap.py`, `docs/statusline.md` | https://code.claude.com/docs/en/statusline (re-checked 2026-12-02) | `statusLine: {type: "command", command, refreshInterval}`; stdin JSON fields relied on: `model.display_name`, `session_id`, `transcript_path`, `workspace.project_dir`, `cwd`, `cost.total_cost_usd` (client-side estimate at list price), `cost.total_duration_ms`, `context_window.used_percentage` (may be null early), `effort.level` (`low`...`max`, absent when the model has no effort), `fast_mode`, `prompt_cache` (`caching_observed`, `warm`, `ttl` `5m`/`1h`, `expires_at` epoch seconds, `hit_ratio` main conversation only; Claude Code v2.1.251+), `rate_limits.five_hour` / `rate_limits.seven_day` (`used_percentage`, `resets_at` epoch seconds; claude.ai subscribers only, after the first answer, a window dropped once reset). Runs at session start and after each assistant message, `/compact`, etc., debounced 300 ms; an update cancels a script still running; width in `COLUMNS` (keep 4 columns spare); ANSI colours supported; on Windows through Git Bash or PowerShell, paths with forward slashes; blank when the folder is not trusted or the script prints nothing; `claude --debug` logs its stderr |
| Transcripts | `statusline_tap.py`, `lot_cost.py` | https://code.claude.com/docs/en/sessions (2026-12-02) | Documented: JSONL at `~/.claude/projects/<project>/<session-id>.jsonl`, one JSON object per line; "the entry format is internal to Claude Code and changes between versions". **Observed, may change** (not documented): an assistant line has `type: "assistant"`, `requestId`, `timestamp`, `message.model`, `message.usage` (`input_tokens`, `output_tokens`, `cache_read_input_tokens`, `cache_creation_input_tokens`, `cache_creation.ephemeral_1h_input_tokens` / `ephemeral_5m_input_tokens`, `output_tokens_details.thinking_tokens`, `speed: "fast"`); one response spans several lines with the same `requestId`; sub-agent transcripts are `*.jsonl` under `<session-id>/` (e.g. `subagents/`). Every part built on these disappears quietly when they are absent |
| Prices | `prices.json` | https://platform.claude.com/docs/en/about-claude/pricing and https://platform.claude.com/docs/en/about-claude/models/overview (2026-12-02) | Per model: base input, 5 min and 1 h cache writes, cache hits, output (USD per million tokens); cache multipliers 1.25x / 2x / 0.1x (0.05x on Opus 5.5 and Sonnet 5.5, 0.025x on Fable and Mythos 5.1 and 5.2); fast mode prices (Fable 5.2, Mythos 5.2, Opus 5.5, Opus 5) with the cache multipliers on top; Haiku 5.5 higher prices for prompts over 100,000 tokens; API ids such as `claude-opus-5-5`, dated ids before the 4.6 generation |

## Third-party: REA (studying an existing application)

Checked on 2026-12-02 in REA's own documentation (repository `morluto/rea`): the README, the
installation guide (`docs/getting-started/installation.md`), the supported targets
(`docs/reference/supported-targets.md`) and the CLI guide (`docs/getting-started/cli.md`).
Relied on: the setup command `npx rea-agents setup` (run from a trusted directory outside the
analysed application; agent choice and plan approval; nothing written before approval; backups
of edited configuration; optional Hopper install with its own approval; restart); for Claude Code
it writes `mcpServers.rea` in `~/.claude.json` (user scope) and the skill under `~/.claude/skills`;
its guide advises against `--scope project` (absolute paths, `.mcp.json` could be committed); the
Node.js versions (22.x from 22.23.4, 24.x from 24.22.1, 26.12.1+) and npm; native providers Hopper,
Ghidra, IDA or Kuna; `rea uninstall`; local analysis, results sent to the agent; the lawful-use
statement. For the trusted-list install (owner's decision of 2026-12-02), from the same
installation guide: `--client <id>` (e.g. `claude_code`) skips the interactive chooser, `--yes`
approves the plan when paired with `--client` (alone it only covers REA's existing registrations),
`--json` gives a structured result, `--dry-run` only plans; without a terminal, setup stays
non-interactive and an unapproved apply exits 1 with `needs_confirmation`; `npx -y` approves npm's
download only, not REA's changes, and `npx -y rea-agents@latest` is the guide's form for unattended
one-off commands; Hopper is installed non-interactively only with `--install-hopper`; check with
`rea doctor --client claude_code --skill --json` or `claude mcp list`; the guide says to restart
the clients after setup. The kit's command `npx -y rea-agents@latest setup --client claude_code
--yes --json` combines these documented flags; the guide does not print that exact line, and it
has not been run here. Not verified, so not written: the names of REA's MCP tools (its README points to a
generated catalogue), the exact name of the installed skill (only seen in a link as
`reverse-engineer-anything`), where REA keeps its cache and state by default (its CLI guide lets
the caller choose output paths), REA's behaviour on Windows and under WSL, and whether its setup ever asks for elevated rights
(the guide does not say).

## Not verified, so not relied on

- **The page store, beyond the reference.** The public artifacts page describes comments and a
  "copy as prompt" pattern, not a page-side store: the store is relied on only as the session's
  own reference describes it (row above), and the static page stays the fallback. Observed only,
  or not checked: the exact shape of a document file saved by `out_dir` (the body itself, or the
  body wrapped with its id and version: `tracker_answers.py` accepts both); whether `use("user")`
  answers without the `user` declaration (declared anyway); the layer on the phone apps; and the
  whole round trip on a published page (this kit's tests run the script against a stand-in store,
  nothing was published while writing it).
- **Comments by the owner alone on personal plans.** The page describes commenter roles for
  people in an organization and "Send to Claude" for editors; whether every plan lets the owner
  comment on their own private page was not checked. The fallbacks always work.
- **How Claude sees its own MCP servers and skills.** The kit assumes Claude can list its own
  tools (`mcp__<server>__...`) and skills. `claude mcp list` shows the servers configured on the
  machine (not which ones this session loaded, nor toggled off) and connects to each to check its
  health, so the kit does not run it from a script: `tools_check.py` checks CLIs only.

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
