---
name: land-lot
description: Review, gate and land one worker's hand-back - the orchestrator's checklist. Use when a worker reports "<lot> ready".
argument-hint: "[lot]"
---

Land lot $ARGUMENTS, in this order. Stop at the first failure and say which step failed.

1. **Read** `<paths.handbacks>/$ARGUMENTS/notes.md` whole: done, proofs, not done, doubts. A claim
   without its command and result is "unprobed" until the gate proves it.
2. **Review the diff yourself**, whole: scope as briefed, tests first and hostile cases present, no
   secret, no protected path, no unrelated change, changelog wording plain and true. Anything
   unclear or out of scope: send it back to the worker (SendMessage to the same agent) with precise
   questions, and stop here.
3. **Machine**: `python3 .claude-advisor/tools/machine_free.py` if the suite is heavy.
4. **Gate**: `python3 .claude-advisor/tools/gate.py $ARGUMENTS`. RED: send the output back to the
   worker; the lot is never landed red. Report the red to the user with its output if it blocks.
5. **Dry run**: `python3 .claude-advisor/tools/land.py $ARGUMENTS --entry <handback>/entry.md`.
   Refused: read why (head moved: gate again; staged files that are not ours: ask the user).
6. **Land**: the same command with `--apply`. Push only if `land.push` is `always` or the user said so.
7. **Close the lot**: `python3 .claude-advisor/tools/lot_cost.py end $ARGUMENTS`; ledger rows that
   moved (with their proof) unless the lot already carried them; `HANDOFF.md` next action.
   The gate tree stays for inspection: list it for removal (`git worktree remove <path>`) once the
   user agrees; never delete it by pattern. A ledger row the user must see working moves to
   `to test` (with what to try and where), not to `proven`.
8. **Tracker**: `/tracker` (answers saved on the page read and applied; rebuilt, republished when
   configured; a count that dropped is said).
9. **Tell the user**, short, in the configured language: landed (commit), proofs (gate counts),
   what to test by hand, questions, the ledger counts before and after.
