#!/usr/bin/env python3
"""Status line: keeps the quota reading for quota_gauge.py and prints the session's status line.

Claude Code runs the status line command with a JSON document on stdin (fields documented on
code.claude.com/docs/en/statusline). This script:
1. copies only the rate-limit numbers (never anything else: no token, no account data) into the
   project's quota file, for quota_gauge.py;
2. prints one line, segments chosen in the config's `statusline` section (default: all):
     model+·effort⚡ │ ctx N% │ $cost ($/h) │ tok N ♻N% think N ⤷N ag N $x │ cache Nm │ time NhNm │ 5h N% ↺NhNm │ 7d N%
   Most of it comes from the documented stdin fields. Tokens, thinking, sub-agents, the
   several-models mark and the per-model cost come from the session's transcript files, whose
   layout is internal to Claude Code (observed, may change): when a field is absent, that part
   disappears.

Transcripts can be huge (gigabytes on a long session with many sub-agents). A refresh never loads
a whole file: it reads line by line from where the previous refresh stopped (a small cache per
session in the project's git-ignored state folder: byte offset and running totals per file),
within a time and size budget. Over budget, the detail parts are left out until the reading has
caught up, and the line still prints. A truncated or replaced file restarts its count. On any
error: the short line ("<model> | week N % | 5 h N %"). The exit code is always 0.

  statusline_tap.py                 print the line
  statusline_tap.py --then CMD      also pipe the same JSON to your previous status line
                                    command and print its output instead of ours

Configure it in .claude/settings.local.json (personal, not committed), with the absolute path:
  {"statusLine": {"type": "command", "command": "python3 /abs/path/.claude-advisor/tools/statusline_tap.py"}}
"""
import datetime
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import time
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import advisor_common as ac  # noqa: E402

SEGMENTS = ("model", "context", "cost", "tokens", "thinking", "agents", "cache", "duration", "limits")
JOINED = ("thinking", "agents")      # printed next to the previous segment, with a space
DROP_ORDER = ("duration", "agents", "thinking", "cache", "tokens", "cost", "limits", "context")
CHUNK = 1 << 20                      # bytes read at a time
MAX_LINE = 4 << 20                   # a longer transcript line is skipped, never held whole
IDS_PER_FILE = 5000                  # request ids kept per file, to count a response once
MAX_SUBFILES = 2000
CACHE_VERSION = 1

COL = {"R": "\033[0m", "DIM": "\033[90m", "D": "\033[2;37m", "BOLD": "\033[1m", "GRN": "\033[32m",
       "YLW": "\033[33m", "RED": "\033[31m", "CYN": "\033[36m", "MAG": "\033[35m", "BLU": "\033[34m"}
EFFORT = {"low": ("DIM", "low"), "medium": ("BLU", "med"), "high": ("CYN", "high"),
          "xhigh": ("MAG", "xhigh"), "max": ("RED", "max")}


# ---------- the quota reading (the tap's first job) ----------

def extract(doc, now=None):
    """The reading kept from a status line document, or None when it has no rate limits."""
    rl = (doc or {}).get("rate_limits") or {}
    if not isinstance(rl, dict):
        return None
    out = {"at": time.time() if now is None else now, "source": "statusline"}
    for window in ("five_hour", "seven_day"):
        w = rl.get(window) or {}
        if not isinstance(w, dict):
            continue
        pct, reset = w.get("used_percentage"), w.get("resets_at")
        if num(pct) is not None:
            out[window] = {"used_percentage": float(pct),
                           "resets_at": reset if num(reset) is not None else None}
    return out if ("five_hour" in out or "seven_day" in out) else None


def project_root(doc):
    here = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    if os.path.isfile(os.path.join(here, ac.CONFIG_REL)):
        return here
    start = get(doc, "workspace.project_dir")
    start = start if isinstance(start, str) else doc.get("cwd")
    return ac.find_root(start if isinstance(start, str) else None)


# ---------- small helpers ----------

def num(x):
    """A finite number, or None (booleans and strings are not numbers here)."""
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return None
    return x if math.isfinite(x) else None


def count(x):
    v = num(x)
    return int(v) if v is not None and v > 0 else 0


def get(doc, path):
    for k in path.split("."):
        if not isinstance(doc, dict):
            return None
        doc = doc.get(k)
    return doc


def clean(s, n=40):
    """Text from the input, without any control or format character, cut to n characters."""
    if not isinstance(s, str):
        return ""
    return "".join(ch for ch in s if unicodedata.category(ch)[0] != "C")[:n]


def fmt_tok(t):
    if t >= 1000000:
        return "%.1fM" % (t / 1e6)
    return "%dk" % (t // 1000) if t >= 1000 else str(t)


def fmt_span(s):
    s = max(0, int(s))
    h, m = s // 3600, (s % 3600) // 60
    return "%dh%dm" % (h, m) if h else "%dm" % m


def epoch(ts):
    if not isinstance(ts, str) or not ts:
        return None
    try:
        d = datetime.datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=datetime.timezone.utc)
    return d.timestamp()


# ---------- prices (a data file the user can edit) ----------

PRICE_KEYS = ("input", "cache_write_5m", "cache_write_1h", "cache_read", "output")


def load_prices(path):
    doc = ac.read_json(path, {}) if path else {}
    out = []
    for e in (doc.get("models") if isinstance(doc, dict) else None) or []:
        if not isinstance(e, dict) or not isinstance(e.get("match"), str) or not e["match"]:
            continue
        if any(num(e.get(k)) is None or e[k] < 0 for k in PRICE_KEYS):
            continue
        rx = re.compile(r"(^|[^a-z0-9])" + re.escape(e["match"].lower())
                        + r"(-\d{8})?(-v\d+(:\d+)?)?($|[\[@:])")
        out.append((len(e["match"]), rx, e))
    out.sort(key=lambda t: -t[0])  # the longest match wins: opus-5-5 before opus-5
    return out


def price_for(prices, model):
    m = (model or "").lower()
    for _, rx, e in prices:
        if rx.search(m):
            return e
    return None


def cost_of(p, inp, out, cr, cw, c1h, c5m, fast):
    """USD for one response. Cache writes split 1 h / 5 min when the usage says so, else 5 min."""
    r = p
    lp = p.get("long_prompt")
    if isinstance(lp, dict) and num(lp.get("over")) is not None and inp + cr + cw > lp["over"]:
        r = dict(p, **{k: lp[k] for k in PRICE_KEYS if num(lp.get(k)) is not None})
    i, o, w5, w1, rd = (r[k] for k in ("input", "output", "cache_write_5m", "cache_write_1h", "cache_read"))
    f = p.get("fast")
    if fast and isinstance(f, dict) and num(f.get("input")) and num(f.get("output")) is not None and i:
        k = f["input"] / i  # the cache multipliers apply on top of the fast price
        i, o, w5, w1, rd = f["input"], f["output"], w5 * k, w1 * k, rd * k
    w1t, w5t = (c1h, c5m) if c1h + c5m > 0 else (0, cw)
    return (inp * i + out * o + cr * rd + w1t * w1 + w5t * w5) / 1e6


# ---------- transcripts: incremental, bounded ----------

def transcript_of(doc):
    """The main transcript, only if it looks like what Claude Code documents: an absolute
    <session-id>.jsonl path, no '..', a regular file. Anything else: no transcript parts."""
    p, sid = doc.get("transcript_path"), doc.get("session_id")
    if not isinstance(p, str) or not p.endswith(".jsonl") or not os.path.isabs(p):
        return None
    if ".." in re.split(r"[\\/]", p) or "\0" in p:
        return None
    if isinstance(sid, str) and sid and os.path.basename(p) != sid + ".jsonl":
        return None
    return p if os.path.isfile(p) else None


def sub_files(main):
    """Sub-agent transcripts: *.jsonl under <transcript without .jsonl>/ (observed layout),
    tool-results left out, no link followed, never outside that folder."""
    base = main[:-len(".jsonl")]
    if not os.path.isdir(base) or os.path.islink(base):
        return []
    real = os.path.realpath(base) + os.sep
    out = []
    for dp, dns, fns in os.walk(base):
        dns[:] = sorted(d for d in dns if d != "tool-results" and not os.path.islink(os.path.join(dp, d)))
        for fn in sorted(fns):
            f = os.path.join(dp, fn)
            if fn.endswith(".jsonl") and not os.path.islink(f) and os.path.isfile(f) \
                    and os.path.realpath(f).startswith(real):
                out.append(f)
                if len(out) >= MAX_SUBFILES:
                    return out
    return out


def new_entry(sub):
    return {"sub": sub, "off": 0, "skip": False, "ident": None, "n": 0, "fresh": 0, "reads": 0,
            "think": 0, "cost": 0.0, "unpriced": 0, "fast": 0, "models": [], "ids": [],
            "first_ts": "", "l1h": "", "l5m": "", "pending": None}


def add_row(ent, row):
    """Add one response's figures to a file's (or the session's) totals."""
    ent["n"] += 1
    for k in ("fresh", "reads", "think", "cost", "unpriced", "fast"):
        ent[k] += row[k]
    if row["model"] and row["model"] not in ent["models"] and len(ent["models"]) < 10:
        ent["models"].append(row["model"])
    for k in ("l1h", "l5m"):
        ent[k] = row[k] or ent[k]


def identity(path, st, length):
    with open(path, "rb") as f:
        head = f.read(length)
    return [st.st_dev, st.st_ino, length, hashlib.sha1(head).hexdigest()]


def same_file(path, st, ent):
    """False when the file was truncated or replaced since the cache was written."""
    ident = ent.get("ident")
    if not ident:
        return ent.get("off", 0) == 0
    if st.st_size < ent.get("off", 0) or st.st_size < ident[2]:
        return False
    return identity(path, st, ident[2]) == ident


def take(line, ent, seen, prices):
    """Count one transcript line (observed layout, may change)."""
    want_ts = not ent["sub"] and not ent["first_ts"]
    if b'"usage"' not in line and not (want_ts and b'"timestamp"' in line):
        return  # most lines (tool results, text) are not even parsed
    try:
        o = json.loads(line)
    except ValueError:
        return
    if not isinstance(o, dict):
        return
    ts = o.get("timestamp") if isinstance(o.get("timestamp"), str) else ""
    if want_ts and ts:
        ent["first_ts"] = ts[:40]
    msg = o.get("message")
    if o.get("type") != "assistant" or not isinstance(msg, dict) or not isinstance(msg.get("usage"), dict):
        return
    key = o.get("requestId") or msg.get("id") or o.get("uuid")
    key = key[:100] if isinstance(key, str) and key else None
    pend = ent["pending"]
    if key and pend and pend["key"] == key:
        row = row_of(msg, ts, ent["sub"], prices)  # a later line of the same response: final counts
        pend["row"] = row or pend["row"]
        return
    if key and key in seen:  # already counted, here or in another file
        return
    row = row_of(msg, ts, ent["sub"], prices)
    if row is None:
        return
    commit(ent)
    if key:
        seen.add(key)
        ent["pending"] = {"key": key, "row": row}
    else:
        add_row(ent, row)


def row_of(msg, ts, sub, prices):
    u = msg["usage"]
    inp, out = count(u.get("input_tokens")), count(u.get("output_tokens"))
    cr, cw = count(u.get("cache_read_input_tokens")), count(u.get("cache_creation_input_tokens"))
    cc = u.get("cache_creation") if isinstance(u.get("cache_creation"), dict) else {}
    c1h, c5m = count(cc.get("ephemeral_1h_input_tokens")), count(cc.get("ephemeral_5m_input_tokens"))
    if inp + out + cr + cw == 0:
        return None
    fast = u.get("speed") == "fast"
    model = clean(msg.get("model"), 80)
    p = price_for(prices, model)
    return {"fresh": inp + out + cw, "reads": cr, "think": count(get(u, "output_tokens_details.thinking_tokens")),
            "fast": 1 if fast else 0, "model": model, "unpriced": 0 if p else 1,
            "cost": cost_of(p, inp, out, cr, cw, c1h, c5m, fast) if p else 0.0,
            "l1h": ts[:40] if ts and not sub and c1h else "",
            "l5m": ts[:40] if ts and not sub and (c5m or (cw and not c1h)) else ""}


def commit(ent):
    """The pending response is final once another one starts: add it, remember its id."""
    pend = ent["pending"]
    if pend:
        add_row(ent, pend["row"])
        ent["ids"].append(pend["key"])
        if len(ent["ids"]) > IDS_PER_FILE:
            del ent["ids"][:len(ent["ids"]) - IDS_PER_FILE]
        ent["pending"] = None


def read_more(path, ent, seen, prices, budget, deadline):
    """Read from ent['off'] on, whole lines only, within `budget` bytes and the deadline.
    Returns the bytes read. Memory held: one chunk plus at most one line."""
    used = 0
    max_line = min(MAX_LINE, max(budget, 1))
    with open(path, "rb") as f:
        f.seek(ent["off"])
        tail = b""
        while used < budget and time.monotonic() < deadline:
            chunk = f.read(min(CHUNK, budget - used))
            if not chunk:
                break
            used += len(chunk)
            data, start = tail + chunk, 0
            while True:
                i = data.find(b"\n", start)
                if i < 0:
                    break
                if ent["skip"]:
                    ent["skip"] = False  # the end of a line too long to keep
                else:
                    take(data[start:i], ent, seen, prices)
                start = i + 1
            tail = data[start:]
            ent["off"] = f.tell() - len(tail)
            if len(tail) >= max_line:  # a giant line: dropped, its end skipped
                ent["off"], tail, ent["skip"] = f.tell(), b"", True
    return used


def scan(main, cache, prices, budget_bytes, budget_s):
    """Bring the per-file totals up to date. True when every file was read to its end."""
    deadline = time.monotonic() + budget_s
    files = [main] + sub_files(main)
    entries = cache.setdefault("files", {})
    for path in files:
        try:
            if path in entries and not same_file(path, os.stat(path), entries[path]):
                del entries[path]  # truncated or replaced: its count restarts
        except OSError:
            continue
    seen = set()
    for e in entries.values():
        seen.update(e["ids"])
        if e["pending"]:
            seen.add(e["pending"]["key"])
    complete, left = True, budget_bytes
    for path in files:
        ent = entries.setdefault(path, new_entry(path != main))
        try:
            st = os.stat(path)
            if ent["off"] >= st.st_size:
                continue
            if left <= 0 or time.monotonic() >= deadline:
                complete = False
                continue
            if not ent["ident"]:
                ent["ident"] = identity(path, st, min(st.st_size, 64))
            left -= read_more(path, ent, seen, prices, left, deadline)
            if ent["off"] < os.stat(path).st_size:
                complete = False
        except OSError:
            continue
    cache["complete"] = complete
    return complete


def totals(cache):
    t = {"fresh": 0, "reads": 0, "think": 0, "cost": 0.0, "unpriced": 0, "fast": 0, "models": set(),
         "nsub": 0, "subfresh": 0, "subcost": 0.0, "subunpriced": 0, "first_ts": "", "l1h": "", "l5m": ""}
    for e in cache.get("files", {}).values():
        if e["pending"]:  # the last response so far counts too (its final line may still come)
            e = dict(e, models=list(e["models"]))  # a copy: the cache keeps it pending
            add_row(e, e["pending"]["row"])
        for k in ("fresh", "reads", "think", "cost", "unpriced", "fast"):
            t[k] += e[k]
        t["models"].update(e["models"])
        if e["sub"]:
            t["nsub"] += 1 if e["n"] else 0
            t["subfresh"] += e["fresh"]
            t["subcost"] += e["cost"]
            t["subunpriced"] += e["unpriced"]
        else:
            for k in ("first_ts", "l1h", "l5m"):
                t[k] = e[k] or t[k]
    return t


def load_cache(path, main):
    c = ac.read_json(path, None) if path else None
    if not isinstance(c, dict) or c.get("v") != CACHE_VERSION or c.get("main") != main \
            or not isinstance(c.get("files"), dict):
        return {"v": CACHE_VERSION, "main": main, "files": {}}
    c["files"] = {p: e for p, e in c["files"].items() if valid_entry(e)}
    return c


ROW_KEYS = {"fresh": int, "reads": int, "think": int, "cost": float, "unpriced": int, "fast": int,
            "model": str, "l1h": str, "l5m": str}


def valid_entry(e):
    """A cache entry is used only if every field has the type this script wrote (else re-read)."""
    if not isinstance(e, dict) or set(e) != set(new_entry(False)):
        return False
    entry_keys = {k: t for k, t in ROW_KEYS.items() if k != "model"}
    for k, kind in dict(entry_keys, n=int, off=int, first_ts=str).items():
        v = e.get(k)
        if isinstance(v, bool) or not isinstance(v, (int, float) if kind in (int, float) else kind):
            return False
    if not isinstance(e["sub"], bool) or not isinstance(e["skip"], bool) or e["off"] < 0:
        return False
    if not (isinstance(e["models"], list) and all(isinstance(m, str) for m in e["models"])
            and isinstance(e["ids"], list) and all(isinstance(i, str) for i in e["ids"])):
        return False
    if e["ident"] is not None and not (isinstance(e["ident"], list) and len(e["ident"]) == 4
                                       and isinstance(e["ident"][2], int)):
        return False
    pend = e["pending"]
    if pend is None:
        return True
    row = pend.get("row") if isinstance(pend, dict) else None
    return (isinstance(pend.get("key"), str) and isinstance(row, dict) and set(row) == set(ROW_KEYS)
            and all(isinstance(row[k], (int, float) if t in (int, float) else t)
                    and not isinstance(row[k], bool) for k, t in ROW_KEYS.items()))


# ---------- the line ----------

class Painter:
    def __init__(self, on):
        self.on = on

    def __call__(self, colour, text):
        return (COL[colour] + text + COL["R"]) if self.on else text


def render(doc, cfg, root, now=None):
    now = time.time() if now is None else now
    sl = cfg.get("statusline") if isinstance(cfg.get("statusline"), dict) else {}
    segs = sl.get("segments") if isinstance(sl.get("segments"), list) else SEGMENTS
    wanted = [s for s in segs if s in SEGMENTS]
    c = Painter(sl.get("color", True) is not False)

    t = detail = None
    main = transcript_of(doc) if set(wanted) - {"context", "limits"} else None
    if main:
        sid = doc.get("session_id")
        cache_path = None
        if root and isinstance(sid, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,100}", sid):
            folder = sl.get("cache") if isinstance(sl.get("cache"), str) else ".claude-advisor/state/statusline"
            cache_path = os.path.join(ac.path_in(root, folder), sid + ".json")
        prices_rel = sl.get("prices") if isinstance(sl.get("prices"), str) else ".claude-advisor/prices.json"
        prices = load_prices(ac.path_in(root, prices_rel) if root else "")
        cache = load_cache(cache_path, main)
        budget_mb = num(sl.get("budget_mb")) or 64
        budget_ms = num(sl.get("budget_ms")) or 200
        complete = scan(main, cache, prices, int(budget_mb * (1 << 20)), budget_ms / 1000.0)
        if cache_path:
            try:
                ac.write_json(cache_path, cache)  # atomic: temporary file, then rename
            except OSError:
                pass
        t = totals(cache)
        detail = t if complete else None  # partial totals are never shown

    dur = num(get(doc, "cost.total_duration_ms"))
    dur = dur / 1000.0 if dur is not None else None
    if dur is None and t and epoch(t["first_ts"]) is not None:
        dur = now - epoch(t["first_ts"])

    seg = {}
    s = c("BOLD", clean(get(doc, "model.display_name")) or "?")
    if detail and len(detail["models"]) > 1:
        s += c("DIM", "+")
    eff = EFFORT.get(get(doc, "effort.level")) if isinstance(get(doc, "effort.level"), str) else None
    if eff:
        s += c(eff[0], "·" + eff[1])
    if get(doc, "fast_mode") is True or (detail and detail["fast"]):
        s += c("YLW", "⚡")
    seg["model"] = s

    pct = num(get(doc, "context_window.used_percentage"))
    if pct is not None:
        p = int(pct)
        seg["context"] = c("DIM", "ctx") + " " + c("RED" if p >= 90 else "YLW" if p >= 70 else "GRN", "%d%%" % p)

    if detail and not detail["unpriced"] and detail["cost"] > 0:
        cost = detail["cost"]
    else:  # a model missing from the price table, or reading not caught up: Claude Code's figure
        cost = num(get(doc, "cost.total_cost_usd"))
    if cost is not None:
        s = c("GRN", "$%.2f" % cost)
        if dur and dur > 120 and cost > 0:
            s += " " + c("D", "(%.0f$/h)" % (cost / (dur / 3600)))
        seg["cost"] = s

    hit = None
    if detail and detail["reads"] + detail["fresh"] > 0:
        hit = detail["reads"] * 100 // (detail["reads"] + detail["fresh"])
    elif num(get(doc, "prompt_cache.hit_ratio")) is not None:
        hit = int(get(doc, "prompt_cache.hit_ratio") * 100)
    parts = [c("DIM", "tok") + " " + fmt_tok(detail["fresh"])] if detail else []
    if hit is not None:
        parts.append(c("CYN" if hit >= 70 else "DIM", "♻%d%%" % hit))
    if parts:
        seg["tokens"] = " ".join(parts)
    if detail and detail["think"]:
        seg["thinking"] = c("DIM", "think") + " " + fmt_tok(detail["think"])
    if detail and detail["nsub"]:
        s = c("MAG", "⤷%dag %s" % (detail["nsub"], fmt_tok(detail["subfresh"])))
        if not detail["subunpriced"]:
            s += " " + c("DIM", "$%.2f" % detail["subcost"])
        seg["agents"] = s

    ttl = exp = None
    pc = doc.get("prompt_cache") if isinstance(doc.get("prompt_cache"), dict) else None
    if pc and pc.get("caching_observed") is True:
        ttl = {"1h": 3600, "5m": 300}.get(pc.get("ttl"), 300)
        exp = num(pc.get("expires_at")) if pc.get("warm") is not False else None
        exp = now if exp is None else exp
    elif t and (epoch(t["l1h"]) or epoch(t["l5m"])):
        ttl = 3600 if epoch(t["l1h"]) else 300
        exp = epoch(t["l1h"] or t["l5m"]) + ttl
    if ttl:
        left = exp - now
        if left <= 0:
            seg["cache"] = c("DIM", "cache") + " " + c("RED", "exp")
        else:
            p = left * 100 / ttl
            txt = "%dm" % (left // 60) if left >= 60 else "%ds" % left
            seg["cache"] = (c("DIM", "cache") + " " + c("GRN" if p >= 50 else "YLW" if p >= 20 else "RED", txt)
                            + (c("DIM", "(5m)") if ttl == 300 else ""))

    if dur is not None:
        seg["duration"] = c("DIM", "time") + " " + fmt_span(dur)

    p5 = num(get(doc, "rate_limits.five_hour.used_percentage"))
    p7 = num(get(doc, "rate_limits.seven_day.used_percentage"))
    if p5 is not None and p5 >= 0:
        s = c("DIM", "5h") + " " + c("RED" if p5 >= 90 else "YLW" if p5 >= 70 else "GRN", "%d%%" % p5)
        reset = num(get(doc, "rate_limits.five_hour.resets_at"))
        if reset is not None and reset > now:
            s += " " + c("DIM", "↺" + fmt_span(reset - now))
        if p7 is not None and p7 >= 50:  # the week is shown once it matters
            s += c("DIM", " │ ") + c("DIM", "7d") + " " + c("RED" if p7 >= 90 else "YLW", "%d%%" % p7)
        seg["limits"] = s

    shown = [k for k in wanted if k in seg]
    width = os.environ.get("COLUMNS", "")
    if width.isdigit() and int(width) > 4:  # Claude Code passes the width; keep 4 columns spare
        for k in DROP_ORDER:
            if visible(assemble(shown, seg, c)) <= int(width) - 4:
                break
            if k in shown:
                shown.remove(k)
    return assemble(shown, seg, c)


def assemble(keys, seg, c):
    out = ""
    for k in keys:
        if out:
            out += " " if k in JOINED else c("DIM", " │ ")
        out += seg[k]
    return out


def visible(s):
    s = re.sub(r"\033\[[0-9;]*m", "", s)
    return sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1 for ch in s)


def short_line(doc, reading):
    """The line printed when anything goes wrong: plain text, documented fields only."""
    bits = []
    model = clean(get(doc, "model.display_name"))
    if model:
        bits.append(model)
    if reading and "seven_day" in reading:
        bits.append("week %.0f %%" % reading["seven_day"]["used_percentage"])
    if reading and "five_hour" in reading:
        bits.append("5 h %.0f %%" % reading["five_hour"]["used_percentage"])
    return " | ".join(bits)


def main(argv):
    raw = sys.stdin.buffer.read(4 << 20).decode("utf-8", "replace")
    try:
        doc = json.loads(raw)
    except ValueError:
        doc = {}
    doc = doc if isinstance(doc, dict) else {}
    reading, root, cfg = None, None, ac.merge(ac.DEFAULTS, {})
    try:
        reading = extract(doc)
        root = project_root(doc)
        cfg = ac.load_config(root)
        if reading:
            ac.write_json(ac.path_in(root, cfg["quota"]["file"]), reading)
    except BaseException:  # no project or an unreadable config: the line still prints
        pass
    try:
        text = render(doc, cfg, root)
    except BaseException:  # a status line never crashes
        text = short_line(doc, reading)
    if "--then" in argv and argv.index("--then") + 1 < len(argv):
        cmd = argv[argv.index("--then") + 1]
        try:
            r = subprocess.run(cmd, shell=True, input=raw, capture_output=True, text=True, timeout=10)
            text = r.stdout.rstrip("\n") or text
        except (OSError, subprocess.SubprocessError):
            pass
    try:  # UTF-8 whatever the console's own encoding
        sys.stdout.buffer.write((text + "\n").encode("utf-8", "replace"))
        sys.stdout.flush()
    except (OSError, ValueError, AttributeError):
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
