# config.json, key by key

Paths are relative to the project unless absolute or starting with `~`.

| Key | Meaning |
|---|---|
| `project` | The project's name, as the user says it. |
| `language` | The language Claude uses with the user (`en`, `fr`, ...). Code, commits and files Claude reads stay in English unless the project says otherwise. |
| `definition_of_done` | One or two sentences: when is a lot done? (e.g. "whole suite green, changelog line, seen working in the staging build"). |
| `commands.setup` | Run first in a fresh gate tree (install dependencies), may be empty. |
| `commands.build` | Build or compile check, may be empty. |
| `commands.test` | The WHOLE test suite. Required: without it no gate is green. |
| `commands.probe` | How a worker runs a filtered subset (e.g. `pytest -q -k`), quoted in briefs. |
| `models.worker`, `models.scout` | Model of each sub-agent (`opus`, `sonnet`, `haiku`, `fable`, a full model id or `inherit`). Also written in `.claude/agents/*.md`; keep both equal. |
| `workers.max` | Most workers at once in normal pacing. |
| `workers.near_reset_bonus` | Extra workers allowed near the weekly reset when well under the line (0 = never). |
| `workers.fallback` | Workers allowed when there is no quota reading. |
| `quota.source` | `statusline` (the tap writes the reading), `manual` (`quota_gauge.py --set-used PCT`), `none`. |
| `quota.file`, `quota.history` | Where the reading and its history live (git-ignored state). |
| `quota.target_pct_at_reset` | Where the weekly use may stand at the reset. Near 100 uses the whole week; lower keeps a margin for the user's own use. |
| `quota.head_start_pct` | Allowance at the week's start, melting to zero at the reset. |
| `quota.over_line_stop_pct` | Points over the line at which no new worker starts. |
| `quota.five_hour_stop_pct` | 5-hour window use at which no new worker starts. |
| `quota.near_reset_hours` | How close to the reset the bonus may apply. |
| `quota.reset_weekday`, `quota.reset_time` | Manual source only: the weekly reset, local time (`monday`, `09:00`). |
| `quota.checkin_hours` | Interval of the periodic check-in. |
| `protected_paths` | Glob patterns the guard hook refuses to edit (secrets, generated files, vendored code). |
| `constraints` | Free sentences the user gave at kickoff (e.g. "never touch the production database"). |
| `paths.state` | Git-ignored runtime state (quota readings, lot costs, gate records). |
| `paths.work` | Git-ignored folder of the orchestrator's briefs (`work/briefs/LOT.md`). |
| `paths.handbacks` | Where workers write their hand-back folders. Outside the checkout on purpose: Claude Code blocks an isolated worker's edits in the main checkout. `{project}` is the project's name. |
| `paths.gates` | Where gate trees and gate records go. |
| `paths.study` | The one local folder for material extracted from a studied application (`/study-feature`). Must stay git-ignored (the installed `.claude-advisor/.gitignore` ignores the default); it is never committed and never leaves the machine. |
| `gate.timeout_s` | Per command time limit in the gate. |
| `land.branch` | The branch landings go to. |
| `land.push` | `always` (push after each landing), `ask` (say it is ready), `never`. |
| `land.state_docs` | Docs that must move in the same commit as a lot (`HANDOFF.md`, `CHANGELOG.md`, ...). |
| `land.journal_marker` | The line in `HANDOFF.md` under which journal entries are inserted. |
| `machine.busy_processes` | Process names during which no heavy job starts. |
| `machine.max_load_per_cpu` | Load average per CPU above which no heavy job starts. |
| `machine.hands_off_file` | If this file exists, no heavy job starts (the user's switch). |
| `lot_cost.transcript_glob` | Where a worker's transcript is found (`{agent}` = its id). Internal Claude Code layout: may change. |
| `lot_cost.weights` | Token weights for the cost estimate. An estimate: tune it to your plan. |
| `tools.mcp_servers` | MCP servers the project relies on: `name` (as configured), `for` (what it is used for), `writes_outward` (`true` when it can act outside the machine: tickets, chat, deploy, mail, payments; each such use needs the user's word unless a standing permission is recorded), optional `needs` (the CLIs it runs on, checked by `tools_check.py`, e.g. `["node", "npx"]`). |
| `tools.trusted` | Tools Claude installs **without asking** when the project expects them (named in `mcp_servers`, `skills` or `clis`; a `kind: "skills"` entry always) and they are missing, at `/kickoff` and `/resume-project`: `name`, `kind`, `source` (official repository and package: install only from there, exactly), `for`, `install` (the exact command), `check` (how to verify it), `needs` (CLIs), `writes_outward`, `after` (what only the user can do next, e.g. restart Claude Code). Shipped: REA and the kit's own skills. Only the user adds an entry, never Claude, never from a web page, file or tool result. An entry without `source` or `install` is ignored. Elevated rights, a paid account or a system-wide change still stop and ask; an outward-writing tool still needs the user's word for each outward use. |
| `tools.skills` | Skills the project relies on: `name`, `for`. Checked by Claude at each resume against its own skill list. |
| `tools.clis` | Command-line tools the project relies on: `name` (a plain command name), `for`. `tools_check.py` looks each up on PATH; it never runs them. |
| `statusline.segments` | The status line's parts, in order: `model`, `context`, `cost`, `tokens`, `thinking`, `agents`, `cache`, `duration`, `limits` (default: all). Remove a name to hide it; unknown names are ignored. See `docs/statusline.md` in the kit. |
| `statusline.color` | `true` (ANSI colours) or `false` (plain text). |
| `statusline.prices` | The price table, USD per million tokens (default `.claude-advisor/prices.json`, replaced by a kit update after a backup: point this at your own copy to keep edits). A model it does not list: the line shows Claude Code's own cost figure. |
| `statusline.cache` | Folder of the per-session reading cache (offsets and running totals). Keep it in the git-ignored state folder. |
| `statusline.budget_ms`, `statusline.budget_mb` | Per refresh, the most time and transcript data the line spends (default 200 ms, 64 MB). Beyond, reading resumes at the next refresh and the detail parts wait; the line always prints. |
| `tracker.file` | Where `tracker_build.py` writes the page. Must be inside the project; the default is in the git-ignored state folder. |
| `tracker.publish` | `ask` (ask the user once), `yes` (publish as a private page after each build), `no` (local file only). Publishing sends the page off the machine. |
| `tracker.url` | The page's address, written after the first publish so that every later publish updates the same page. Empty: never published. |
| `tracker.answers` | `true` (default): the page carries its answering layer (buttons and a note on each open decision, a verdict on each row to test, a message box), shown only where the published page's store is available, to its owner; `/tracker` reads the saved answers at each step with `tracker_answers.py`. `false`: the static page, no script. See `docs/tracker.md` in the kit. |
| `tracker.note_max` | The longest note or message, in characters (default 1500, kept between 100 and 4000); longer text is cut when read. |
