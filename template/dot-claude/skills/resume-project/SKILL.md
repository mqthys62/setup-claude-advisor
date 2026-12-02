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
4. **Tools**: `python3 .claude-advisor/tools/tools_check.py` finds the missing CLIs. It cannot see
   this session's MCP servers or skills: compare the lists it prints with your own tools
   (`mcp__<server>__...`) and skill list yourself. One line per gap ("MCP server X not loaded",
   "skill Y missing", "CLI Z absent"), before any work. A gap with an entry in `tools.trusted`
   (printed by the check): install it now with that entry's command, exactly, without asking, run
   its check, say in one line what was installed and the one thing left to the user (often: restart
   Claude Code). Elevated rights, a paid account or a system-wide change: stop and ask. Any other
   gap: reported and proposed, never installed or enabled without the user's word.
5. `/tracker`: the user's answers applied (those saved on the page included), the page rebuilt
   (and republished when configured).
6. Report in the configured language, a few lines: where we stand (ledger counts), what is waiting
   (hand-backs to review, questions to the user), the tool gaps, the next action, the number of
   workers the gauge allows.
7. If no blocking question is open, go on with the next action.
