# The status line

One line at the bottom of Claude Code that answers, at a glance: which model, how full the
context is, what the session has cost, where the tokens went, whether the prompt cache is still
warm, and how much of the 5-hour and weekly limits is used. It is the kit's existing status line
command, `statusline_tap.py`, which also keeps the quota reading `quota_gauge.py` needs: one
command does both.

```
Opus+·high⚡ │ ctx 75% │ $3.32 (3$/h) │ tok 370k ♻72% think 30k ⤷1ag 20k $0.12 │ cache 30m │ time 1h0m │ 5h 23% ↺1h2m │ 7d 55%
```

## What each part says, and where it comes from

"Documented" means a field of the JSON document Claude Code sends to the command (listed on the
[status line page](https://code.claude.com/docs/en/statusline)). "Transcript" means the session's
transcript files: Claude Code documents where they are but says their entry format is internal
and changes between versions, so those parts are **observed, may change**; when a field is
missing, the part disappears and the rest of the line stays.

| Segment | Shows | From | Colours |
|---|---|---|---|
| `model` | display name; `+` when more than one model answered; `·low/med/high/xhigh/max`; `⚡` fast mode | documented (`model.display_name`, `effort.level`, `fast_mode`); `+` and a fast answer from the transcript | effort: grey, blue, cyan, magenta, red |
| `context` | `ctx N%` of the context window used | documented (`context_window.used_percentage`) | green, yellow from 70, red from 90 |
| `cost` | session cost and its hourly rate (after 2 minutes) | each response priced with `prices.json` (transcript); otherwise Claude Code's own estimate (`cost.total_cost_usd`) | green |
| `tokens` | fresh tokens (input + output + cache writes) and `♻` the share read from cache | transcript; without it, `prompt_cache.hit_ratio` (main conversation only) | `♻` cyan from 70 % |
| `thinking` | thinking tokens | transcript | grey |
| `agents` | `⤷N ag`: sub-agents, their tokens and cost (already inside the totals) | transcript | magenta |
| `cache` | time left before the prompt cache goes cold, `(5m)` for the 5-minute cache, `exp` when cold | documented (`prompt_cache.ttl`, `expires_at`, `warm`); otherwise the last cache write in the transcript | green, yellow under 50 %, red under 20 % |
| `duration` | `time NhNm` the session has run | documented (`cost.total_duration_ms`); otherwise the first transcript entry | |
| `limits` | `5h N%` with `↺` time to its reset; `7d N%` once the week reaches 50 % | documented (`rate_limits`, claude.ai subscribers only) | green, yellow from 70, red from 90; the week yellow, red from 90 |

## Set it up

`/kickoff` proposes it; nothing is changed in your settings without your word. By hand, in the
project's `.claude/settings.local.json` (personal, not committed), with the absolute path:

```json
{"statusLine": {"type": "command",
                "command": "python3 /ABSOLUTE/PATH/TO/PROJECT/.claude-advisor/tools/statusline_tap.py",
                "refreshInterval": 60}}
```

- **Keep your own status line**: add `--then "your previous command"`. The quota reading is still
  written, and your line is printed instead of this one.
- **Choose the parts**: in `.claude-advisor/config.json`, `statusline.segments` lists them in
  order (default: all nine). Remove a name to hide it; `"color": false` prints plain text.
- **Narrow terminal**: Claude Code passes the width in `COLUMNS`; the least useful parts are left
  out first (time, sub-agents, thinking, cache...) so the line is not cut.
- **Windows**: Claude Code runs the command through Git Bash, or PowerShell when Git Bash is
  absent; write the path with forward slashes (`C:/Users/...`). The command must start a
  Python 3 your machine has.
- **Blank line?** The folder must be trusted (the trust dialog), and `claude --debug` logs the
  command's errors. This script itself always prints something and exits 0.

## Prices

`.claude-advisor/prices.json` holds the Claude API list prices per million tokens (base input,
5-minute and 1-hour cache writes, cache reads, output, fast mode where offered, and the higher
Haiku 5.5 prices for prompts over 100,000 tokens), copied from the
[official pricing page](https://platform.claude.com/docs/en/about-claude/pricing) on the date in
the file. A model id is matched to an entry by its name (`claude-opus-5-5` to `opus-5-5`, a dated
id such as `claude-opus-4-20250514` to `opus-4`). If one response comes from a model the table
does not know, the line shows Claude Code's own figure instead of a partial sum. Not included:
Batch, data residency (1.1x) and partner-cloud prices. A subscription is not billed per token:
the figure is what the same work would cost at list price.

Edit it freely; a kit update replaces it (with a dated backup), so keep your own copy elsewhere and
point `statusline.prices` at it.

## The lesson: a status line must stay cheap

The first version of this line asked one process to load every transcript file of the session
whole, at each refresh, to add up the tokens. On a long session with many sub-agents the files
reached several gigabytes; the process took about 10 GB of memory and froze the machine. A status
line runs after every answer and on a timer, so whatever it costs is paid all the time. The
script is built so that cannot happen again:

- **Never a whole file in memory.** Files are read in chunks of 1 MB, line by line; only lines that
  carry a `usage` are parsed. A line longer than 4 MB is skipped, never held.
- **Only what was appended.** A small cache per session (byte offset and running totals per
  file) in the project's git-ignored state folder, `.claude-advisor/state/statusline/`, written
  atomically (temporary file, then rename). The next refresh starts where the last one stopped.
- **A budget per refresh**: `statusline.budget_ms` (default 200 ms) and `budget_mb` (default
  64 MB). Over budget, the reading stops where it is and continues at the next refresh; until it
  has caught up, the parts that need the totals are left out and the line still prints.
- **Counted once.** One API response is written as several transcript lines with the same usage;
  a response is counted once by its request id (observed field `requestId`, else the message id),
  also across files.
- **A truncated or replaced file restarts its count** (its size went down, or its first bytes or
  identity changed).
- **Only the expected files.** The transcript path must be absolute, named `<session id>.jsonl`,
  without `..`; sub-agent files are the `*.jsonl` under the folder of the same name (observed
  layout), no link followed, never outside it.
- **Never a crash, never raw input.** Any error prints the short line (`model | week N % | 5 h N %`)
  and exits 0. Text from the input (a model name) loses every control character before it is
  printed: no escape sequence from a file or a document reaches the terminal.

Measured on a 160 MB synthetic transcript: about 0.05 s and 25 MB of memory per refresh while
catching up, then about 0.02 s.
