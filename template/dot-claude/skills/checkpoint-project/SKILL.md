---
name: checkpoint-project
description: Save the project's state before a pause or at the end of a block of work - handoff, memory, decisions, ledger - so a fresh session can resume without context. (Named so because /checkpoint is a built-in alias of /rewind.)
---

Make a full checkpoint (run `date` first for the times):

1. `HANDOFF.md`: the "where we stand" table, the ledger counts, the next action precise enough for a
   session with no context, a journal entry under the journal marker if something landed or was
   decided since the last one. Keep the file short: move old entries out.
2. `.claude-advisor/memory/`: one file per new durable fact (a user preference, a trap, where
   something lives), one line each in `INDEX.md`. Correct or remove a fact that turned out wrong.
3. `.claude-advisor/decisions.md`: new questions for the user, in decision mode (method, section
   12: context, options `A: ...; B: ...`, advice, meanwhile), answers received and where they were
   applied, replies to the page's verdicts and messages.
4. `.claude-advisor/ledger.md`: statuses that moved, with their proof; the three counts.
5. Running workers: list them with their lot and what they wait for. Nothing important left only in
   a temp folder or in this conversation.
6. `git status --short`: say what is uncommitted and whose it is. Commit the state docs only if the
   user's standing permissions allow it (decisions.md); never commit another session's files.
7. Summarise in 3 to 5 lines, in the configured language: what was saved, the next step.
