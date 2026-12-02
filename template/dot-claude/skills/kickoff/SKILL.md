---
name: kickoff
description: Set up the orchestrator way of working in this project - short interview with the user, fill .claude-advisor/config.json, check the commands, propose the settings. Run once after install.py, or again to change the answers.
disable-model-invocation: true
---

Set this project up for the orchestrator way of working. The files are already installed
(`.claude-advisor/`, `.claude/agents/`, `.claude/skills/`, the block in `CLAUDE.md`). Steps:

1. **Look first, ask second.** Read `.claude-advisor/config.json`, `CLAUDE.md`, the README, the
   build files (package.json, pyproject.toml, Makefile, go.mod, Cargo.toml, build.gradle...), the CI
   config, `git log --oneline -15`, `git remote -v`. Guess every answer you can.
   **Take stock of the tools this session really has**: MCP servers (your tools named
   `mcp__<server>__...`; for each, whether it only reads or also writes outside the machine), skills
   (your skill list), sub-agent types, `.mcp.json` if the project has one (names only: never print
   its values), and the CLIs on PATH that matter for this project (`command -v` each: the version
   control host's CLI, the test runner, linter, formatter, container tool, package manager...).

2. **Interview, one message, numbered, with your guesses filled in** so the user only corrects:
   1. Project name, and in one line what it is.
   2. The command that runs the WHOLE test suite; the build or compile-check command; a setup
      command for a fresh checkout (install dependencies), if any; how to run a filtered subset.
   3. Definition of done for a lot (e.g. "suite green, changelog line, seen working in X").
   4. The language to talk in.
   5. Maximum workers at once (default 2) and their model (default opus); the scout's model.
   6. Quota: is this a claude.ai subscription (Pro, Max...)? Weekly target at the reset (default 95 %:
      near 100 uses the whole week, lower keeps a margin for the user's own use). If no status line
      reading is possible: the weekly reset day and time, for the manual source.
   7. Constraints: paths never to edit (secrets, generated, vendored), actions always to ask about,
      processes during which no heavy job may run, anything else.
   8. Push after each green landing: always, ask each time, never? Which docs record state and
      must move with each lot (HANDOFF.md always; CHANGELOG.md? a feature list?)
   9. Tools the project relies on (your proposal from step 1): which MCP servers (what each is for,
      which ones write outward), which skills, which CLIs. Proposed here; step 7 installs only what `tools.trusted` lists.
      And: will this project study an existing application or tool to understand or reproduce a
      feature? If yes, propose REA (an MCP server for local analysis of binaries, JavaScript/Electron
      apps, .NET assemblies and websites; see `/study-feature`).
   10. The tracker page (one page to follow the project from a phone, rebuilt at each landing):
      keep it as a local file only, or also publish it as a private page on the user's account,
      where he can also answer decisions and give verdicts with buttons (read at each step)?
   Ask at most one follow-up round. Unanswered: keep the default and say so.

3. **Write the answers** into `.claude-advisor/config.json` (keep its keys; the meaning of each is
   in `.claude-advisor/config-reference.md`). Put the worker's and scout's models into the `model:`
   line of `.claude/agents/worker.md` and `.claude/agents/scout.md`. Record each answer that is a
   standing permission (e.g. push) in `.claude-advisor/decisions.md` with today's date (`date`).
   The tools go into the `tools` section (`mcp_servers` with `name`, `for`, `writes_outward`;
   `skills` and `clis` with `name`, `for`); the tracker answer into `tracker.publish` (`yes` / `no`).
   A yes to studying an application adds to `mcp_servers`: `{"name": "rea", "for": "study an
   existing application locally (/study-feature)", "writes_outward": false, "needs": ["node",
   "npx"]}`. REA is on the shipped trusted list (`tools.trusted`), so step 7 installs it without
   asking. Its own setup does it (never `.mcp.json`): it registers the server for the user in his
   Claude Code configuration, installs its skill, backs up what it edits. It needs npm and Node.js
   22.x (22.23.4 or later), 24.x (24.22.1 or later) or 26.12.1 and later; native binaries also need
   an analysis provider (Hopper, Ghidra, IDA or Kuna), which the trusted command does not install:
   a commercial one is the user's choice and licence, so ask.
   The trusted list itself (`tools.trusted`) changes only when the user names an entry, with its
   official source (repository and package) and its install command.
   Sub-agent tools, by least privilege: the worker is installed with no MCP tool
   (`disallowedTools: Agent, Artifact, mcp__*`) and the scout with a read-only list. When a worker or
   the scout needs a server, propose the change in its `.md` file (the scout: add
   `mcp__<server>__*` to its `tools` line; the worker: in `disallowedTools`, replace `mcp__*` by
   `mcp__<server>` for each server it must not use, outward-writing ones first) and apply it only
   with the user's yes. A project-scope MCP server is
   proposed as a `.mcp.json` diff (example: `.claude-advisor/mcp.example.json`, secrets as
   `${VAR}` from the environment), never written silently.

4. **Check the commands for real**, once each, in the main checkout (they must not modify tracked
   files): build, then test. Note the counts. A red is reported with its output; do not fix the
   project now unless the user asks. If they are heavy, run `python3 .claude-advisor/tools/machine_free.py`
   first.

5. **Propose the settings, never apply them silently.** Show the user, as a diff, what you would
   merge into `.claude/settings.json` from `.claude-advisor/settings.example.json` (guard hook,
   SessionStart quota line, deny rules, `worktree.baseRef`), and into `.claude/settings.local.json`
   from `.claude-advisor/settings.local.example.json` (the status line with this machine's
   absolute path: model, context, cost, tokens, prompt cache, limits, and the quota reading; the
   allow rule for the hand-back folder). Back up any file you change first
   (`cp FILE FILE.bak-YYYYMMDD-HHMMSS`), merge without dropping the user's keys, validate the JSON
   with `python3 -m json.tool`. If the user already has a status line, ask: replace it, or keep it
   with `--then "<their command>"` (the quota is still read). Parts he does not want go out of
   `statusline.segments` in the config.

6. **Seed the state docs**: `HANDOFF.md` (where we stand, next action), `.claude-advisor/ledger.md`
   (the explicit list "done" is counted against: from the README, issues, a spec, or the user's
   words; ask if none exists), `.claude-advisor/memory/INDEX.md` (one line per fact learnt now).

7. **Gauge once**: `python3 .claude-advisor/tools/quota_gauge.py`; **check the tools**:
   `python3 .claude-advisor/tools/tools_check.py`, and install, without asking, each missing tool
   that has an entry in `tools.trusted`: its `install` command exactly, then its `check`; one line
   on what was installed and the one thing left to the user (`after`, e.g. restart Claude Code);
   elevated rights, a paid account or a system-wide change: stop and ask; **build the tracker**:
   `/tracker`.

8. **Report** in the configured language, short: what was set, what was checked (with counts),
   what was not (and why), the questions left. Suggest the periodic check-in: `/loop <checkin_hours>h /check-in`.

Do not commit. The user decides when the setup is committed.
