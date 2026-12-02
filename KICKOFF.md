# Kickoff: set a project up (instructions for Claude)

You were asked to read this file and set a project up with setup-claude-advisor. Do this, in order.
Talk to the user in their language from the first message.

1. **Target.** The project is the current working directory unless the user named another. It
   should be a git repository; if it is not, say so and ask before running `git init`.

2. **Dry run, then install.** Run
   `python3 <this repository>/install.py <project>` and show the user the summary (files created,
   files that would be replaced after a backup, the CLAUDE.md block). Then, with their go:
   `python3 <this repository>/install.py <project> --apply`. Never edit the installer's refusals
   away: a refused path is reported to the user.

3. **Interview and configure.** Follow `.claude/skills/kickoff/SKILL.md` in the project (the
   `/kickoff` skill): look before asking, one numbered message of questions with your guesses filled
   in, write `.claude-advisor/config.json`, check the test and build commands once, propose (never
   silently apply) the settings, seed `HANDOFF.md` and the ledger, take stock of the tools the
   session has (MCP servers, skills, CLIs) and record the ones the project relies on, build the
   tracker page (published only if the user says yes).
   If `/kickoff` is not offered in this session, read that SKILL.md file and follow it directly.

4. **Report.** What was installed, what was checked with its counts, what was not, the questions left.
   Do not commit: the user reviews and commits the setup.

What this does NOT do: it changes no user-level setting (`~/.claude/`), installs no plugin, commits
nothing, pushes nothing, and writes only inside the project (the hand-back folder of
`paths.handbacks` is created later, by workers, when the first lot is handed back).
