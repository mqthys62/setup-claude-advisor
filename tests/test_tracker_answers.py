"""The tracker page's answering layer: the builder with and without it, and the reading side."""
import html
import json
import os
import re
import shutil
import subprocess
import unittest

from helpers import ScratchCase, ac, make_project, read_file

import tracker_answers as ta
import tracker_build as tb
from test_tracker_tools import DECISIONS, full_state, write

NEW_DECISIONS = """# Decisions

## Open
| # | Asked | Question | Context | Options | Advice | Meanwhile |
|---|---|---|---|---|---|---|
| D2 | 2026-12-01 | CSV export: which columns? | Librarians asked for an export. All columns is 14. | A: all columns; B: title, author, year | B, simpler to keep stable | lot export-1 waits; search goes on |
| D3 | 2026-12-02 | Push the release to the public registry now? | The gate is green. | A: push now; B: wait for the docs | B | nothing waits on it |
| D4 | 2026-12-02 | Name of the new endpoint? | Free answer. | anything short | /export | |

## Answered
| # | Answered | Question | Answer | Source | Applied in |
|---|---|---|---|---|---|
| D1 | 2026-11-28 | Barcode scanning now or later? | later | conversation | ledger R6 |

## Verdicts
| Row | Read | Saved | Verdict | Note | Applied in |
|---|---|---|---|---|---|

## Messages
| Id | Read | Saved | Message | Reply |
|---|---|---|---|---|

## Standing permissions
| Since | What may be done without asking | Limits |
|---|---|---|
| 2026-11-27 | push after each green landing | main only |
"""

HOSTILE = '<script>alert(1)</script> "q" \'s\' | pipe\nnew line\r\x07\x1b[31m‮ `tick` ' + "x" * 5000


def doc(kind, item, choice, note, at="2026-12-02T13:03:27.120Z"):
    return {"kind": kind, "item": item, "choice": choice, "note": note, "at": at, "v": 1}


def store(folder, docs):
    """Write documents as the store read saves them: <out_dir>/answers/<id>.json."""
    d = os.path.join(folder, "answers")
    os.makedirs(d, exist_ok=True)
    for doc_id, body in docs.items():
        with open(os.path.join(d, doc_id + ".json"), "w", encoding="utf-8") as f:
            f.write(body if isinstance(body, str) else json.dumps(body, indent=2))
    return folder


def page_json(page):
    m = re.search(r'<script type="application/json" id="tracker-data">([^<]*)</script>', page)
    return json.loads(m.group(1))


class BuilderLayerTests(ScratchCase):
    def project(self, decisions=NEW_DECISIONS):
        root = self.scratch()
        cfg = full_state(root)
        write(root, ".claude-advisor/decisions.md", decisions)
        return root, cfg

    def build(self, root, cfg):
        r = tb.build(root, cfg, now_stamp="2026-12-02 12:00")
        return r, read_file(r["path"])

    def test_layer_on_by_default_and_hidden_until_the_store_answers(self):
        root, cfg = self.project()
        self.assertTrue(cfg["tracker"]["answers"])
        r, page = self.build(root, cfg)
        self.assertEqual(r["warnings"], [])
        self.assertIn('<div class="ans" data-key="d-D2" data-kind="decision" data-item="D2" hidden>', page)
        self.assertIn('<div class="ans" data-key="t-R4" data-kind="test" data-item="R4" hidden>', page)
        self.assertIn('<div class="card msg" id="message" hidden>', page)
        self.assertIn('data-choice="A" aria-pressed="false">A · all columns</button>', page)
        for v in ("ok", "so-so", "no"):
            self.assertIn('data-choice="%s"' % v, page)
        # the static hint stays in the page: it is what shows when the store is absent
        self.assertIn('<p class="hint" id="answer-hint">Answer in the conversation', page)
        self.assertEqual(page_json(page), {"max": 1500, "replies": {}})
        self.assertIn('maxlength="1500"', page)

    def test_decision_row_reads_context_advice_first_options_meanwhile(self):
        root, cfg = self.project()
        _, page = self.build(root, cfg)
        card = page[page.index("D2 &middot;"):page.index("D3 &middot;")]
        order = [card.index(x) for x in ("Librarians asked", "<b>Advice</b>: B, simpler", "<li><b>A</b>: all columns",
                                         "Meanwhile: lot export-1 waits")]
        self.assertEqual(order, sorted(order))
        # options not written `A: ...; B: ...`: shown as text, a note only (no option button)
        d4 = page[page.index("D4 &middot;"):]
        d4 = d4[:d4.index('class="meta">asked')]
        self.assertIn("<p>anything short</p>", d4)
        self.assertNotIn('class="opt"', d4)
        self.assertIn('data-key="d-D4"', d4)

    def test_layer_off_is_todays_static_page(self):
        root, cfg = self.project()
        cfg["tracker"]["answers"] = False
        _, page = self.build(root, cfg)
        for needle in ("<script", 'class="ans"', 'id="message"', "<button", "<textarea"):
            self.assertNotIn(needle, page)
        self.assertIn("Answer in the conversation", page)

    def test_old_decisions_format_still_builds(self):
        root, cfg = self.project(DECISIONS)
        _, page = self.build(root, cfg)
        self.assertIn("A: all; B: three columns", page)
        self.assertIn('data-choice="B"', page)   # options parsed from the old combined cell

    def test_bad_item_ids_get_no_controls(self):
        root, cfg = self.project(NEW_DECISIONS.replace("| D2 |", "| D 2\"><x |"))
        _, page = self.build(root, cfg)
        self.assertNotIn("data-item=\"D 2", page)
        self.assertIn("D 2&quot;&gt;&lt;x", page)

    def test_hostile_replies_cannot_leave_the_data_element(self):
        root, cfg = self.project(NEW_DECISIONS.replace(
            "|---|---|---|---|---|---|\n\n## Messages",
            "|---|---|---|---|---|---|\n| R4 | 2026-12-02 13:00 | 2026-12-02T12:00:00Z | no | x "
            "| </script><script>alert(1)</script> & <!-- |\n\n## Messages"))
        r, page = self.build(root, cfg)
        self.assertEqual(page.count("<script"), 2)
        self.assertEqual(page.count("</script>"), 2)
        data = page_json(page)
        self.assertEqual(data["replies"]["t-R4"]["text"], "</script><script>alert(1)</script> & <!--")
        # and in the static part it is escaped text
        self.assertIn("&lt;/script&gt;&lt;script&gt;alert(1)", page)

    def test_capabilities_are_the_documented_ones(self):
        self.assertEqual(tb.CAPABILITIES["db"]["rules"], [{"path": "", "read": "admin", "write": "owner"}])
        self.assertIn("user", tb.CAPABILITIES)
        doc_text = read_file(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                          "docs", "tracker.md"))
        self.assertIn(json.dumps(tb.CAPABILITIES), doc_text)

    def test_note_max_is_bounded(self):
        for given, want in ((50, 100), (99999, 4000), ("x", 1500), (800, 800)):
            self.assertEqual(tb.answers_cfg({"tracker": {"note_max": given}})["max"], want)
        self.assertFalse(tb.answers_cfg({"tracker": {"answers": "yes"}})["on"])   # only true turns it on


class ScriptTests(unittest.TestCase):
    """The shipped script: stored values never become markup, and it only calls what is documented."""

    def test_values_are_only_set_as_text(self):
        js = tb.ANSWER_JS
        for bad in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "Function(",
                    "setAttribute(\"on", "href", "src", "localStorage", "fetch(", "XMLHttpRequest", "http"):
            self.assertNotIn(bad, js, bad)
        self.assertIn("textContent", js)

    def test_only_the_documented_calls(self):
        js = tb.ANSWER_JS
        self.assertEqual(sorted(set(re.findall(r'C\.use\("(\w+)"\)', js))), ["db", "user"])
        self.assertIn('db.collection("answers")', js)
        self.assertIn(".onSnapshot(", js)
        self.assertIn(".doc(key).set(", js)
        self.assertIn("isOwner()", js)
        for other in (".update(", ".delete(", ".add(", "acquire(", "publish("):
            self.assertNotIn(other, js)

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_script_parses(self):
        r = subprocess.run(["node", "--check", "-"], input=tb.ANSWER_JS, capture_output=True, text=True)
        if r.returncode != 0 and "--check" in r.stderr:  # an older node without stdin support
            self.skipTest("node --check cannot read stdin here")
        self.assertEqual(r.returncode, 0, r.stderr)


REPLIED = NEW_DECISIONS.replace("|---|---|---|---|---|---|\n\n## Messages", """|---|---|---|---|---|---|
| R4 | 2026-12-01 10:00 | 2026-12-01T08:00:00.000Z | no | empty list | fix lot search-2 briefed |

## Messages""").replace("|---|---|---|---|---|\n\n## Standing", """|---|---|---|---|---|
| m-old-2 | 2026-12-01 10:00 | 2026-12-01T09:00:00.000Z | already answered | done, see D2 |

## Standing""")


@unittest.skipUnless(shutil.which("node"), "node not installed")
class PageScriptTests(ScratchCase):
    """The page's script against a small stand-in DOM and store (tests/page_harness.js)."""

    def run_page(self, scenario):
        root = self.scratch()
        cfg = full_state(root)
        write(root, ".claude-advisor/decisions.md", REPLIED)
        path = tb.build(root, cfg, now_stamp="2026-12-02 12:00")["path"]
        harness = os.path.join(os.path.dirname(os.path.abspath(__file__)), "page_harness.js")
        r = subprocess.run(["node", harness, path, scenario], capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_owner_sees_and_saves(self):
        out = self.run_page("owner")
        self.assertTrue(out["hint"].startswith("Tap an option"))
        self.assertEqual(out["ansHidden"], [False] * len(out["ansHidden"]))
        self.assertFalse(out["msgHidden"])
        self.assertIn("B=true", out["pressed"])
        self.assertIn("so-so=true", out["pressed"])
        # hostile stored values stay text: no element was made from them, control characters dropped, capped
        self.assertIn('<script>alert(1)</script> "q"', out["savedD2"])
        self.assertNotIn("\u0007", out["savedD2"])
        self.assertLess(len(out["savedD2"]), 1500 + 120)
        self.assertEqual(out["elements"].count("script"), 2)
        self.assertNotIn("img", out["elements"])
        # the message already replied to is not listed as waiting; the new one is
        self.assertEqual(len(out["pending"]), 1)
        self.assertIn("<img src=x onerror=y> can we add ISBN search?", out["pending"][0])
        self.assertIn("Claude reads it at its next step.", out["savedR4"])   # its reply is for an older verdict
        self.assertEqual(out["writes"], ["answers/t-R4 test ok [works now] v1 at:true",
                                         "answers/m-<new> message  [please also export to JSON] v1 at:true"])

    def test_someone_else_reads_only(self):
        out = self.run_page("viewer")
        self.assertTrue(out["hint"].startswith("Only the page's owner"))
        self.assertEqual(out["editHidden"], [True] * len(out["editHidden"]))

    def test_no_store_means_the_static_page(self):
        for scenario in ("nostore", "nohost"):
            out = self.run_page(scenario)
            self.assertTrue(out["hint"].startswith("Answer in the conversation"), scenario)
            self.assertEqual(out["ansHidden"], [True] * len(out["ansHidden"]))
            self.assertTrue(out["msgHidden"])
            self.assertEqual(out["savedD2"], "")

    def test_refused_write_turns_read_only(self):
        out = self.run_page("refused")
        self.assertEqual(len(out["writes"]), 1)
        self.assertEqual(out["stateR4"], "Not saved: only the page's owner answers here.")
        self.assertEqual(out["editHiddenAfter"], [True] * len(out["editHiddenAfter"]))


class ReadingSideTests(ScratchCase):
    def project(self, decisions=NEW_DECISIONS):
        root = self.scratch()
        cfg = full_state(root)
        write(root, ".claude-advisor/decisions.md", decisions)
        return root, cfg

    def decisions(self, root):
        return read_file(os.path.join(root, ".claude-advisor", "decisions.md"))

    def sections(self, root):
        return tb.sections(self.decisions(root))

    def test_answers_are_recorded_once(self):
        root, cfg = self.project()
        src = store(os.path.join(root, ".claude-advisor", "state", "tracker-store"), {
            "d-D2": doc("decision", "D2", "B", "and the ISBN too"),
            "t-R4": doc("test", "R4", "so-so", "two results, one is wrong"),
            "m-k1x-ab12": doc("message", "", "", "Could search also match the ISBN?"),
        })
        r = ta.process(root, cfg, src, now_stamp="2026-12-02 14:00")
        self.assertEqual(sorted(n["kind"] for n in r["new"]), ["decision", "message", "test"])
        secs = self.sections(root)
        open_ids = [x["#"] for x in tb.first_table(secs["open"])]
        self.assertNotIn("D2", open_ids)
        ans = {x["#"]: x for x in tb.first_table(secs["answered"])}
        self.assertEqual(ans["D2"]["answer"], "B: title, author, year; note: and the ISBN too")
        self.assertEqual(ans["D2"]["answered"], "2026-12-02 14:00")
        self.assertTrue(ans["D2"]["source"].startswith("tracker page, saved 2026-12-02"))
        self.assertEqual(ans["D2"]["applied in"], "")
        ver = tb.first_table(secs["verdicts"])
        self.assertEqual((ver[0]["row"], ver[0]["verdict"], ver[0]["saved"]), ("R4", "so-so", "2026-12-02T13:03:27.120Z"))
        msg = tb.first_table(secs["messages"])
        self.assertEqual((msg[0]["id"], msg[0]["message"]), ("m-k1x-ab12", "Could search also match the ISBN?"))
        text = "\n".join(r["lines"])
        self.assertIn("DATA saved on the page by its owner", text)
        self.assertIn("D2 answered B (title, author, year)", text)
        # the last-read mark: nothing new the second time
        mark = ac.read_json(os.path.join(root, ".claude-advisor", "state", "tracker-answers.json"))
        self.assertEqual(sorted(mark["read"]), ["d-D2", "m-k1x-ab12", "t-R4"])
        again = ta.process(root, cfg, src, now_stamp="2026-12-02 15:00")
        self.assertEqual(again["new"], [])
        self.assertEqual(tb.first_table(self.sections(root)["verdicts"]).__len__(), 1)
        # a verdict changed later on the page is read again
        store(src, {"t-R4": doc("test", "R4", "ok", "fixed", at="2026-12-03T08:00:00Z")})
        third = ta.process(root, cfg, src, now_stamp="2026-12-03 09:00")
        self.assertEqual([(n["id"], n["choice"]) for n in third["new"]], [("t-R4", "ok")])

    def test_page_shows_reply_after_the_read(self):
        root, cfg = self.project()
        src = store(self.scratch(), {"t-R4": doc("test", "R4", "no", "empty list")})
        ta.process(root, cfg, src, now_stamp="2026-12-02 14:00")
        path = os.path.join(root, ".claude-advisor", "decisions.md")
        write(root, ".claude-advisor/decisions.md", self.decisions(root).replace(
            "| no | empty list |  |", "| no | empty list | fix lot search-2 briefed |"))
        page = read_file(tb.build(root, cfg, now_stamp="2026-12-02 14:05")["path"])
        self.assertEqual(page_json(page)["replies"]["t-R4"],
                         {"at": "2026-12-02T13:03:27.120Z", "read": "2026-12-02 14:00", "text": "fix lot search-2 briefed"})
        self.assertIn("Your verdict (2026-12-02 14:00): no, empty list", page)
        self.assertIn("<b>Claude</b>: fix lot search-2 briefed", page)
        self.assertTrue(os.path.isfile(path))

    def test_hostile_notes_are_cleaned_and_the_page_stays_publishable(self):
        root, cfg = self.project()
        src = store(self.scratch(), {
            "m-h1": doc("message", "", "", "mail me at someone@example.org, file /Users/alice/x " + HOSTILE),
            "t-R4": doc("test", "R4", "no", HOSTILE),
        })
        r = ta.process(root, cfg, src, now_stamp="2026-12-02 14:00")
        self.assertEqual(len(r["new"]), 2)
        text = self.decisions(root)
        for line in text.splitlines():
            self.assertNotRegex(line, r"[\x00-\x08\x0b-\x1f\x7f‮]")
        msg = tb.first_table(self.sections(root)["messages"])[0]
        self.assertEqual(set(msg), {"id", "read", "saved", "message", "reply"})   # the `|` did not split the row
        self.assertIn("| pipe new line", msg["message"])
        self.assertIn("[removed: an e-mail address]", msg["message"])
        self.assertIn("[removed: a home-folder path]", msg["message"])
        self.assertNotIn("someone@", text)
        self.assertTrue(msg["message"].endswith("[cut]"))
        self.assertLessEqual(len(msg["message"]), 1500 + 10)
        b = tb.build(root, cfg, now_stamp="2026-12-02 14:05")
        self.assertEqual(b["warnings"], [])
        page = read_file(b["path"])
        self.assertEqual(page.count("<script"), 2)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", page)

    def test_outward_answer_waits_for_a_confirmation(self):
        root, cfg = self.project()
        src = store(self.scratch(), {"d-D3": doc("decision", "D3", "A", "")})
        r = ta.process(root, cfg, src, now_stamp="2026-12-02 14:00")
        self.assertTrue(r["new"][0]["confirm"])
        self.assertIn("CONFIRM FIRST", "\n".join(r["lines"]))
        ans = {x["#"]: x for x in tb.first_table(self.sections(root)["answered"])}
        self.assertEqual(ans["D3"]["applied in"], ta.WAITING)

    def test_answers_that_are_not_answers(self):
        root, cfg = self.project()
        src = store(self.scratch(), {
            "d-D9": doc("decision", "D9", "A", "late"),          # not an open decision
            "d-D2": doc("decision", "D2", "Z", "which one?"),    # not one of its options
            "d-D4": doc("decision", "D4", "", "/catalogue-export"),  # a free answer: note only
        })
        r = ta.process(root, cfg, src, now_stamp="2026-12-02 14:00")
        kinds = {n["item"]: n["kind"] for n in r["new"]}
        self.assertEqual(kinds, {"D9": "late answer", "D2": "unknown option", "D4": "decision"})
        secs = self.sections(root)
        self.assertIn("D2", [x["#"] for x in tb.first_table(secs["open"])])   # still open
        msgs = " ".join(x["message"] for x in tb.first_table(secs["messages"]))
        self.assertIn("about D9 (not open)", msgs)
        self.assertIn("option Z is not one of its options", msgs)
        ans = {x["#"]: x for x in tb.first_table(secs["answered"])}
        self.assertEqual(ans["D4"]["answer"], "(note only); note: /catalogue-export")

    def test_documents_not_in_the_page_shape_are_skipped(self):
        root, cfg = self.project()
        src = self.scratch()
        store(src, {
            "d-D2": doc("decision", "D3", "B", "id and item differ"),
            "x-1": doc("message", "", "", "bad id prefix"),
            "m-1": doc("message", "", "", "no date", at="yesterday"),
            "m-2": doc("message", "", "", "   "),
            "m-3": {"kind": "message", "note": 42, "at": "2026-12-02T10:00:00Z"},
            "t-R4": doc("test", "R4", "great", "not a verdict"),
            "t-R5": "[1, 2",
            "m-4": json.dumps([1, 2]),
        })
        with open(os.path.join(src, "answers", "m-big.json"), "w") as f:
            f.write(json.dumps(doc("message", "", "", "y" * (ta.MAX_FILE + 10))))
        os.symlink(os.path.join(src, "answers", "m-1.json"), os.path.join(src, "answers", "m-link.json"))
        before = self.decisions(root)
        r = ta.process(root, cfg, src, now_stamp="2026-12-02 14:00")
        self.assertEqual(r["new"], [])
        self.assertEqual(r["skipped"], 10)
        self.assertEqual(self.decisions(root), before)

    def test_wrapped_documents_and_a_single_file(self):
        root, cfg = self.project()
        folder = store(self.scratch(), {"m-w1": json.dumps(
            {"id": "m-w1", "version": 3, "data": doc("message", "", "", "wrapped")})})
        self.assertEqual(ta.process(root, cfg, folder, dry_run=True)["new"][0]["note"], "wrapped")
        one = os.path.join(self.scratch(), "answers.json")
        with open(one, "w") as f:
            json.dump({"documents": [{"id": "m-f1", "data": doc("message", "", "", "from a file")}]}, f)
        self.assertEqual(ta.process(root, cfg, one, dry_run=True)["new"][0]["id"], "m-f1")

    def test_dry_run_writes_nothing(self):
        root, cfg = self.project()
        before = self.decisions(root)
        src = store(self.scratch(), {"d-D2": doc("decision", "D2", "A", "")})
        r = ta.process(root, cfg, src, dry_run=True)
        self.assertEqual(len(r["new"]), 1)
        self.assertEqual(self.decisions(root), before)
        self.assertFalse(os.path.exists(os.path.join(root, ".claude-advisor", "state", "tracker-answers.json")))

    def test_older_decisions_file_gets_the_new_tables(self):
        root, cfg = self.project(DECISIONS)   # Answered without Source; no Verdicts or Messages
        src = store(self.scratch(), {"d-D2": doc("decision", "D2", "B", ""),
                                     "t-R4": doc("test", "R4", "ok", ""),
                                     "m-o1": doc("message", "", "", "hello")})
        ta.process(root, cfg, src, now_stamp="2026-12-02 14:00")
        text = self.decisions(root)
        self.assertLess(text.index("## Verdicts"), text.index("## Standing permissions"))
        self.assertLess(text.index("## Messages"), text.index("## Standing permissions"))
        secs = tb.sections(text)
        ans = {x["#"]: x for x in tb.first_table(secs["answered"])}
        self.assertIn("B: three columns", ans["D2"]["answer"])
        self.assertIn("(tracker page, saved", ans["D2"]["answer"])
        self.assertEqual(len(tb.first_table(tb.find(secs, "standing"))), 1)

    def test_cli_usage_and_unreadable_path(self):
        root = self.scratch()
        make_project(root)
        tool = os.path.join(os.path.dirname(tb.__file__), "tracker_answers.py")
        r = subprocess.run(["python3", tool], cwd=root, capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        r = subprocess.run(["python3", tool, os.path.join(root, "nothing-here")], cwd=root, capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        self.assertIn("cannot read", r.stderr)


if __name__ == "__main__":
    unittest.main()
