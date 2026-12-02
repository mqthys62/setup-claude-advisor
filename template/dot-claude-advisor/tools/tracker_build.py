#!/usr/bin/env python3
"""Build the project tracker: one self-contained HTML page, a VIEW of the state the kit keeps.

  tracker_build.py [--out PATH] [--static]

Reads HANDOFF.md (where we stand, next action, journal), .claude-advisor/ledger.md (requirements
and their status), .claude-advisor/decisions.md (open and answered questions, standing permissions)
and the state folder (open lots, gate records, lot costs, quota reading). Writes ONE page to
`tracker.file` (default .claude-advisor/state/tracker.html, git-ignored): no external script,
font, image or request; light and dark; readable at phone width. Sections: Home, Work, Progress,
Decisions, To test, Quota.

With `tracker.answers` on (the default) the page also carries its answering layer: option buttons
and a note on each open decision, a verdict (ok / so-so / no) and a note on each row to test, and a
"message to Claude" box. They stay hidden, and the page reads exactly as without them, unless the
page is opened where its small shared store is available (a page published with the store
capability, see docs/tracker.md); the owner's saved answers are read back by tracker_answers.py.
`--static` (or `tracker.answers` false) builds the page without that layer: no script at all.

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
VERDICTS = ("ok", "so-so", "no")
ITEM_ID = re.compile(r"[A-Za-z0-9._-]{1,40}")   # decision and ledger ids usable as store keys
# What the page asks of its host when published with the answering layer (passed by /tracker to the
# Artifact tool on the first publish): a store only the artifact's own owner writes and that only
# editors and the owner read, plus who is viewing (to show the controls to the owner only).
CAPABILITIES = {"db": {"rules": [{"path": "", "read": "admin", "write": "owner"}]}, "user": {}}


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


def answers_cfg(cfg):
    t = cfg.get("tracker") or {}
    try:
        n = max(100, min(int(t.get("note_max", 1500)), 4000))
    except (TypeError, ValueError):
        n = 1500
    return {"on": t.get("answers", True) is True, "max": n}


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
        "verdicts": first_table(find(dec, "verdicts")),
        "messages": first_table(find(dec, "messages")),
        "answers": answers_cfg(cfg),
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
    for r in st["verdicts"] + st["messages"]:
        found.append(r.get("read", ""))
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


def options_of(cell):
    """[(letter, text)] from an options cell written `A: text; B: text`; [] when it is not in that form."""
    out = []
    for part in (cell or "").split(";"):
        m = re.match(r"\s*([A-Z])\s*[:)]\s*(.+?)\s*$", part)
        if not m:
            return []
        out.append((m.group(1), m.group(2)))
    return out if len(out) >= 2 and len({k for k, _ in out}) == len(out) else []


def short(text, n=48):
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[:n - 1] + "\u2026"


def answer_box(kind, item, choices, nmax):
    """The answering controls of one decision or row to test: hidden unless the page's store is there."""
    if not ITEM_ID.fullmatch(item or ""):
        return ""
    key = ("d-" if kind == "decision" else "t-") + item
    btns = "".join('<button type="button" class="opt" data-choice="%s" aria-pressed="false">%s</button>'
                   % (e(c), e(t)) for c, t in choices)
    return ('<div class="ans" data-key="%(k)s" data-kind="%(kind)s" data-item="%(i)s" hidden>'
            '<div class="edit"><div class="opts" role="group" aria-label="%(lab)s">%(b)s</div>'
            '<label for="n-%(k)s">Note (optional)</label>'
            '<textarea id="n-%(k)s" rows="2" maxlength="%(m)d"></textarea>'
            '<div class="row"><button type="button" class="save">Save</button>'
            '<span class="state" aria-live="polite"></span></div></div>'
            '<p class="saved"></p></div>') % {
        "k": e(key), "kind": e(kind), "i": e(item), "b": btns, "m": nmax,
        "lab": e(("Options for " if kind == "decision" else "Verdict on ") + item)}


def message_box(nmax):
    return ('<div class="card msg" id="message" hidden><div class="ct">Message to Claude</div>'
            '<p class="meta">Read at Claude\'s next step (each landing, each check-in): this is not a live chat.</p>'
            '<div class="edit"><label for="msg-new">Your message</label>'
            '<textarea id="msg-new" rows="3" maxlength="%d"></textarea>'
            '<div class="row"><button type="button" class="send">Send</button>'
            '<span class="state" aria-live="polite"></span></div></div>'
            '<ul class="pending" id="msg-pending"></ul></div>') % nmax


def page_data(st):
    """What the script needs, as JSON safe inside a <script> element: limits and Claude's replies."""
    replies = {}
    for r in st["verdicts"]:
        if ITEM_ID.fullmatch(r.get("row", "")):
            replies["t-" + r["row"]] = {"at": r.get("saved", ""), "read": r.get("read", ""),
                                        "text": r.get("applied in", "")}
    for r in st["messages"]:
        if re.fullmatch(r"m-[A-Za-z0-9-]{1,60}", r.get("id", "")):
            replies[r["id"]] = {"at": r.get("saved", ""), "read": r.get("read", ""), "text": r.get("reply", "")}
    data = json.dumps({"max": st["answers"]["max"], "replies": replies}, ensure_ascii=True, sort_keys=True)
    return data.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def answer_hint(published):
    if published:
        return "Answer with a comment on this page, e.g. <code>D3: B</code>, or in the conversation with Claude."
    return "Answer in the conversation with Claude, e.g. <code>D3: B</code>, or in decisions.md."


def decision_body(r, live, nmax):
    """An open decision: context, Claude's advice first, the options, what happens meanwhile."""
    body = []
    if r.get("context"):
        body.append("<p>%s</p>" % e(r["context"]))
    if r.get("advice"):
        body.append("<p><b>Advice</b>: %s</p>" % e(r["advice"]))
    opts = options_of(r.get("options") or r.get("options and advice") or "")
    if r.get("options"):
        body.append("<ul>%s</ul>" % "".join("<li><b>%s</b>: %s</li>" % (e(k), e(v)) for k, v in opts)
                    if opts else "<p>%s</p>" % e(r["options"]))
    elif r.get("options and advice"):
        body.append("<p>%s</p>" % e(r["options and advice"]))
    if r.get("meanwhile"):
        body.append('<p class="meta">Meanwhile: %s</p>' % e(r["meanwhile"]))
    if live:
        body.append(answer_box("decision", r.get("#", ""), [(k, short(k + " \u00b7 " + v)) for k, v in opts], nmax))
    return "".join(body)


def verdict_line(v):
    if not v:
        return ""
    s = "Your verdict (%s): %s" % (v.get("read", ""), v.get("verdict", ""))
    if v.get("note"):
        s += ", " + v["note"]
    out = '<p class="meta">%s</p>' % e(s)
    if v.get("applied in"):
        out += "<p><b>Claude</b>: %s</p>" % e(v["applied in"])
    return out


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
    live, nmax = st["answers"]["on"], st["answers"]["max"]
    dec.append('<p class="hint" id="answer-hint">%s</p>' % answer_hint(st["published"]))
    if st["open"]:
        for r in st["open"]:
            dec.append(card("%s &middot; %s" % (e(r.get("#", "")), e(r.get("question", ""))),
                            decision_body(r, live, nmax), "asked " + e(r.get("asked", ""))))
    else:
        dec.append("<p>No open decision.</p>")
    if live:
        dec.append(message_box(nmax))
    if st["answered"]:
        dec.append("<h3>Answered</h3>")
        for r in st["answered"][-10:]:
            meta = "answered " + e(r.get("answered", ""))
            if r.get("source"):
                meta += " &middot; " + e(r["source"])
            if r.get("applied in"):
                meta += " &middot; applied in " + e(r["applied in"])
            dec.append(card("%s &middot; %s" % (e(r.get("#", "")), e(r.get("question", ""))),
                            "<p><b>%s</b></p>" % e(r.get("answer", "")), meta))
    if st["messages"]:
        dec.append("<h3>Messages</h3>")
        for r in st["messages"][-10:]:
            dec.append(card(e(r.get("message", "")),
                            ("<p><b>Claude</b>: %s</p>" % e(r["reply"])) if r.get("reply") else "",
                            "read " + e(r.get("read", ""))))
    if st["standing"]:
        dec.append("<h3>Standing permissions</h3><ul>%s</ul>" % "".join(
            "<li>%s (since %s%s)</li>" % (e(r.get("what may be done without asking", "")), e(r.get("since", "")),
                                         (", " + e(r["limits"])) if r.get("limits") else "")
            for r in st["standing"]))
    h.append(("decisions", "".join(dec)))

    # To test
    if to_test:
        last = {}
        for v in st["verdicts"]:
            last[v.get("row", "")] = v
        h.append(("totest", "".join(card("%s %s" % (e(r.get("id", "")), e(r.get("requirement", ""))),
                                         "<p>%s</p>" % e(r.get("proof or reason", "")) + verdict_line(last.get(r.get("id")))
                                         + (answer_box("test", r.get("id", ""), [(v, v) for v in VERDICTS], nmax)
                                            if live else ""),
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
    tail = ""
    if st["answers"]["on"]:
        tail = '<script type="application/json" id="tracker-data">%s</script>\n<script>%s</script>\n' % (
            page_data(st), ANSWER_JS)
    return PAGE % {"lang": e(st["language"]), "title": e(st["project"]) + " &middot; tracker",
                   "project": e(st["project"]), "asof": ("State as of " + e(when)) if when else "No dated state yet",
                   "nav": nav, "body": body, "tail": tail}


CSS = """
:root{--bg:#fbfbf9;--fg:#1d1d1b;--mute:#6b6b66;--card:#ffffff;--line:#e3e2dc;--ok:#1f7a4d;--warn:#a15c00;
--bad:#b3261e;--run:#1d5fb8;--todo:#5b5b8a;--chipfg:#ffffff}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#161615;--fg:#ecebe6;--mute:#a3a29b;--card:#20201e;
--line:#34332f;--ok:#4cb782;--warn:#e0a03a;--bad:#ef6b62;--run:#6aa3f0;--todo:#a3a3d6;--chipfg:#111110;color-scheme:dark}}
:root[data-theme="dark"]{--bg:#161615;--fg:#ecebe6;--mute:#a3a29b;--card:#20201e;--line:#34332f;--ok:#4cb782;
--warn:#e0a03a;--bad:#ef6b62;--run:#6aa3f0;--todo:#a3a3d6;--chipfg:#111110;color-scheme:dark}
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
[hidden]{display:none!important}
.ans{border-top:1px dashed var(--line);margin-top:8px;padding-top:8px;display:grid;gap:6px}
.edit{display:grid;gap:6px}
.opts{display:flex;flex-wrap:wrap;gap:6px}
button{font:inherit;min-height:40px;padding:6px 12px;border-radius:8px;border:1px solid var(--line);
background:var(--bg);color:var(--fg);cursor:pointer}
button:focus-visible,textarea:focus-visible{outline:2px solid var(--run);outline-offset:2px}
button.opt[aria-pressed="true"]{background:var(--run);border-color:var(--run);color:var(--chipfg)}
button.save,button.send{background:var(--fg);color:var(--bg);border-color:var(--fg);font-weight:600}
button:disabled{opacity:.6;cursor:default}
label{font-size:.85rem;color:var(--mute)}
textarea{font:inherit;width:100%;min-width:0;padding:8px;border-radius:8px;border:1px solid var(--line);
background:var(--bg);color:var(--fg);resize:vertical}
.row{display:flex;flex-wrap:wrap;align-items:center;gap:8px 12px}
.state{color:var(--mute);font-size:.85rem}
.saved{margin:0;font-size:.9rem}
.saved .who{font-weight:600}
.pending{margin:6px 0;padding-left:18px;font-size:.9rem}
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
%(tail)s</body>
</html>
"""

# The answering layer's script. It uses only `window.claude.use("db")` and `use("user")`, a collection's
# `onSnapshot`, a document's `set`, and `user.isOwner()` (runtime contract 0.2.100, see
# docs/claude-code-formats.md). Every stored value is shown with textContent, never as markup. Where
# `window.claude` is missing (a saved file, a browser) or the store resolves null, it returns at once and
# the page stays the static one, with its "answer in the conversation" hint.
ANSWER_JS = r"""
(function () {
  "use strict";
  var C = window.claude;
  if (!C || typeof C.use !== "function") { return; }
  var D = {};
  try { D = JSON.parse(document.getElementById("tracker-data").textContent) || {}; } catch (x) { D = {}; }
  var REPLIES = D.replies || {}, MAX = D.max || 1500;
  var LIVE = "Tap an option or a verdict, add a note if you like, then Save. Claude reads your answers at its next step (each landing, each check-in); this is not a live chat.";
  var READONLY = "Only the page's owner answers here. Saved answers are shown when you may read them.";
  function all(sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }
  function one(sel, root) { return (root || document).querySelector(sel); }
  function say(el, s) { if (el) { el.textContent = s == null ? "" : String(s); } }
  function str(v, n) {
    v = typeof v === "string" ? v.replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f]/g, "") : "";
    return v.length > n ? v.slice(0, n) + "…" : v;
  }
  function local(iso) {
    var d = new Date(typeof iso === "string" ? iso : "");
    if (isNaN(d.getTime())) { return "?"; }
    function p(n) { return (n < 10 ? "0" : "") + n; }
    return d.getFullYear() + "-" + p(d.getMonth() + 1) + "-" + p(d.getDate()) + " " + p(d.getHours()) + ":" + p(d.getMinutes());
  }
  function code(err) { return (err && typeof err.code === "string") ? err.code : "error"; }
  function span(cls, text) { var s = document.createElement("span"); if (cls) { s.className = cls; } say(s, text); return s; }
  function claudeLine(key, at) {
    var r = REPLIES[key];
    if (r && typeof r === "object" && r.at === at) {
      return r.text ? "Claude: " + str(r.text, 400) : "Read by Claude " + str(r.read, 20) + ".";
    }
    return "Claude reads it at its next step.";
  }
  Promise.all([C.use("db"), C.use("user")]).then(function (r) {
    var db = r[0], user = r[1];
    if (!db) { return; }
    return (user && typeof user.isOwner === "function" ? user.isOwner() : Promise.resolve(null)).then(function (owner) {
      start(db, owner);
    });
  }).catch(function () { /* the static page stays as it is */ });

  function start(db, owner) {
    var col = db.collection("answers"), docs = {}, busy = false, canWrite = owner !== false;
    var hint = document.getElementById("answer-hint"), msg = document.getElementById("message");
    say(hint, canWrite ? LIVE : READONLY);
    all(".ans").forEach(function (box) { box.hidden = false; wire(box); });
    if (msg) { msg.hidden = false; wireMessage(msg); }
    if (!canWrite) { readOnly(); }
    var timer = setTimeout(function () {
      say(hint, "Saved answers cannot be reached yet. If this lasts, answer in the conversation.");
    }, 10000);
    col.onSnapshot(function (snap) {
      if (!snap.metadata || !snap.metadata.fromCache) { clearTimeout(timer); say(hint, canWrite ? LIVE : READONLY); }
      var next = {};
      snap.docs.forEach(function (d) { var v = d.data(); if (v && typeof v === "object") { next[d.id] = v; } });
      docs = next;
      paint();
    }, function (err) {
      clearTimeout(timer);
      say(hint, "Saved answers are not available here (" + code(err) + "). Answer in the conversation.");
      readOnly();
    });

    function readOnly() {
      canWrite = false;
      all(".edit").forEach(function (el) { el.hidden = true; });
    }
    function failed(stateEl, err) {
      var c = code(err);
      if (c === "invalid_argument" || c === "not_granted") {
        say(stateEl, "Not saved: only the page's owner answers here."); say(hint, READONLY); readOnly();
      }
      else if (c === "quota_exceeded" || c === "resource_exhausted") { say(stateEl, "The page's store is full: answer in the conversation."); }
      else { say(stateEl, "Not saved (" + c + "). Try again in a moment."); }
    }
    function save(key, body, stateEl, done) {
      if (busy || !canWrite) { return; }
      busy = true;
      say(stateEl, "Saving…");
      body.at = new Date().toISOString();
      body.v = 1;
      col.doc(key).set(body).then(function () {
        busy = false; say(stateEl, "Saved. Claude reads it at its next step."); if (done) { done(); }
      }, function (err) { busy = false; failed(stateEl, err); });
    }
    function wire(box) {
      var key = box.getAttribute("data-key"), kind = box.getAttribute("data-kind"), item = box.getAttribute("data-item");
      var area = one("textarea", box), stateEl = one(".state", box);
      all("button.opt", box).forEach(function (b) {
        b.addEventListener("click", function () {
          var on = b.getAttribute("aria-pressed") !== "true";
          all("button.opt", box).forEach(function (o) { o.setAttribute("aria-pressed", "false"); });
          b.setAttribute("aria-pressed", on ? "true" : "false");
          box.setAttribute("data-pick", on ? b.getAttribute("data-choice") : "");
          box.setAttribute("data-dirty", "1");
        });
      });
      area.addEventListener("input", function () { box.setAttribute("data-dirty", "1"); });
      one("button.save", box).addEventListener("click", function () {
        var choice = box.getAttribute("data-pick") || "", note = area.value.trim().slice(0, MAX);
        if (!choice && !note) { say(stateEl, "Pick an option, or write a note."); return; }
        save(key, {kind: kind, item: item, choice: choice, note: note}, stateEl, function () { box.removeAttribute("data-dirty"); });
      });
    }
    function wireMessage(card) {
      var area = one("#msg-new", card), stateEl = one(".state", card);
      one("button.send", card).addEventListener("click", function () {
        var text = area.value.trim().slice(0, MAX);
        if (!text) { say(stateEl, "Write a message first."); return; }
        var key = "m-" + Date.now().toString(36) + "-" + Math.random().toString(36).slice(2, 8);
        save(key, {kind: "message", item: "", choice: "", note: text}, stateEl, function () { area.value = ""; });
      });
    }
    function paint() {
      all(".ans").forEach(function (box) {
        var key = box.getAttribute("data-key"), v = docs[key], out = one(".saved", box);
        while (out.firstChild) { out.removeChild(out.firstChild); }
        if (!v) { return; }
        var choice = str(v.choice, 20), note = str(v.note, MAX);
        out.appendChild(span("who", "Saved " + local(v.at) + ": "));
        out.appendChild(span("", (choice || "note") + (note ? " · " + note : "")));
        out.appendChild(document.createElement("br"));
        out.appendChild(span("meta", claudeLine(key, v.at)));
        if (!box.getAttribute("data-dirty")) {
          all("button.opt", box).forEach(function (o) {
            o.setAttribute("aria-pressed", o.getAttribute("data-choice") === v.choice ? "true" : "false");
          });
          box.setAttribute("data-pick", typeof v.choice === "string" ? v.choice : "");
        }
      });
      var list = document.getElementById("msg-pending");
      if (!list) { return; }
      while (list.firstChild) { list.removeChild(list.firstChild); }
      Object.keys(docs).filter(function (k) {
        var v = docs[k], r = REPLIES[k];
        return k.indexOf("m-") === 0 && v.kind === "message" && !(r && r.at === v.at);
      }).sort(function (a, b) { return String(docs[b].at) < String(docs[a].at) ? -1 : 1; }).slice(0, 20).forEach(function (k) {
        var li = document.createElement("li");
        li.appendChild(span("who", local(docs[k].at) + ": "));
        li.appendChild(span("", str(docs[k].note, MAX)));
        li.appendChild(document.createElement("br"));
        li.appendChild(span("meta", "Claude reads it at its next step."));
        list.appendChild(li);
      });
    }
  }
})();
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
    out, static = None, False
    args = list(argv)
    if "--static" in args:
        args.remove("--static")
        static = True
    if args[:1] == ["--out"] and len(args) == 2:
        out = args[1]
    elif args:
        print(__doc__, file=sys.stderr)
        return 2
    root = ac.find_root()
    cfg = ac.load_config(root)
    if static:
        cfg["tracker"]["answers"] = False
    r = build(root, cfg, out)
    t = cfg["tracker"]
    print("tracker written: %s" % os.path.relpath(r["path"], root))
    print("\n".join(r["summary"]))
    print("publish: %s" % ("to the recorded address" if t.get("url") and t.get("publish") == "yes"
                           else "not published (tracker.publish = %s)" % t.get("publish")))
    if answers_cfg(cfg)["on"]:
        print("answering layer: on; on the FIRST publish pass capabilities %s" % json.dumps(CAPABILITIES))
    else:
        print("answering layer: off (static page, no script)")
    for w in r["warnings"]:
        print("WARNING: " + w)
    return 3 if r["warnings"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
