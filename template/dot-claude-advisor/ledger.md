# Ledger: what "done" is counted against

One row per thing the project must do. The Status cell holds one of four words, nothing else:
- **proven**: with its proof in the next cell (test name, gate, or what was seen working and where);
- **to test**: landed, waiting for the user to see it working; the next cell says what to try and
  where (the tracker lists these under "To test"); it becomes proven with the user's word;
- **deferred**: with the reason and who decided;
- **to do**.
A row moves to proven only with its proof. The counts are not typed here: `tools/tracker_build.py`
computes them (and prints them); report them at each step and say when one drops.
Format: one row per line; a `|` inside a cell is written `\|`.

| Id | Requirement | Status | Proof or reason | Lot |
|---|---|---|---|---|
| R1 | (example) `GET /items` returns the items, paginated | to do | | |
