# Lot LOT (area): one line saying what changes for the user

You are a worker sub-agent. You launch no sub-agent. You write nothing in the shared tree except
your hand-back folder.

## Why
Two or three sentences: the user's request or the ledger row, and why now.

## Known, ruled out
- What is already established (with where it is proven).
- What was tried and failed, so you do not try it again.

## Base and tree
Base commit: SHA (main as of DATE). Work in your own worktree on branch `LOT`, started from that
base (check with `git log -1`; if your worktree started elsewhere, `git checkout -b LOT SHA`).

## Read first
- `path/one` (whole), `path/two` (section X only). Nothing else unless the task needs it.

## To do
1. Tests first: the expected behaviour, then hostile inputs (empty, huge, malformed, forged id,
   path escaping its folder, concurrent calls) as the area calls for.
2. The change, smallest that makes the tests pass.
3. Changelog line (plain words, for the day it ships), docs rows that move.

## Tools
The tools of your definition, plus (name each, or "none"): MCP servers you may use, read-only
unless said otherwise; skills; CLIs. Nothing that writes outside the machine.

## Out of scope
What not to touch, even if tempting. A problem met there goes into notes.md, not into the diff.

## Rules
Filtered probes only (`commands.probe` of the config); the whole suite is the orchestrator's gate.
No bulk delete, no `sudo`, no secret printed, no push, no merge. A refused action is reported, never
worked around. Stop and tell (in notes.md, then end your turn) if: the base is not what this brief
says, the task needs something out of scope, or a fact here turns out wrong.

## Hand-back
Folder `<paths.handbacks>/LOT/`, in the form of `.claude-advisor/templates/handback-notes.md`:
notes.md, diff.patch (`git diff --binary SHA` of your branch), list.txt (`git diff --name-status
--no-renames SHA`), sha256.txt (of each file of the folder), commit-msg.txt (no attribution lines),
entry.md (`{T}` for the time). End your turn with one line: `LOT ready` (or `LOT stopped: why`).
