#!/usr/bin/env python3
"""Build the project tracker: one self-contained HTML page, a VIEW of the state the kit keeps.

  tracker_build.py [--out PATH]

Reads HANDOFF.md (where we stand, next action, journal), .claude-advisor/ledger.md (requirements
and their status), .claude-advisor/decisions.md (open and answered questions, standing permissions)
and the state folder (open lots, gate records, lot costs, quota reading). Writes ONE page to
`tracker.file` (default .claude-advisor/state/tracker.html, git-ignored): no external script,
font, image or request; light and dark; readable at phone width. Sections: Home, Work, Progress,
Decisions, To test, Quota.

Nothing on the page is typed twice: edit the source files, then build again. Every value is
HTML-escaped. Dates shown come from the state; the build itself writes no clock time on the page,
so the same state gives the same page. The one thing the build records is the ledger counts, in
<paths.state>/ledger-counts.jsonl, when they changed since the last build: that is how a count that
drops is seen and said on the page.

Before writing, the page text is scanned for what must never be published (e-mail addresses,
home-folder paths, private key blocks, token-like strings): each hit is printed as a warning naming
the section, never the value. Exit 0 when written without warning, 3 when written with warnings
(do not publish), 2 on a usage error.
"""
import glob
import html
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import advisor_common as ac  # noqa: E402
import quota_gauge  # noqa: E402

LEDGER_STATES = ("proven", "to test", "deferred", "to do")
LOT_ORDER = ("running", "gate red", "waiting to land", "briefed", "landed", "closed")
CHIP = {"proven": "ok", "to test": "warn", "deferred": "mute", "to do": "todo", "other": "mute",
        "running": "run", "gate red": "bad", "waiting to land": "warn", "briefed": "todo",
        "landed": "ok", "closed": "mute"}
SECTIONS = (("home", "Home"), ("work", "Work"), ("progress", "Progress"), ("decisions", "Decisions"),
            ("totest", "To test"), ("quota", "Quota"))
PRIVATE = (
    ("an e-mail address", re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")),
    ("a home-folder path", re.compile(r"(/home/[^/\s]+|/Users/[^/\s]+|[A-Za-z]:\\+Users\\+)", re.I)),
    ("a private key block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY")),
    ("a token-like string", re.compile(r"\b(sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|xox[abprs]-[A-Za-z0-9-]{10,}"
                                       r"|AKIA[0-9A-Z]{16}|eyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]+)")),
)


# ---------- reading the markdown state ----------

def read_text(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def sections(text):
    """{lower-case '## ' heading: [lines]} for a markdown text (level-2 headings only)."""
    out, cur = {}, None
    for line in text.splitlines():
        if line.startswith("## "):
            cur = line[3:].strip().lower()
            out[cur] = []
        elif cur is not None:
            out[cur].append(line)
    return out


def find(secs, prefix):
    for k, v in secs.items():
        if k.startswith(prefix):
            return v
    return []


def clean(cell):
    return cell.replace("\\|", "|").replace("**", "").replace("`", "").strip()


def split_row(line):
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith("\\|"):
        s = s[:-1]
    return [clean(c) for c in re.split(r"(?<!\\)\|", s)]


def tables(lines):
    """Every pipe table in `lines`, as a list of row dicts keyed by the lower-case header."""
    out, i = [], 0
    while i < len(lines):
        if lines[i].strip().startswith("|") and i + 1 < len(lines) and \
                re.fullmatch(r"\|?(\s*:?-+:?\s*\|)+\s*:?-*:?\s*", lines[i + 1].strip()):
            head = [h.lower() for h in split_row(lines[i])]
            rows, i = [], i + 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = split_row(lines[i])
                cells += [""] * (len(head) - len(cells))
                if any(cells):
                    rows.append(dict(zip(head, cells)))
                i += 1
            out.append(rows)
        else:
            i += 1
    return out


def first_table(lines):
    t = tables(lines)
    return t[0] if t else []


def status_of(cell):
    s = " ".join(cell.lower().split())
    return s if s in LEDGER_STATES else "other"


def journal(lines, marker, keep=5):
    """Entries under the journal marker: [{"title", "lines"}], newest first as written."""
    if marker in "\n".join(lines):
        lines = lines[[i for i, ln in enumerate(lines) if marker in ln][0] + 1:]
    out = []
    for ln in lines:
        if ln.startswith("### "):
            out.append({"title": ln[4:].strip(), "lines": []})
        elif out and ln.strip():
            out[-1]["lines"].append(ln.strip())
    return out[:keep]


# ---------- reading the JSON state ----------

def fmt_epoch(t):
    try:
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(float(t)))
    except (TypeError, ValueError, OverflowError, OSError):
        return ""


def jsonl(path):
    rows = []
    for line in read_text(path).splitlines():
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if isinstance(r, dict):
            rows.append(r)
    return rows


def lots(root, cfg):
    """Every lot the state knows, with one status: from briefs, open lots, gate records, costs."""
    state = ac.path_in(root, cfg["paths"]["state"])
    out = {}

    def get(name):
        return out.setdefault(name, {"lot": name, "kind": "", "title": "", "since": "", "gate": "",
                                     "gate_at": "", "landed": "", "landed_at": "", "cost": None})
    for p in sorted(glob.glob(os.path.join(ac.path_in(root, cfg["paths"]["work"]), "briefs", "*.md"))):
        lot = get(os.path.splitext(os.path.basename(p))[0])
        for ln in read_text(p).splitlines():
            if ln.startswith("# "):
                lot["title"] = ln[2:].strip()
                break
    opened = ac.read_json(os.path.join(state, "lots-open.json"), {}) or {}
    for name, v in (opened.items() if isinstance(opened, dict) else []):
        lot = get(str(name))
        lot["open"] = True
        if isinstance(v, dict):
            lot["kind"] = str(v.get("kind") or "")
            lot["since"] = fmt_epoch(v.get("t0"))
    for p in sorted(glob.glob(os.path.join(ac.path_in(root, cfg["paths"]["gates"]), "*.json"))):
        rec = ac.read_json(p)
        if not isinstance(rec, dict):
            continue
        lot = get(os.path.splitext(os.path.basename(p))[0])
        lot["gate"] = "green" if rec.get("green") else "red"
        lot["gate_at"] = str(rec.get("at") or "")
        lot["landed"] = str(rec.get("landed") or "")[:8]
        lot["landed_at"] = str(rec.get("landed_at") or "")
    for r in jsonl(os.path.join(state, "lots-cost.jsonl")):
        if not r.get("lot"):
            continue
        lot = get(str(r["lot"]))
        lot["kind"] = lot["kind"] or str(r.get("kind") or "")
        lot["cost"] = r
    for lot in out.values():
        if lot["landed"]:
            lot["status"] = "landed"
        elif lot["gate"] == "red":
            lot["status"] = "gate red"
        elif lot["gate"] == "green":
            lot["status"] = "waiting to land"
        elif lot.get("open"):
            lot["status"] = "running"
        elif lot["cost"]:
            lot["status"] = "closed"
        else:
            lot["status"] = "briefed"
    return sorted(out.values(), key=lambda x: (LOT_ORDER.index(x["status"]), x["lot"]))


def record_counts(path, counts, now_stamp):
    """Append the ledger counts when they changed since the last record; return the history."""
    hist = jsonl(path)
    keys = ("proven", "to test", "deferred", "to do", "other")
    if not hist or any(hist[-1].get(k) != counts[k] for k in keys):
        row = {"at": now_stamp}
        row.update({k: counts[k] for k in keys})
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")
        hist.append(row)
    return hist


def load_state(root, cfg, now_stamp=None):
    marker = cfg["land"]["journal_marker"]
    hand = sections(read_text(os.path.join(root, "HANDOFF.md")))
    ledger = []
    for t in tables(read_text(os.path.join(root, ".claude-advisor", "ledger.md")).splitlines()):
        if t and "id" in t[0] and "status" in t[0]:
            ledger = t
            break
    for r in ledger:
        r["state"] = status_of(r.get("status", ""))
    counts = {k: 0 for k in LEDGER_STATES + ("other",)}
    for r in ledger:
        counts[r["state"]] += 1
    counts["total"] = len(ledger)
    state = ac.path_in(root, cfg["paths"]["state"])
    hist = record_counts(os.path.join(state, "ledger-counts.jsonl"), counts, now_stamp or ac.stamp())
    dec = sections(read_text(os.path.join(root, ".claude-advisor", "decisions.md")))

    q, w = cfg["quota"], cfg["workers"]
    reading = ac.read_json(ac.path_in(root, q["file"])) if q["source"] in ("statusline", "manual") else None
    if not isinstance(reading, dict):
        reading = None
    gauge = None
    if reading and isinstance(reading.get("at"), (int, float)):
        try:
            gauge = quota_gauge.compute(q, reading, quota_gauge.history(ac.path_in(root, q["history"])),
                                        reading["at"], int(w["max"]), int(w["near_reset_bonus"]),
                                        int(w["fallback"]))
        except (TypeError, ValueError, KeyError, AttributeError, ZeroDivisionError):
            gauge = None  # a malformed reading: shown as "no reading" rather than a crash
    return {
        "project": cfg.get("project") or ac.slug(cfg, root),
        "language": cfg.get("language") or "en",
        "published": bool((cfg.get("tracker") or {}).get("url")),
        "stand": first_table(find(hand, "where we stand")),
        "next": [ln for ln in find(hand, "next action") if ln.strip()],
        "journal": journal(find(hand, "journal"), marker),
        "ledger": ledger, "counts": counts, "history": hist,
        "open": first_table(find(dec, "open")),
        "answered": first_table(find(dec, "answered")),
        "standing": first_table(find(dec, "standing")),
        "lots": lots(root, cfg),
        "reading": reading, "gauge": gauge, "quota_source": q["source"],
        "costs": jsonl(os.path.join(state, "lots-cost.jsonl")),
    }


def as_of(st):
    """The newest date found in the state itself (never the clock)."""
    found = []
    for lot in st["lots"]:
        found += [lot["since"], lot["gate_at"], lot["landed_at"], str((lot["cost"] or {}).get("ended") or "")]
    if st["reading"]:
        found.append(fmt_epoch(st["reading"].get("at")))
    for r in st["open"] + st["answered"]:
        found += [r.get("asked", ""), r.get("answered", "")]
    found = [f for f in found if re.match(r"\d{4}-\d{2}-\d{2}", f or "")]
    return max(found) if found else ""


# ---------- rendering ----------

def e(x):
    return html.escape("" if x is None else str(x), quote=True)


def chip(status):
    return '<span class="chip %s">%s</span>' % (CHIP.get(status, "mute"), e(status))


def text_block(lines):
    out, items = [], []
    for ln in lines:
        s = ln.strip()
        if s.startswith(("- ", "* ")):
            items.append("<li>%s</li>" % e(clean(s[2:])))
            continue
        if items:
            out.append("<ul>%s</ul>" % "".join(items))
            items = []
        if s:
            out.append("<p>%s</p>" % e(clean(s)))
    if items:
        out.append("<ul>%s</ul>" % "".join(items))
    return "".join(out)


def card(title, body, meta=""):
    return '<div class="card"><div class="ct">%s</div>%s%s</div>' % (
        title, body, ('<div class="meta">%s</div>' % meta) if meta else "")


def bar(c):
    total = c["total"] or 1
    parts = []
    for k, cls in (("proven", "ok"), ("to test", "warn"), ("deferred", "mute"), ("to do", "todo")):
        if c[k]:
            parts.append('<span class="seg %s" style="width:%.1f%%"></span>' % (cls, 100.0 * c[k] / total))
    return '<div class="bar" role="img" aria-label="ledger progress">%s</div>' % "".join(parts)


def counts_line(c):
    pct = (100.0 * c["proven"] / c["total"]) if c["total"] else 0.0
    s = "proven %d, to test %d, deferred %d, to do %d of %d (%.0f %% proven)" % (
        c["proven"], c["to test"], c["deferred"], c["to do"], c["total"], pct)
    if c["other"]:
        s += "; %d with an unknown status" % c["other"]
    return s


def num(x):
    return x if isinstance(x, (int, float)) and not isinstance(x, bool) else 0


def dropped(hist):
    return len(hist) >= 2 and num(hist[-1].get("proven")) < num(hist[-2].get("proven"))


def drop_note(hist):
    if dropped(hist):
        return ('<div class="alert">The proven count dropped from %s to %s (recorded %s). The reason is in the '
                'journal or the ledger.</div>' % (e(hist[-2].get("proven")), e(hist[-1].get("proven")),
                                                  e(hist[-1].get("at"))))
    return ""


def answer_hint(published):
    if published:
        return "Answer with a comment on this page, e.g. <code>D3: B</code>, or in the conversation with Claude."
    return "Answer in the conversation with Claude, e.g. <code>D3: B</code>, or in decisions.md."


def render(st):
    c = st["counts"]
    when = as_of(st)
    running = [x for x in st["lots"] if x["status"] in ("running", "gate red", "waiting to land")]
    to_test = [r for r in st["ledger"] if r["state"] == "to test"]
    h = []

    # Home
    home = [drop_note(st["history"])]
    home.append(card("Waiting for you",
                     '<p><a href="#decisions">%d open decision(s)</a> &middot; <a href="#totest">%d thing(s) to test</a></p>'
                     % (len(st["open"]), len(to_test))))
    home.append(card("Progress", bar(c) + "<p>%s</p>" % e(counts_line(c))))
    if st["stand"]:
        rows = "".join("<li><b>%s</b>: %s</li>" % (e(r.get("area", "")), e(r.get("status", "")))
                       for r in st["stand"])
        home.append(card("Where we stand", "<ul>%s</ul>" % rows))
    home.append(card("Next action", text_block(st["next"]) or "<p>Not written yet.</p>"))
    home.append(card("Running", "<ul>%s</ul>" % "".join(
        "<li>%s %s</li>" % (chip(x["status"]), e(x["lot"])) for x in running) if running else "<p>Nothing running.</p>"))
    if st["journal"]:
        home.append(card("Latest", "".join(
            '<details><summary>%s</summary>%s</details>' % (e(j["title"]), text_block(j["lines"]))
            for j in st["journal"])))
    h.append(("home", "".join(home)))

    # Work
    if st["lots"]:
        items = []
        for x in st["lots"]:
            meta = []
            if x["kind"]:
                meta.append(e(x["kind"]))
            if x["since"]:
                meta.append("since " + e(x["since"]))
            if x["gate"]:
                meta.append("gate %s %s" % (e(x["gate"]), e(x["gate_at"])))
            if x["landed"]:
                meta.append("landed %s %s" % (e(x["landed"]), e(x["landed_at"])))
            if x["cost"]:
                meta.append("%s h" % e(x["cost"].get("hours")))
            items.append(card("%s %s" % (chip(x["status"]), e(x["lot"])),
                              ("<p>%s</p>" % e(x["title"])) if x["title"] else "", " &middot; ".join(meta)))
        h.append(("work", "".join(items)))
    else:
        h.append(("work", "<p>No lot yet.</p>"))

    # Progress
    prog = [drop_note(st["history"]), bar(c), "<p>%s</p>" % e(counts_line(c))]
    if len(st["history"]) > 1:
        prog.append("<details><summary>History of the counts</summary><ul>%s</ul></details>" % "".join(
            "<li>%s: proven %s, to test %s, deferred %s, to do %s</li>" % (
                e(r.get("at")), e(r.get("proven")), e(r.get("to test")), e(r.get("deferred")), e(r.get("to do")))
            for r in reversed(st["history"][-10:])))
    for r in st["ledger"]:
        meta = " &middot; ".join(e(x) for x in (r.get("proof or reason", ""), ("lot " + r["lot"]) if r.get("lot") else "") if x)
        prog.append(card("%s %s %s" % (chip(r["state"]), e(r.get("id", "")), e(r.get("requirement", ""))), "", meta))
    if not st["ledger"]:
        prog.append("<p>The ledger is empty.</p>")
    h.append(("progress", "".join(prog)))

    # Decisions
    dec = []
    if st["open"]:
        dec.append('<p class="hint">%s</p>' % answer_hint(st["published"]))
        for r in st["open"]:
            dec.append(card("%s &middot; %s" % (e(r.get("#", "")), e(r.get("question", ""))),
                            ("<p>%s</p>" % e(r["options and advice"])) if r.get("options and advice") else "",
                            "asked " + e(r.get("asked", ""))))
    else:
        dec.append("<p>No open decision.</p>")
    if st["answered"]:
        dec.append("<h3>Answered</h3>")
        for r in st["answered"][-10:]:
            meta = "answered " + e(r.get("answered", ""))
            if r.get("applied in"):
                meta += " &middot; applied in " + e(r["applied in"])
            dec.append(card("%s &middot; %s" % (e(r.get("#", "")), e(r.get("question", ""))),
                            "<p><b>%s</b></p>" % e(r.get("answer", "")), meta))
    if st["standing"]:
        dec.append("<h3>Standing permissions</h3><ul>%s</ul>" % "".join(
            "<li>%s (since %s%s)</li>" % (e(r.get("what may be done without asking", "")), e(r.get("since", "")),
                                         (", " + e(r["limits"])) if r.get("limits") else "")
            for r in st["standing"]))
    h.append(("decisions", "".join(dec)))

    # To test
    if to_test:
        h.append(("totest", "".join(card("%s %s" % (e(r.get("id", "")), e(r.get("requirement", ""))),
                                         "<p>%s</p>" % e(r.get("proof or reason", "")),
                                         e(("lot " + r["lot"]) if r.get("lot") else "")) for r in to_test)))
    else:
        h.append(("totest", "<p>Nothing to test right now.</p>"))

    # Quota
    qz = []
    g, rd = st["gauge"], st["reading"]
    if st["quota_source"] == "none":
        qz.append("<p>No quota source configured.</p>")
    elif not g:
        qz.append("<p>No quota reading yet.</p>")
    else:
        rows = ["Reading of %s" % e(fmt_epoch(rd.get("at")))]
        if "used" in g:
            rows.append("Weekly use %.0f %%" % g["used"])
        if "line" in g:
            rows.append("Line %.0f %% (target %.0f %% at the reset, %s)" % (g["line"], g["target"], e(fmt_epoch(g["reset"]))))
        if g.get("five") is not None:
            rows.append("5-hour window %.0f %%" % g["five"])
        rows.append("Workers allowed: %d (%s)" % (g["agents"], e(g["why"])))
        qz.append(card("Quota", "<ul>%s</ul>" % "".join("<li>%s</li>" % r for r in rows)))
    if st["costs"]:
        kinds = {}
        for r in st["costs"]:
            kinds.setdefault(str(r.get("kind") or "?"), []).append(r)
        lines = []
        for k in sorted(kinds):
            rs = kinds[k]
            m = [num(r["tokens"].get("mteq")) for r in rs if isinstance(r.get("tokens"), dict)
                 and num(r["tokens"].get("mteq"))]
            p = [num(r.get("weekly_points")) for r in rs if isinstance(r.get("weekly_points"), (int, float))]
            hrs = [num(r.get("hours")) for r in rs if isinstance(r.get("hours"), (int, float))]
            lines.append("<li><b>%s</b>: %d lot(s), %s, %s, %s</li>" % (
                e(k), len(rs), ("mean %.1f Mteq" % (sum(m) / len(m))) if m else "tokens n/a",
                ("mean %.1f h" % (sum(hrs) / len(hrs))) if hrs else "hours n/a",
                ("mean %.1f weekly points" % (sum(p) / len(p))) if p else "points n/a"))
        qz.append(card("Cost per kind of lot", "<ul>%s</ul>" % "".join(lines)))
    h.append(("quota", "".join(qz)))

    nav = "".join('<a href="#%s">%s</a>' % (k, e(t)) for k, t in SECTIONS)
    titles = dict(SECTIONS)
    body = "".join('<section id="%s"><h2>%s</h2>%s</section>' % (k, e(titles[k]), v) for k, v in h)
    return PAGE % {"lang": e(st["language"]), "title": e(st["project"]) + " &middot; tracker",
                   "project": e(st["project"]), "asof": ("State as of " + e(when)) if when else "No dated state yet",
                   "nav": nav, "body": body}


CSS = """
:root{--bg:#fbfbf9;--fg:#1d1d1b;--mute:#6b6b66;--card:#ffffff;--line:#e3e2dc;--ok:#1f7a4d;--warn:#a15c00;
--bad:#b3261e;--run:#1d5fb8;--todo:#5b5b8a;--chipfg:#ffffff}
@media (prefers-color-scheme:dark){:root{--bg:#161615;--fg:#ecebe6;--mute:#a3a29b;--card:#20201e;--line:#34332f;
--ok:#4cb782;--warn:#e0a03a;--bad:#ef6b62;--run:#6aa3f0;--todo:#a3a3d6;--chipfg:#111110}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
overflow-wrap:anywhere}
header{padding:16px 16px 4px}
h1{font-size:1.3rem;margin:0}
.asof{color:var(--mute);font-size:.9rem}
nav{position:sticky;top:0;z-index:1;display:flex;flex-wrap:wrap;gap:4px 14px;padding:8px 16px;background:var(--bg);
border-bottom:1px solid var(--line)}
nav a{color:var(--run);text-decoration:none;font-weight:600}
main{max-width:760px;margin:0 auto;padding:0 16px 48px}
section{padding-top:12px;scroll-margin-top:56px}
h2{font-size:1.1rem;margin:18px 0 8px}
h3{font-size:1rem;margin:16px 0 6px}
.card{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:10px 12px;margin:8px 0}
.ct{font-weight:600}
.meta{color:var(--mute);font-size:.85rem}
.card p{margin:6px 0}
ul{margin:6px 0;padding-left:20px}
.chip{display:inline-block;font-size:.75rem;font-weight:600;padding:1px 7px;border-radius:9px;color:var(--chipfg);
vertical-align:1px}
.chip.ok{background:var(--ok)}.chip.warn{background:var(--warn)}.chip.bad{background:var(--bad)}
.chip.run{background:var(--run)}.chip.todo{background:var(--todo)}.chip.mute{background:var(--mute)}
.bar{display:flex;height:12px;border-radius:6px;overflow:hidden;background:var(--line);margin:8px 0}
.seg.ok{background:var(--ok)}.seg.warn{background:var(--warn)}.seg.mute{background:var(--mute)}.seg.todo{background:var(--todo)}
.alert{border:1px solid var(--bad);color:var(--bad);border-radius:8px;padding:8px 12px;margin:8px 0;font-weight:600}
.hint{color:var(--mute)}
code{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:.9em}
details{margin:6px 0}summary{cursor:pointer}
a{color:var(--run)}
"""

PAGE = """<!doctype html>
<html lang="%(lang)s">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>%(title)s</title>
<style>""" + CSS.replace("%", "%%") + """</style>
</head>
<body>
<header><h1>%(project)s</h1><div class="asof">%(asof)s</div></header>
<nav>%(nav)s</nav>
<main>%(body)s
<p class="hint">Built from HANDOFF.md, the ledger, the decisions and the state folder. This page is a view: change those files, then build again.</p>
</main>
</body>
</html>
"""


# ---------- checks and entry point ----------

def private_hits(page):
    """[(what, section)] for each kind of private data found in the page text (values never returned)."""
    hits = []
    parts = re.split(r'<section id="([a-z]+)">', page)
    named = [("page", parts[0])] + list(zip(parts[1::2], parts[2::2]))
    for sec, chunk in named:
        text = html.unescape(re.sub(r"<[^>]+>", " ", chunk))
        for what, rx in PRIVATE:
            if rx.search(text):
                hits.append((what, sec))
    return hits


def inside(root, path):
    r, p = os.path.realpath(root), os.path.realpath(path)
    return p == r or p.startswith(r + os.sep)


def build(root, cfg, out=None, now_stamp=None):
    """Write the page; returns {"path", "warnings", "summary"} (summary: lines for Claude to report)."""
    out = out or ac.path_in(root, cfg["tracker"]["file"])
    out = out if os.path.isabs(out) else os.path.join(root, out)
    if not inside(root, out):
        raise SystemExit("the tracker is written inside the project only: " + out)
    st = load_state(root, cfg, now_stamp)
    page = render(st)
    warnings = ["possible %s in section %s: fix it in the source file before publishing" % hit
                for hit in private_hits(page)]
    os.makedirs(os.path.dirname(out), exist_ok=True)
    tmp = out + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(page)
    os.replace(tmp, out)
    hist = st["history"]
    summary = ["ledger: " + counts_line(st["counts"]),
               "open decisions: %d; to test: %d; lots running or waiting: %d" % (
                   len(st["open"]), sum(1 for r in st["ledger"] if r["state"] == "to test"),
                   sum(1 for x in st["lots"] if x["status"] in ("running", "gate red", "waiting to land")))]
    if dropped(hist):
        summary.append("the proven count DROPPED from %s to %s: say it to the user" % (
            hist[-2].get("proven"), hist[-1].get("proven")))
    return {"path": out, "warnings": warnings, "summary": summary}


def main(argv):
    out = None
    if argv[:1] == ["--out"] and len(argv) == 2:
        out = argv[1]
    elif argv:
        print(__doc__, file=sys.stderr)
        return 2
    root = ac.find_root()
    cfg = ac.load_config(root)
    r = build(root, cfg, out)
    t = cfg["tracker"]
    print("tracker written: %s" % os.path.relpath(r["path"], root))
    print("\n".join(r["summary"]))
    print("publish: %s" % ("to the recorded address" if t.get("url") and t.get("publish") == "yes"
                           else "not published (tracker.publish = %s)" % t.get("publish")))
    for w in r["warnings"]:
        print("WARNING: " + w)
    return 3 if r["warnings"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
