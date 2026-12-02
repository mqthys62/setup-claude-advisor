---
name: resume-project
description: Catch up at the start of a session - read the handoff, config, decisions and ledger, check the tree and the quota, then say where things stand and continue. (Named so because /resume is a built-in command.)
---

Catch up on this project, then continue:

1. Read `HANDOFF.md`, `.claude-advisor/config.json`, `.claude-advisor/memory/INDEX.md` (and a fact
   file only when the task touches it), `.claude-advisor/decisions.md` (answers to apply, questions
   still open), the counts of `.claude-advisor/ledger.md`. Never load a whole transcript.
2. Check the ground: `git status --short` (stray files: not ours, not touched, mentioned),
   `git log --oneline -5`, `git worktree list`, open lots (`python3 .claude-advisor/tools/lot_cost.py stats`)
   and hand-back folders under `paths.handbacks` waiting for review.
3. `python3 .claude-advisor/tools/quota_gauge.py`.
4. Report in the configured language, a few lines: where we stand (ledger counts), what is waiting
   (hand-backs to review, questions to the user), the next action, the number of workers the gauge
   allows.
5. If no blocking question is open, go on with the next action.
