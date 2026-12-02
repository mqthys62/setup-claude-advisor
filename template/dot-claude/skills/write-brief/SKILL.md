---
name: write-brief
description: Write a worker brief for one lot from the brief template, then launch the worker with the right model. Use when delegating a change to a worker.
argument-hint: "[lot] [what it should do]"
---

Write the brief for lot $ARGUMENTS.

1. Gauge first (`/quota`): if no worker may start, write the brief anyway and say it waits.
2. Copy `.claude-advisor/templates/brief.md` to `<paths.work>/briefs/<lot>.md` and fill every section.
   The worker knows only what the brief says: the goal and why, what is known or ruled out, the exact
   files to read, the scope and what is out of scope, tests first with hostile inputs, the base commit
   (`git rev-parse HEAD`), the hand-back folder as an absolute path (`paths.handbacks` expanded), when
   to stop and tell. Short: one screen if possible. No secret in it.
3. Re-read it as a stranger would: could a fresh agent do the lot from it alone? Fix what is missing.
4. Launch: the `worker` sub-agent, model named explicitly (`models.worker` of the config), in the
   background, with a prompt of one line: "Your brief is <absolute path>: read it whole and follow it."
5. Record the cost start: `python3 .claude-advisor/tools/lot_cost.py start <lot> <kind> --agent <id>`
   (kind: a word such as backend, frontend, docs, data, release).
6. End your turn or go on with other work; never wait in a loop. The harness tells you when the
   worker ends.
