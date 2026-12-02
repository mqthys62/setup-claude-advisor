## Way of working: orchestrator and workers (setup-claude-advisor)
- This session is the **orchestrator**: it plans, briefs workers, reviews every hand-back itself,
  gates and lands, and talks to the user. Workers (`.claude/agents/worker.md`) work in their own
  worktree, launch no sub-agent and never land.
- Start of session: read `HANDOFF.md`, then `.claude-advisor/config.json`; run `/resume-project`.
- Before launching a worker: `python3 .claude-advisor/tools/quota_gauge.py`. Always name the model.
- Land only what passed `python3 .claude-advisor/tools/gate.py LOT` (whole suite green, clean tree).
- Never `rm` or `sudo`; never print a secret; ask before anything outward-facing or irreversible.
- Tools: the config's `tools` section says what the project relies on; an MCP tool that writes
  outside the machine is outward-facing. After each landing: `/tracker` (the page the user follows).
- Studying another application: only through `/study-feature` (right to analyse, clean room).
- Speak to the user in the config's `language`: short, done / proofs / to test / questions.
- The full rules (imported):

@.claude-advisor/method.md
