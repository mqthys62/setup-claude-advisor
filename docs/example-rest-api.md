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
> 8. Push: ask each time. State docs: HANDOFF.md, CHANGELOG.md.

The user corrects one thing ("push after each green landing is fine"). Claude writes the config,
records the standing permission in `decisions.md`, runs the build and the suite once (`142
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
> pushed. **Proofs**: gate green on each head, 151 then 154 tests passed. Ledger: 2 proven, 0
> deferred, 0 to do (was 0 / 0 / 2). **To test**: `GET /books?limit=5`, then follow `next`.
> **Question**: a `limit` above 100 is refused with 400; clamp it to 100 instead?

## 5. Later

- `/loop 3h /check-in` while the user is away: each check-in says "nothing moved" in one line
  until a hand-back arrives.
- Before closing: `/checkpoint-project`. Next morning: `/resume-project`.
- `python3 .claude-advisor/tools/lot_cost.py stats` after a few lots says what a "backend" lot
  usually costs, which sizes the next week's plan.
