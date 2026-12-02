---
name: check-in
description: Periodic check-in of the orchestrator - quota, workers, hand-backs waiting, the user's answers - answering in one line when nothing moved. Made to run with /loop (e.g. /loop 3h /check-in).
---

Periodic check-in. Be brief: this runs every few hours.

1. `python3 .claude-advisor/tools/quota_gauge.py`.
2. Workers: any that finished since the last check-in (their "ready" or "stopped" line)? Any hand-back
   folder under `paths.handbacks` not yet reviewed? Do not poll a running worker; the harness tells
   you when it ends.
3. The user's answers since last time (conversation, `.claude-advisor/decisions.md`, answers saved
   on the tracker page and its comments when it is published): read and apply them as `/tracker`
   step 1 says. The owner may have answered from a phone hours ago: this is where it is read.
4. Then:
   - Nothing moved: answer in ONE line (time, quota line short, "nothing moved") and end the turn.
   - Something moved (an answer, a lot, a count): `/tracker`, then one or two lines.
   - A hand-back is ready: run `/land-lot <lot>`.
   - The gauge allows more workers than run and briefed work exists: launch it (model named).
   - The quota is spent or close to it: finish cleanly, `/checkpoint-project`, tell the user.
