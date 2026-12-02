# Working on setup-claude-advisor itself

This file is for a session that changes the kit. It is never installed into a target project:
what a target gets is `template/` (its `CLAUDE.md` block is `template/CLAUDE.block.md`).

## What this repository is
A kit that sets up an orchestrator + workers way of working with Claude Code in any project:
`install.py` copies `template/` into a target, then `/kickoff` configures it with the user.

## Layout
- `install.py`: the installer. `KICKOFF.md`: instructions for a session that installs the kit.
- `template/`: what is installed (`dot-claude/` becomes `.claude/`, `dot-claude-advisor/` becomes
  `.claude-advisor/`): agents, skills, hook, config, method, state templates, tools, `prices.json`.
- `docs/`: the method's reasons, guides (tools, tracker, status line, study), the worked example,
  `claude-code-formats.md`.
- `tests/`: unittest, standard library only. `README.md` and `README.fr.md`.

## Test (whole suite, before every hand-back)
`python3 -m unittest discover -s tests`

## Invariants
- Python standard library only, in the tools, the installer and the tests.
- The installer is dry-run by default, idempotent (a second `--apply` changes nothing), writes
  only inside the target, refuses paths that leave it, backs up with a date before replacing.
  The project's own files (config, handoff, ledger, decisions, memory) are created once only.
  No change may break the two-runs test.
- Nothing project-specific: no product, person, machine, path, address or key from any real
  project. Before handing back, search the whole tree for the forbidden words the owner keeps and
  report every hit with its reason or fix.
- Every Claude Code format (front matter, settings, hooks, MCP, artifacts...) is checked in the
  official documentation, not from memory, and listed in `docs/claude-code-formats.md` with the
  page and the date; what could not be verified is said there.
- `template/dot-claude-advisor/config.json` equals `DEFAULTS` in `advisor_common.py` (tested).
- English for everything Claude reads and for code; French only in `README.fr.md`. The two
  READMEs keep the same sections and say the same things.
- `install.py` stays offline: it runs no network command. Tools on the trusted list
  (`tools.trusted`) are installed by Claude in a target session (kickoff, resume), never here.
- Keep it small: a newcomer reads the whole kit in fifteen minutes. One mechanism over options.
- Never `rm` or `sudo`; nothing outward-facing (push, publish) without the owner's word.
