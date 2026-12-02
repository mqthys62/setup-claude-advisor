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
9. **Measurable goal.** "Done" is counted against an explicit ledger (proven / deferred with a
   reason / to do), with numbers at each step.
10. **Talking to the user.** Short, in the user's language, readable on a phone: done, proofs,
    to test, questions.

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
of workers and their model, quota target, constraints), fills `.claude-advisor/config.json`,
checks the commands once and proposes the settings (guard hook, status line) for you to accept.

## What gets installed

| In the project | What for |
|---|---|
| `CLAUDE.md` block between markers | The short rules, plus an import of `.claude-advisor/method.md` |
| `.claude/agents/worker.md`, `scout.md` | The worker (own worktree, no sub-agents) and a read-only scout |
| `.claude/skills/*/SKILL.md` | `/kickoff`, `/resume-project`, `/checkpoint-project`, `/quota`, `/write-brief`, `/land-lot`, `/check-in` |
| `.claude/hooks/advisor_guard.py` | Example PreToolUse guard: blocks `rm`, `sudo`, `git clean`, forced pushes, edits of protected paths |
| `.claude-advisor/config.json` | The per-project configuration ([key reference](template/dot-claude-advisor/config-reference.md)) |
| `.claude-advisor/method.md` | The full rules, imported by `CLAUDE.md` |
| `.claude-advisor/templates/` | Brief, hand-back notes, handoff entry, changelog entry |
| `.claude-advisor/decisions.md`, `ledger.md`, `memory/INDEX.md`, `HANDOFF.md` | The project's state, created once, never overwritten |
| `.claude-advisor/tools/` | `quota_gauge.py`, `statusline_tap.py`, `lot_cost.py`, `gate.py`, `land.py`, `machine_free.py` |
| `.claude-advisor/settings*.example.json` | Settings that `/kickoff` proposes to merge (never merged silently) |

The installer is idempotent, dry-run by default, writes only inside the target, refuses any path
that would leave it (`..`, symlinks), and never replaces a file without a dated backup. Files that
belong to the project (config, handoff, ledger, decisions, memory) are created once and then left
alone. Backups (`NAME.bak-YYYYMMDD-HHMMSS`) stay next to the file they saved: review them, do not
commit them, delete them yourself when done.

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
- It changes nothing outside the project: no user settings, no plugins, no global hooks.
- It does not commit or push the setup: you review it first.
- It is not a sandbox. The guard and the rules lower the risk of a mistake; permissions, worktree
  isolation and your review are what actually protect the project.
- It does not make a weak test suite strong: the gate is only as good as `commands.test`.

## Limits

- Claude Code formats change between versions. Each one used here was checked against the official
  documentation on the date in [docs/claude-code-formats.md](docs/claude-code-formats.md); check
  again if something does not load.
- The lot cost reads worker transcripts from an internal Claude Code location that may move; it
  then measures quota points only.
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
gate and landing refusals, the guard and the quota maths.

## License

MIT: see [LICENSE](LICENSE). Use it, change it, share it.
