---
name: kickoff
description: Set up the orchestrator way of working in this project - short interview with the user, fill .claude-advisor/config.json, check the commands, propose the settings. Run once after install.py, or again to change the answers.
disable-model-invocation: true
---

Set this project up for the orchestrator way of working. The files are already installed
(`.claude-advisor/`, `.claude/agents/`, `.claude/skills/`, the block in `CLAUDE.md`). Steps:

1. **Look first, ask second.** Read `.claude-advisor/config.json`, `CLAUDE.md`, the README, the
   build files (package.json, pyproject.toml, Makefile, go.mod, Cargo.toml, build.gradle...), the CI
   config, `git log --oneline -15`, `git remote -v`. Guess every answer you can.

2. **Interview, one message, numbered, with your guesses filled in** so the user only corrects:
   1. Project name, and in one line what it is.
   2. The command that runs the WHOLE test suite; the build or compile-check command; a setup
      command for a fresh checkout (install dependencies), if any; how to run a filtered subset.
   3. Definition of done for a lot (e.g. "suite green, changelog line, seen working in X").
   4. The language to talk in.
   5. Maximum workers at once (default 2) and their model (default opus); the scout's model.
   6. Quota: is this a claude.ai subscription (Pro, Max...)? Weekly target at the reset (default 95 %:
      near 100 uses the whole week, lower keeps a margin for the user's own use). If no status line
      reading is possible: the weekly reset day and time, for the manual source.
   7. Constraints: paths never to edit (secrets, generated, vendored), actions always to ask about,
      processes during which no heavy job may run, anything else.
   8. Push after each green landing: always, ask each time, never? Which docs record state and
      must move with each lot (HANDOFF.md always; CHANGELOG.md? a feature list?)
   Ask at most one follow-up round. Unanswered: keep the default and say so.

3. **Write the answers** into `.claude-advisor/config.json` (keep its keys; the meaning of each is
   in `.claude-advisor/config-reference.md`). Put the worker's and scout's models into the `model:`
   line of `.claude/agents/worker.md` and `.claude/agents/scout.md`. Record each answer that is a
   standing permission (e.g. push) in `.claude-advisor/decisions.md` with today's date (`date`).

4. **Check the commands for real**, once each, in the main checkout (they must not modify tracked
   files): build, then test. Note the counts. A red is reported with its output; do not fix the
   project now unless the user asks. If they are heavy, run `python3 .claude-advisor/tools/machine_free.py`
   first.

5. **Propose the settings, never apply them silently.** Show the user, as a diff, what you would
   merge into `.claude/settings.json` from `.claude-advisor/settings.example.json` (guard hook,
   SessionStart quota line, deny rules, `worktree.baseRef`), and into `.claude/settings.local.json`
   from `.claude-advisor/settings.local.example.json` (the status line tap with this machine's
   absolute path; the allow rule for the hand-back folder). Back up any file you change first
   (`cp FILE FILE.bak-YYYYMMDD-HHMMSS`), merge without dropping the user's keys, validate the JSON
   with `python3 -m json.tool`. If the user already has a status line, chain it with `--then`.

6. **Seed the state docs**: `HANDOFF.md` (where we stand, next action), `.claude-advisor/ledger.md`
   (the explicit list "done" is counted against: from the README, issues, a spec, or the user's
   words; ask if none exists), `.claude-advisor/memory/INDEX.md` (one line per fact learnt now).

7. **Gauge once**: `python3 .claude-advisor/tools/quota_gauge.py`.

8. **Report** in the configured language, short: what was set, what was checked (with counts),
   what was not (and why), the questions left. Suggest the periodic check-in: `/loop <checkin_hours>h /check-in`.

Do not commit. The user decides when the setup is committed.
