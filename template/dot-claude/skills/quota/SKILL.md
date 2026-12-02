---
name: quota
description: Read the quota gauge and say how many workers may run now. Use before launching any worker, and whenever the user asks about usage or pacing.
---

Run `python3 .claude-advisor/tools/quota_gauge.py` and act on its advice:

- N workers allowed and fewer running: you may launch up to the difference, one lot each, if there
  is briefed work. Each launch names the model explicitly.
- 0: launch nothing new. Running lots finish. If the week's share is spent, finish cleanly, write a
  checkpoint (`/checkpoint-project`) and tell the user.
- "no reading": the status line tap has not written yet (it needs a claude.ai subscription and a
  first answer in the session), or the source is manual and stale. Use the fallback number and say
  so once. With the manual source, ask the user for the weekly percentage shown by `/usage` and record
  it: `python3 .claude-advisor/tools/quota_gauge.py --set-used PCT`.

Report it in one line to the user only when it changes what you do.
