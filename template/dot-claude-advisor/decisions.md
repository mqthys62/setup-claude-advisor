# Decisions for the user

Each question is asked once. The answer is recorded with its date and applied; nobody asks again.
Standing permissions (e.g. "push after each green landing") are recorded here too.

Format (the tracker page is built from it): keep the headings and the columns; ids are `D1`, `D2`...
never reused; one row per line; a `|` inside a cell is written `\|`. An open question has its
context in two lines, its options written `A: ...; B: ...` (each becomes a button on the page),
Claude's advice, and what happens meanwhile. An answered question moves from Open to Answered with
the date, the answer, where it came from (conversation, tracker page, page comment, this file),
then where it was applied. Verdicts on rows to test and messages saved on the tracker page are
copied below by `tracker_answers.py`; Claude fills "Applied in" and "Reply".

## Open
| # | Asked | Question | Context | Options | Advice | Meanwhile |
|---|---|---|---|---|---|---|

## Answered
| # | Answered | Question | Answer | Source | Applied in |
|---|---|---|---|---|---|

## Verdicts
| Row | Read | Saved | Verdict | Note | Applied in |
|---|---|---|---|---|---|

## Messages
| Id | Read | Saved | Message | Reply |
|---|---|---|---|---|

## Standing permissions
| Since | What may be done without asking | Limits |
|---|---|---|
