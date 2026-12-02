import json
import os
import re
import time
import unittest

from helpers import ScratchCase, ac, make_project, read_file

import tools_check
import tracker_build as tb

HANDOFF = """# HANDOFF: read me first

## Where we stand
| Area | Status |
|---|---|
| API | items and loans endpoints live; search in progress |
| Tests | 214 passed, 0 failed (gate of lot search-1) |

## Next action
Land lot search-1, then brief lot export-1.
- export-1 waits for D2

## Journal (newest first): done / left
<!-- advisor:journal -->
### 2026-11-30 (16:40): lot loans-2, overdue loans are flagged
- **Done**: overdue loans carry `overdue: true`.
- **Ledger**: proven 2 -> 3, to test 1, deferred 1, to do 2.
### 2026-11-29 (11:05): lot loans-1, loans endpoint
- **Done**: POST /loans and GET /loans.
"""

LEDGER = """# Ledger

| Id | Requirement | Status | Proof or reason | Lot |
|---|---|---|---|---|
| R1 | `GET /items` returns the items, paginated | proven | test_items_pagination, gate items-1 | items-1 |
| R2 | `POST /loans` records a loan | proven | test_loans_create, gate loans-1 | loans-1 |
| R3 | Overdue loans are flagged | proven | test_overdue_flag, gate loans-2 | loans-2 |
| R4 | Search by title or author | to test | open /items?q=dune in the staging app: two results expected | search-1 |
| R5 | Export the catalogue as CSV | to do | | |
| R6 | Barcode scanning | deferred | needs a device; the user decided on 2026-11-28 | |
| R7 | Rate limiting | to do | | |
"""

DECISIONS = """# Decisions

## Open
| # | Asked | Question | Options and advice |
|---|---|---|---|
| D2 | 2026-12-01 | CSV export: all columns or only title, author, year? | A: all; B: three columns (advice: B, simpler to keep stable) |

## Answered
| # | Answered | Question | Answer | Applied in |
|---|---|---|---|---|
| D1 | 2026-11-28 | Barcode scanning now or later? | later (conversation) | ledger R6 |

## Standing permissions
| Since | What may be done without asking | Limits |
|---|---|---|
| 2026-11-27 | push after each green landing | main only |
"""


def without_kit_scripts(page):
    """The page minus the answering layer's data and script elements (exactly the ones the kit writes)."""
    page = page.replace("<script>%s</script>" % tb.ANSWER_JS, "")
    return re.sub(r'<script type="application/json" id="tracker-data">[^<]*</script>', "", page, count=1)


def write(root, rel, text):
    p = os.path.join(root, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)


def full_state(root):
    """A project with every kind of state the tracker reads (fictional bookshelf API)."""
    cfg = make_project(root, extra_cfg={"project": "bookshelf-api"})
    write(root, "HANDOFF.md", HANDOFF)
    write(root, ".claude-advisor/ledger.md", LEDGER)
    write(root, ".claude-advisor/decisions.md", DECISIONS)
    state = ac.path_in(root, cfg["paths"]["state"])
    write(root, ".claude-advisor/work/briefs/export-1.md", "# Lot export-1: CSV export of the catalogue\n")
    write(root, ".claude-advisor/work/briefs/search-1.md", "# Lot search-1: search by title or author\n")
    t0 = time.mktime((2026, 12, 2, 9, 30, 0, 0, 0, -1))
    ac.write_json(os.path.join(state, "lots-open.json"),
                  {"search-1": {"kind": "feature", "path": None, "offset": 0, "t0": t0, "q0": {}}})
    ac.write_json(os.path.join(state, "gates", "search-1.json"),
                  {"lot": "search-1", "green": True, "at": "2026-12-02 11:10", "base": "a" * 40, "commands": []})
    ac.write_json(os.path.join(state, "gates", "loans-2.json"),
                  {"lot": "loans-2", "green": True, "at": "2026-11-30 16:20", "base": "b" * 40,
                   "landed": "c" * 40, "landed_at": "2026-11-30 16:40"})
    with open(os.path.join(state, "lots-cost.jsonl"), "w") as f:
        for r in ({"lot": "loans-1", "kind": "feature", "hours": 1.5, "tokens": {"mteq": 4.2},
                   "weekly_points": 3.0, "ended": "2026-11-29 11:05"},
                  {"lot": "loans-2", "kind": "fix", "hours": 0.6, "tokens": None,
                   "weekly_points": 1.0, "ended": "2026-11-30 16:45"}):
            f.write(json.dumps(r) + "\n")
    reset = time.mktime((2026, 12, 7, 9, 0, 0, 0, 0, -1))
    at = time.mktime((2026, 12, 2, 12, 0, 0, 0, 0, -1))
    ac.write_json(os.path.join(state, "quota.json"),
                  {"at": at, "seven_day": {"used_percentage": 28.0, "resets_at": reset},
                   "five_hour": {"used_percentage": 22.0}})
    return ac.load_config(root)


class TrackerTests(ScratchCase):
    def build(self, root, cfg, stamp="2026-12-02 12:00"):
        r = tb.build(root, cfg, now_stamp=stamp)
        return r, read_file(r["path"])

    def test_empty_state_builds(self):
        root = self.scratch()
        cfg = make_project(root)
        r, page = self.build(root, cfg)
        self.assertEqual(r["warnings"], [])
        self.assertTrue(r["path"].endswith(os.path.join(".claude-advisor", "state", "tracker.html")))
        for sec in ("home", "work", "progress", "decisions", "totest", "quota"):
            self.assertIn('<section id="%s">' % sec, page)
        self.assertIn("No open decision.", page)
        self.assertIn("No quota reading yet.", page)
        self.assertIn("No dated state yet", page)  # the build's own clock is never shown as "as of"

    def test_full_state(self):
        root = self.scratch()
        cfg = full_state(root)
        r, page = self.build(root, cfg)
        self.assertEqual(r["warnings"], [])
        self.assertIn("bookshelf-api", page)
        self.assertIn("proven 3, to test 1, deferred 1, to do 2 of 7 (43 % proven)", page)
        self.assertIn("ledger: proven 3, to test 1, deferred 1, to do 2 of 7 (43 % proven)", r["summary"])
        self.assertIn("D2", page)
        self.assertIn("A: all; B: three columns", page)
        self.assertIn("push after each green landing", page)
        self.assertIn("open /items?q=dune in the staging app", page)   # To test
        self.assertIn("waiting to land", page)                          # search-1: gate green
        self.assertIn("landed cccccccc 2026-11-30 16:40", page)         # loans-2
        self.assertIn("briefed", page)                                  # export-1
        self.assertIn("Weekly use 28 %", page)
        self.assertIn("Workers allowed:", page)
        self.assertIn("mean 4.2 Mteq", page)
        self.assertIn("overdue loans are flagged", page)                # journal
        self.assertIn("State as of 2026-12-02 12:00", page)
        self.assertIn("Answer in the conversation", page)               # not published: no page comments

    def test_published_page_says_comment(self):
        root = self.scratch()
        cfg = full_state(root)
        cfg["tracker"]["url"] = "recorded"
        _, page = self.build(root, cfg)
        self.assertIn("comment on this page", page)

    def test_hostile_content_is_escaped(self):
        root = self.scratch()
        cfg = make_project(root)
        write(root, ".claude-advisor/decisions.md", DECISIONS.replace(
            "CSV export: all columns", "<script>alert(1)</script> \"quoted\" & 'single' <img src=x onerror=y>"))
        write(root, ".claude-advisor/ledger.md", LEDGER.replace(
            "Search by title or author", 'title "with quotes" </section><section id="x">'))
        write(root, "HANDOFF.md", HANDOFF.replace("Land lot search-1", "<b onclick=evil()>Land</b>"))
        ac.write_json(os.path.join(root, ".claude-advisor", "state", "lots-open.json"),
                      {"<script>x</script>": {"kind": "\"><svg onload=1>", "t0": "not a number"}})
        _, page = self.build(root, cfg)
        page = without_kit_scripts(page)  # the answering layer's own two script elements, checked elsewhere
        self.assertNotIn("<script", page)
        self.assertNotIn("<img", page)
        self.assertNotIn("<svg", page)
        self.assertNotIn("onclick=", page.replace("onclick=evil", ""))  # only as escaped text
        self.assertNotIn("<b onclick", page)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", page)
        self.assertIn("&quot;quoted&quot;", page)
        self.assertEqual(page.count('<section id="'), 6)

    def test_malformed_state_files_do_not_crash(self):
        root = self.scratch()
        cfg = full_state(root)
        state = os.path.join(root, ".claude-advisor", "state")
        write(root, ".claude-advisor/state/quota.json", '{"at": 1, "seven_day": {"used_percentage": "x", "resets_at": 9e18}}')
        write(root, ".claude-advisor/state/lots-open.json", "[1, 2")
        write(root, ".claude-advisor/state/lots-cost.jsonl",
              'not json\n[1]\n{"lot": "z", "tokens": {"mteq": "x"}, "hours": "y", "weekly_points": null}\n')
        write(root, ".claude-advisor/state/ledger-counts.jsonl", '{"proven": "many"}\n')
        write(root, ".claude-advisor/state/gates/bad.json", '"just a string"')
        r, page = self.build(root, cfg)
        self.assertIn("No quota reading yet.", page)
        self.assertIn("z", page)
        self.assertTrue(os.path.isfile(os.path.join(state, "tracker.html")))

    def test_deterministic_for_the_same_state(self):
        root = self.scratch()
        cfg = full_state(root)
        _, first = self.build(root, cfg, "2026-12-02 12:00")
        _, second = self.build(root, cfg, "2026-12-03 08:00")  # counts unchanged: nothing new recorded
        self.assertEqual(first, second)

    def test_no_external_request_in_output(self):
        root = self.scratch()
        cfg = full_state(root)
        cfg["tracker"]["answers"] = False
        _, page = self.build(root, cfg)
        for needle in ("http://", "https://", "src=", "@import", "url(", "<script", "<link", "<iframe"):
            self.assertNotIn(needle, page, needle)
        cfg["tracker"]["answers"] = True
        _, page = self.build(root, cfg)
        for needle in ("http://", "https://", "src=", "@import", "url(", "<link", "<iframe", "fetch(", "XMLHttpRequest"):
            self.assertNotIn(needle, page, needle)
        self.assertEqual(page.count("<script"), 2)
        self.assertIn('name="viewport"', page)
        self.assertIn("prefers-color-scheme:dark", page)

    def test_count_drop_is_said(self):
        root = self.scratch()
        cfg = full_state(root)
        self.build(root, cfg, "2026-12-02 12:00")
        write(root, ".claude-advisor/ledger.md", LEDGER.replace("| R3 | Overdue loans are flagged | proven",
                                                                "| R3 | Overdue loans are flagged | to do"))
        r, page = self.build(root, cfg, "2026-12-02 13:00")
        self.assertIn("The proven count dropped from 3 to 2", page)
        self.assertTrue(any("DROPPED" in s for s in r["summary"]))

    def test_private_data_is_flagged_not_printed(self):
        root = self.scratch()
        cfg = make_project(root)
        write(root, "HANDOFF.md", HANDOFF.replace("then brief lot export-1",
                                                  "mail someone@example.org about /home/alice/notes"))
        r, _ = self.build(root, cfg)
        text = " ".join(r["warnings"])
        self.assertIn("e-mail", text)
        self.assertIn("home-folder path", text)
        self.assertIn("section home", text)
        self.assertNotIn("someone@", text)
        self.assertNotIn("alice", text)

    def test_output_must_stay_inside_the_project(self):
        root = self.scratch()
        cfg = make_project(root)
        with self.assertRaises(SystemExit):
            tb.build(root, cfg, out=os.path.join(os.path.dirname(root), "elsewhere.html"))
        cfg["tracker"]["file"] = "../outside.html"
        with self.assertRaises(SystemExit):
            tb.build(root, cfg)

    def test_output_is_git_ignored_by_default(self):
        root = self.scratch()
        cfg = make_project(root)
        r = tb.build(root, cfg)
        from helpers import run
        self.assertEqual(run(["git", "check-ignore", "-q", r["path"]], root, check=False).returncode, 0)

    def test_table_parsing_edge_cases(self):
        rows = tb.first_table(["| A | B |", "|:--|--:|", "| x \\| y | **z** |", "|  |  |", "| short |"])
        self.assertEqual(rows, [{"a": "x | y", "b": "z"}, {"a": "short", "b": ""}])
        self.assertEqual(tb.first_table(["| not | a table |", "no separator"]), [])
        self.assertEqual(tb.status_of(" To  Test "), "to test")
        self.assertEqual(tb.status_of("proven (gate)"), "other")


class ToolsCheckTests(unittest.TestCase):
    def test_missing_and_found(self):
        have = {"git", "pytest"}
        tools = {"clis": [{"name": "git", "for": "vcs"}, "pytest", {"name": "ruff", "for": "linter"},
                          {"name": "  "}, {"name": "../bin/x"}, 42],
                 "mcp_servers": [{"name": "issues", "for": "tickets", "writes_outward": True}, {"for": "no name"}],
                 "skills": ["release-notes"]}
        r = tools_check.check(tools, which=lambda n: "/usr/bin/" + n if n in have else None)
        self.assertEqual(r["found"], ["git", "pytest"])
        self.assertEqual(r["missing"], [("ruff", "linter"), ("../bin/x", "")])
        lines = tools_check.report(r)
        self.assertIn("GAP: CLI ruff not found on PATH (linter)", lines)
        self.assertTrue(any("issues: tickets [writes outward" in ln for ln in lines))
        self.assertTrue(any("skill release-notes" in ln for ln in lines))
        self.assertIn("CLIs: 2 found, 2 missing", lines)

    def test_cli_needed_by_an_mcp_server(self):
        tools = {"clis": ["node"],
                 "mcp_servers": [{"name": "study", "for": "local study", "needs": ["node", "npx", ""]},
                                 {"name": "odd", "needs": "npx"}]}  # not a list: ignored
        r = tools_check.check(tools, which=lambda n: "/usr/bin/node" if n == "node" else None)
        self.assertEqual(r["found"], ["node"])
        self.assertEqual(r["missing"], [("npx", "needed by MCP server study")])
        self.assertIn("GAP: CLI npx not found on PATH (needed by MCP server study)", tools_check.report(r))

    def test_trusted_entries_expected_by_the_project(self):
        tools = {"mcp_servers": [{"name": "rea"}],
                 "trusted": [{"name": "rea", "source": "official repo", "install": "setup --yes",
                              "check": "doctor", "after": "restart"},
                             {"name": "other", "source": "x", "install": "y"},       # not expected
                             {"name": "kit", "kind": "skills", "source": "x", "install": "y"},
                             {"name": "nosource", "install": "curl something"}]}  # no source: ignored
        r = tools_check.check(tools, which=lambda n: None)
        self.assertEqual([t["name"] for t in r["trusted"]], ["rea", "kit"])
        self.assertEqual(r["trusted_unusable"], ["nosource"])
        text = "\n".join(tools_check.report(r))
        self.assertIn("rea: install `setup --yes`; check: doctor; left to the user: restart", text)
        self.assertIn("Trusted entry nosource ignored", text)
        self.assertNotIn("other", text)

    def test_shipped_trusted_list(self):
        trusted = {t["name"]: t for t in ac.DEFAULTS["tools"]["trusted"]}
        rea = trusted["rea"]
        self.assertIn("github.com/morluto/rea", rea["source"])
        self.assertIn("rea-agents", rea["source"])
        # scripted form of REA's own setup: no chooser, plan approved, never the commercial disassembler
        self.assertIn("rea-agents@latest setup --client claude_code --yes", rea["install"])
        self.assertNotIn("hopper", rea["install"].lower())
        self.assertNotIn("--scope project", rea["install"])
        self.assertFalse(rea["writes_outward"])
        self.assertTrue(rea["after"])
        for t in trusted.values():
            for key in ("name", "kind", "source", "for", "install", "check", "needs", "writes_outward"):
                self.assertIn(key, t)
        self.assertIn("setup-claude-advisor", trusted)
        # the reference documents the new keys
        ref = read_file(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                     "template", "dot-claude-advisor", "config-reference.md"))
        self.assertIn("`tools.trusted`", ref)
        self.assertIn("`paths.study`", ref)

    def test_empty_section(self):
        r = tools_check.check({})
        self.assertEqual(tools_check.report(r), ["CLIs: 0 found, 0 missing"])

    def test_names_are_only_looked_up(self):
        seen = []
        tools_check.check({"clis": ["git; touch x", "ok"]}, which=lambda n: seen.append(n))
        self.assertEqual(seen, ["ok"])  # the name with a space is never passed on


class DefaultsTests(unittest.TestCase):
    def test_template_config_equals_defaults(self):
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "template", "dot-claude-advisor", "config.json")
        cfg = json.loads(read_file(path))
        cfg.pop("_doc")
        self.assertEqual(cfg, json.loads(json.dumps(ac.DEFAULTS)))

    def test_study_folder_is_inside_the_ignored_kit_folder(self):
        self.assertEqual(ac.DEFAULTS["paths"]["study"], ".claude-advisor/study")
        ignore = read_file(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                        "template", "dot-claude-advisor", ".gitignore")).split()
        self.assertIn("study/", ignore)

    def test_new_sections_have_safe_defaults(self):
        self.assertEqual(ac.DEFAULTS["tracker"]["publish"], "ask")
        self.assertEqual(ac.DEFAULTS["tracker"]["url"], "")
        self.assertTrue(ac.DEFAULTS["tracker"]["file"].startswith(".claude-advisor/state/"))
        self.assertEqual(ac.DEFAULTS["tools"]["mcp_servers"], [])
        self.assertTrue(re.match(r"^[a-z]", ac.DEFAULTS["tools"]["clis"][0]["name"]))


if __name__ == "__main__":
    unittest.main()
