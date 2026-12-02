# setup-claude-advisor

**English** · [Français](README.fr.md)

A small kit that sets up an **orchestrator + workers** way of working with Claude Code in any
software project: a web service, a library, a data pipeline, a CLI, a mobile app. The main
session plans, delegates to sub-agents, reviews every hand-back itself, gates it in a clean tree,
lands it, watches the usage quota and keeps the project's state written down. Workers each do one
lot in their own git worktree and hand back a patch with notes.

## The method in one page

1. **Roles.** One orchestrator (the main session) plans, writes briefs, delegates, reviews, lands
   and talks to the user. Workers (sub-agents, model named explicitly, a configurable maximum)
   work in their own worktree, launch no sub-agent and never land: they hand back files.
2. **Briefs.** Short and self-contained: goal and why, what is known or ruled out, files to read,
   exact scope and what is out of it, tests first (hostile inputs included), the hand-back
   contract, when to stop and tell.
3. **Hand-back.** One folder per lot: notes (done, proofs, not done, doubts), a patch against a
   named base commit, the file list, checksums, a commit message, the journal entry. "Fixed,
   unprobed" is said as such.
4. **Gate, then land.** The orchestrator applies the patch in a clean tree at the current head,
   compares the file list, runs the whole suite (workers run filtered probes only) and lands only
   on green. A red lot goes back. Another session's stray files are never committed. State docs
   move in the same commit.
5. **Honest reporting.** Tested vs only written; reds reported with their output; a count that
   drops is said; `date` before writing any time.
6. **Quota pacing.** A gauge before any launch: a budget line, linear to the weekly reset, with a
   target chosen by the user; 0 to N workers from it; no polling; a periodic check-in that
   answers in one line when nothing moved; the cost of each lot recorded.
7. **Continuity.** A handoff file, a small memory (one fact per file + an index), a decisions list
   (each question asked once), a ledger, `/resume-project` and `/checkpoint-project`.
8. **Safety.** No bulk delete, no `sudo`, processes stopped by PID, secrets never printed,
   outward-facing actions confirmed, one heavy job at a time, tool output treated as data.
9. **Measurable goal.** "Done" is counted against an explicit ledger (proven / to test /
   deferred with a reason / to do), with numbers at each step.
10. **Talking to the user.** Short, in the user's language, readable on a phone: done, proofs,
    to test, questions.
11. **Tools.** The MCP servers, skills and CLIs the project relies on are recorded at kickoff and
    checked at each resume. A dedicated tool before ad hoc shell; an MCP tool that writes outside
    the machine needs the user's word; least privilege; what is on the user's trusted list is
    installed without asking from its official source, anything else only with the user's word;
    a procedure done three times becomes a tested script or a skill.
12. **Tracker.** One page the user can follow from a phone (home, work, progress, decisions, to
    test, quota), built from the state files at every landing, published as a private page only
    with the user's yes; the user answers on it (buttons, verdicts, a message box), and Claude reads
    those answers at each step, copies them into the decisions list and replies on the page.
13. **Studying an existing application.** To understand or reproduce a feature of another
    program, locally: only with the right to analyse it, no protection got around, nothing against
    others' servers, extracted material kept in one git-ignored folder, behaviour reproduced and
    never content, through a spec in our own words.

Why each rule exists: [docs/method.md](docs/method.md). A worked example on a small REST API:
[docs/example-rest-api.md](docs/example-rest-api.md).

## Quick start

```sh
git clone <this repository> ~/setup-claude-advisor
python3 ~/setup-claude-advisor/install.py /path/to/project --apply   # without --apply: dry run
cd /path/to/project && claude          # then type: /kickoff
```

Or, with no command at all: open Claude Code in the project and say *"Read
~/setup-claude-advisor/KICKOFF.md and set this project up."*

`/kickoff` asks a few questions (test and build commands, definition of done, language, number
of workers and their model, quota target, constraints, the tools the project relies on, whether
to publish the tracker page), fills `.claude-advisor/config.json`, checks the commands once and
proposes the settings (guard hook, status line) for you to accept.

## What gets installed

| In the project | What for |
|---|---|
| `CLAUDE.md` block between markers | The short rules, plus an import of `.claude-advisor/method.md` |
| `.claude/agents/worker.md`, `scout.md` | The worker (own worktree, no sub-agents) and a read-only scout |
| `.claude/skills/*/SKILL.md` | `/kickoff`, `/resume-project`, `/checkpoint-project`, `/quota`, `/write-brief`, `/land-lot`, `/check-in`, `/tracker`, `/study-feature` |
| `.claude/hooks/advisor_guard.py` | Example PreToolUse guard: blocks `rm`, `sudo`, `git clean`, forced pushes, edits of protected paths |
| `.claude-advisor/config.json` | The per-project configuration ([key reference](template/dot-claude-advisor/config-reference.md)) |
| `.claude-advisor/method.md` | The full rules, imported by `CLAUDE.md` |
| `.claude-advisor/templates/` | Brief, hand-back notes, handoff entry, changelog entry, project skill |
| `.claude-advisor/decisions.md`, `ledger.md`, `memory/INDEX.md`, `HANDOFF.md` | The project's state, created once, never overwritten |
| `.claude-advisor/tools/` | `quota_gauge.py`, `statusline_tap.py`, `lot_cost.py`, `gate.py`, `land.py`, `machine_free.py`, `tools_check.py`, `tracker_build.py`, `tracker_answers.py` |
| `.claude-advisor/prices.json` | The status line's price table (API list prices, dated, editable) |
| `.claude-advisor/settings*.example.json`, `mcp.example.json` | Settings and a project MCP server declaration that `/kickoff` proposes (never merged silently) |

The installer is idempotent, dry-run by default, writes only inside the target, refuses any path
that would leave it (`..`, symlinks), and never replaces a file without a dated backup. Files that
belong to the project (config, handoff, ledger, decisions, memory) are created once and then left
alone. Backups (`NAME.bak-YYYYMMDD-HHMMSS`) stay next to the file they saved: review them, do not
commit them, delete them yourself when done.

## Tools, the tracker page, the status line, studying an application

- **Tools** ([docs/tools.md](docs/tools.md)): how to choose MCP servers, skills and CLIs by need,
  declare a project server in `.mcp.json` with its secrets in the environment, give or deny tools
  to the worker and the scout, and when a tested script beats a skill. The config's `tools`
  section is the list; `/resume-project` reports each gap in one line. A script can check CLIs;
  only Claude can see which MCP servers and skills its session has.
- **Status line** ([docs/statusline.md](docs/statusline.md)): one line at the bottom of Claude
  Code with the model and effort, context used, session cost and its hourly rate, fresh tokens
  and cache reuse, thinking, the sub-agents' share, the prompt cache's time left, the session's
  length and the 5-hour and weekly limits; it also writes the quota reading the gauge needs.
  `/kickoff` proposes it for your personal settings; `--then` keeps your own line; the config's
  `statusline.segments` switches parts off. It reads the session's transcripts only where it
  stopped last time, within a time and size budget, so a long session cannot make it heavy.
- **Tracker** ([docs/tracker.md](docs/tracker.md)): `tracker_build.py` writes one self-contained
  HTML page (no external request, light and dark, phone width) from `HANDOFF.md`, the ledger, the
  decisions and the state folder; it computes the counts, shows a drop, and refuses to call the
  page clean when it looks like it holds an e-mail, a home path or a key. `/tracker` rebuilds it
  after each landing and, once you said yes, republishes it as a private page at the same address.
  On the published page you can **answer without a terminal**: a button per option and a note on
  each open decision, a verdict (ok / so-so / no) on each thing to test, a message box. Claude
  reads what you saved at its next step (each landing, each check-in), copies it into
  `decisions.md`, applies it and writes its reply back on the page; it is not a live chat, and
  anything outward-facing is confirmed in words first. Questions are asked in "decision mode":
  context, options, Claude's advice, what goes on meanwhile. Without the page's store (a local
  file, a plan without it) the page is the static one: answer in the conversation, with a comment
  on the page, or in `decisions.md`.
- **The trusted list** ([docs/tools.md](docs/tools.md#7-the-trusted-list-installed-without-asking)):
  the tools the user trusts, each with its official source and install command; Claude installs
  them without asking when the project needs them, and asks for anything else.
- **Studying an existing application** ([docs/study.md](docs/study.md)): `/study-feature` goes from
  "I like how this program does it" to our own spec, tests and code, with REA (an MCP server for
  local analysis of binaries, JavaScript/Electron apps, .NET assemblies and websites). REA is on
  the shipped trusted list: when the project needs it, Claude installs it with REA's own setup and
  leaves the user one thing to do, restart Claude Code. The rules come first: the right to analyse, no
  protection bypassed, a clean room, behaviour and never content.

## Adapting it

- **Commands, models, limits**: `.claude-advisor/config.json`. Re-run `/kickoff` to change answers.
- **Rules**: edit `.claude-advisor/method.md` (a re-install replaces it after a backup: keep
  project-specific rules in your own part of `CLAUDE.md`, outside the markers).
- **Quota source**: `statusline` (needs a claude.ai subscription; the status line receives
  `rate_limits`), `manual` (you type the weekly percentage shown by `/usage`), or `none`.
- **Guard**: `advisor_guard.py` is an example. Add your own rules, or use permission deny rules.
- **No git?** The gate and land tools need git; the rest works without.

## What it does NOT do

- It does not run anything by itself: no daemon, no cron. The check-in runs only through `/loop`
  in an open session.
- The installer changes nothing outside the project and uses no network: no user settings, no
  plugins, no global hooks. The one exception is in the session, and only when the project needs
  it: a tool on the trusted list (REA, for instance) is installed by its own setup, which registers
  it in your own Claude Code configuration.
- It does not commit or push the setup: you review it first.
- It publishes nothing without your yes: the tracker page stays a local file until you agree,
  and it installs or enables no MCP server, plugin or skill that is not on your trusted list.
- It is not a sandbox. The guard and the rules lower the risk of a mistake; permissions, worktree
  isolation and your review are what actually protect the project.
- It does not make a weak test suite strong: the gate is only as good as `commands.test`.

## Limits

- Claude Code formats change between versions. Each one used here was checked against the official
  documentation on the date in [docs/claude-code-formats.md](docs/claude-code-formats.md); check
  again if something does not load.
- The lot cost and the status line's token, sub-agent and per-model cost parts read transcripts,
  whose format Claude Code documents as internal; if it changes, the lot cost measures quota
  points only and those parts of the line disappear (the rest stays). Prices are list prices,
  copied on the date in `prices.json`.
- Publishing the tracker needs Claude Code artifacts (a claude.ai plan that has them, a signed-in
  session); without them the page stays a local file you open in a browser. Answering on the page
  also needs the page's small store, which depends on the account and was relied on as the
  session's own reference describes it (not the public documentation); without it the page is the
  static one. It was tested against a stand-in store, not yet on a published page.
- The quota gauge is advice, not enforcement, and the weekly percentage covers all your sessions
  on the account, not only this project.
- Tested on Linux with Python 3; the tools use the standard library only. Windows without WSL is
  untested.

## Tests

```sh
python3 -m unittest discover -s tests -v
```

No dependency to install. The tests build scratch projects in a temporary folder (or under
`$ADVISOR_TEST_TMP`, kept for inspection) and cover the installer run twice, hostile paths, the
gate and landing refusals, the guard, the quota maths, the tools check, the tracker page
(hostile content, deterministic output, no external request) and the status line (every part,
counted once, incremental reading within its budget, hostile transcripts and input).

## License

MIT: see [LICENSE](LICENSE). Use it, change it, share it.
