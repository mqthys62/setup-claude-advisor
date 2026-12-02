# Worked example: a small REST API

A fictional project, `bookshelf-api`: a Python web service that stores books and loans, with a
`pytest` suite. The user wants pagination on `GET /books` and a fix for loans that can be returned
twice. Two workers at most.

## 1. Install and kickoff

```sh
python3 ~/setup-claude-advisor/install.py ~/code/bookshelf-api            # dry run: read the list
python3 ~/setup-claude-advisor/install.py ~/code/bookshelf-api --apply
cd ~/code/bookshelf-api && claude                                         # then: /kickoff
```

Claude reads `pyproject.toml` and the CI file, then asks once, with its guesses:

> 1. Project: bookshelf-api, "a REST service for books and loans". 2. Whole suite: `pytest -q`;
> build: `python -m compileall -q src`; setup: `pip install -e .[test]`; filtered: `pytest -q -k`.
> 3. Done = suite green + changelog line. 4. Language: English. 5. Two workers, opus; scout sonnet.
> 6. Subscription, target 95 % at the reset. 7. Protected: `.env`, `migrations/` (generated).
> 8. Push: ask each time. State docs: HANDOFF.md, CHANGELOG.md. 9. Tools: CLIs `git`, `pytest`,
> `ruff`, the code host's CLI; MCP servers in this session: an issue tracker (writes outward) and
> a documentation lookup (read-only); no project skill yet. 10. Tracker page: local only, or also
> published as a private page?

The user corrects one thing ("push after each green landing is fine") and says yes to the
published tracker. Claude writes the config (the `tools` section marks the issue tracker
`writes_outward: true`; the worker keeps no MCP tool, the scout gets the documentation lookup),
records the standing permissions in `decisions.md`, runs the build and the suite once (`142
passed`), proposes the settings diff, and seeds the ledger from the open issues:

| Id | Requirement | Status |
|---|---|---|
| B1 | `GET /books` paginates (`limit`, `cursor`) | to do |
| L1 | A loan cannot be returned twice | to do |

## 2. Gauge, brief, launch

```
$ python3 .claude-advisor/tools/quota_gauge.py
quota: weekly 31 % used, line 44 % (41 % of the week gone, 99 h left), 5 h window 12 %,
reading 2 min old -> 2 worker(s): under the line
```

`/write-brief b1 paginate GET /books` produces `.claude-advisor/work/briefs/b1.md`: the why (issue
link), base commit, files to read (`src/routes/books.py`, `tests/test_books.py`), scope (the route
and its tests; no change to the storage layer), tests first (default page, `limit=0`, `limit=10000`,
a forged cursor, a cursor from a deleted book), hand-back folder. Same for `l1`. Two workers start
with `model: opus`, each in its own worktree.

## 3. Hand-backs

The `b1` worker ends with `b1 ready`. Its folder holds `notes.md`:

> Done: cursor pagination (opaque base64 id), `limit` 1..100. Proofs: `pytest -q -k books` ->
> 23 passed. Not done: total count header (out of scope). Doubts: should `limit` above 100 be
> clamped or refused? I refuse with 400.

The orchestrator reads the notes and the diff, agrees with the 400 (and records the choice in
`decisions.md` as a question for the user, with its advice), then:

```
$ python3 .claude-advisor/tools/gate.py b1
setup  exit 0
build  exit 0
test   exit 0  151 passed in 4.10s
b1: gate GREEN on 3f2a91c0; tree .claude-advisor/state/gates/b1-3f2a91c0
$ python3 .claude-advisor/tools/land.py b1 --entry ~/.claude-advisor-work/bookshelf-api/handbacks/b1/entry.md --apply
landed b1 as 7c01d2e b1: paginate GET /books with limit and cursor
pushed
```

The `l1` worker's gate is red: `test_concurrent_returns` fails in the whole suite (it passed in the
worker's filtered probe, which did not include the concurrency tests). The lot goes back with the
output; nothing is landed. The second attempt is green and lands on top of `b1` (the gate ran on
the new head).

## 4. Report to the user

> **Done**: pagination on `GET /books` (B1) and double returns refused (L1), both landed and
> pushed. **Proofs**: gate green on each head, 151 then 154 tests passed. Ledger: 1 proven, 1 to
> test, 0 deferred, 0 to do (was 0 / 0 / 0 / 2). **To test**: `GET /books?limit=5`, then follow
> `next` (B1 stays "to test" until you say it works). **Question D1**: a `limit` above 100 is
> refused with 400 (A: keep refusing; B: clamp it to 100; advice A, clients see their mistake;
> meanwhile nothing waits on it). Tracker page updated: you can answer there.

After each landing `/land-lot` ran `/tracker`: the page shows B1 under "To test", D1 under
"Decisions", both lots as landed, and the quota line. The first publish happened once, after the
user's yes; the address went into `tracker.url`, and each later build updates that same page. It
was published with the store the answering layer needs, so the user answers from a phone: on D1
he taps **A** and saves; on B1 he taps **so-so** with the note "next link drops the filter". An
hour later the periodic check-in reads the page's saved answers (`tracker_answers.py`): D1 moves to
"Answered" with the date and "tracker page", Claude applies nothing new (A is the current
behaviour) and writes "kept as is, test_limit_over_100" in "Applied in"; the B1 verdict lands in
the Verdicts table, Claude briefs a fix lot and writes "fix lot books-3 briefed" there. The rebuilt
page shows both replies under the answers. Had he chosen an option that pushes or publishes,
Claude would have asked once in the conversation before doing it.

## 5. Later

- `/loop 3h /check-in` while the user is away: each check-in says "nothing moved" in one line
  until a hand-back arrives, then lands it and rebuilds the tracker.
- Next session, `/resume-project` says in one line that `ruff` is not on PATH on this machine,
  before any work; Claude does not install it, the user does.
- Old loans live in files written by the library's own retired desktop tool, whose source is lost.
  The user answers yes to "study an existing application" (the tool is the library's own: the right
  to analyse is recorded in `decisions.md`). REA is on the trusted list: Claude installs it with
  its scripted setup, checks it, and asks only for a restart of Claude Code. The user then types
  `/study-feature the loan file format of the old desktop tool, to import old loans`. Claude reads
  the tool's binary and sample files without running it, writes its evidence in
  `.claude-advisor/study/loan-format/evidence.md` (git-ignored), then `docs/specs/loan-format.md`:
  field order, sizes, the date encoding (seen in 12 samples), one flag still unknown. A worker gets
  that spec and the samples' expected values, writes `import_old_loans` with its tests, and never
  sees the study folder.
- Before closing: `/checkpoint-project`. Next morning: `/resume-project`.
- `python3 .claude-advisor/tools/lot_cost.py stats` after a few lots says what a "backend" lot
  usually costs, which sizes the next week's plan.
