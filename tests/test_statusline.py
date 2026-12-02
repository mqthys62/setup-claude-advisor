"""The status line: every segment, the double count, incremental reading, budget, hostile input."""
import json
import os
import shutil
import subprocess
import sys
from unittest import mock

from helpers import REPO, TOOLS, ScratchCase, ac, read_file

import statusline_tap as tap

NOW = 1_800_000_000.0
SID = "0b5e7a1c-test-session"
PRICES = os.path.join(REPO, "template", "dot-claude-advisor", "prices.json")


def line(req, model, inp=0, out=0, cr=0, cw=0, c1h=None, think=0, ts="2026-12-02T10:00:00Z", **extra):
    usage = {"input_tokens": inp, "output_tokens": out, "cache_read_input_tokens": cr,
             "cache_creation_input_tokens": cw}
    if c1h is not None:
        usage["cache_creation"] = {"ephemeral_1h_input_tokens": c1h, "ephemeral_5m_input_tokens": cw - c1h}
    if think:
        usage["output_tokens_details"] = {"thinking_tokens": think}
    usage.update(extra)
    return json.dumps({"type": "assistant", "requestId": req, "timestamp": ts,
                       "message": {"id": "m" + req, "model": model, "usage": usage}}) + "\n"


def stdin(transcript, **over):
    doc = {"session_id": SID, "transcript_path": transcript,
           "model": {"id": "claude-opus-5-5", "display_name": "Opus"},
           "effort": {"level": "high"}, "fast_mode": False,
           "context_window": {"used_percentage": 75},
           "cost": {"total_cost_usd": 9.99, "total_duration_ms": 3600000},
           "prompt_cache": {"caching_observed": True, "warm": True, "ttl": "1h", "expires_at": NOW + 1800,
                            "hit_ratio": 0.5},
           "rate_limits": {"five_hour": {"used_percentage": 23.5, "resets_at": NOW + 3720},
                           "seven_day": {"used_percentage": 55, "resets_at": NOW + 86400}}}
    doc.update(over)
    return doc


class Base(ScratchCase):
    def setUp(self):
        self.root = self.scratch()
        os.makedirs(os.path.join(self.root, ".claude-advisor"))
        shutil.copy(PRICES, os.path.join(self.root, ".claude-advisor", "prices.json"))
        with open(os.path.join(self.root, ".claude-advisor", "config.json"), "w") as f:
            json.dump({"project": "x", "statusline": {"color": False}}, f)
        self.cfg = ac.load_config(self.root)
        self.tdir = os.path.join(self.root, "transcripts")
        os.makedirs(os.path.join(self.tdir, SID, "subagents"))
        self.main = os.path.join(self.tdir, SID + ".jsonl")
        self.sub = os.path.join(self.tdir, SID, "subagents", "agent-a1.jsonl")

    def write(self, path, text, mode="a"):
        with open(path, mode, encoding="utf-8") as f:
            f.write(text)

    def standard(self):
        # one response written as two lines (two content blocks): counted once
        first = line("r1", "claude-opus-5-5", inp=100000, out=50000, cr=1000000, cw=200000, c1h=200000,
                     think=30000, ts="2026-12-02T09:00:00Z")
        self.write(self.main, '{"type":"user","timestamp":"2026-12-02T09:00:00Z","message":{"content":"hi"}}\n')
        self.write(self.main, first + first)
        self.write(self.sub, line("s1", "claude-sonnet-5-5", inp=10000, out=10000))

    def render(self, doc, cfg=None):
        return tap.render(doc, cfg or self.cfg, self.root, now=NOW)


class SegmentTests(Base):
    def test_every_segment(self):
        self.standard()
        out = self.render(stdin(self.main))
        self.assertEqual(out, "Opus+·high │ ctx 75% │ $3.32 (3$/h) │ tok 370k ♻72% think 30k ⤷1ag 20k $0.12"
                              " │ cache 30m │ time 1h0m │ 5h 23% ↺1h2m │ 7d 55%")

    def test_segments_switched_off_and_reordered(self):
        self.standard()
        cfg = ac.merge(self.cfg, {"statusline": {"segments": ["limits", "model", "nonsense"]}})
        self.assertEqual(self.render(stdin(self.main), cfg), "5h 23% ↺1h2m │ 7d 55% │ Opus+·high")

    def test_colours_and_thresholds(self):
        self.standard()
        cfg = ac.merge(self.cfg, {"statusline": {"color": True}})
        doc = stdin(self.main, context_window={"used_percentage": 92},
                    rate_limits={"five_hour": {"used_percentage": 71}, "seven_day": {"used_percentage": 95}})
        out = self.render(doc, cfg)
        self.assertIn("\033[31m92%", out)       # context >= 90: red
        self.assertIn("\033[33m71%", out)       # 5 h >= 70: yellow
        self.assertIn("\033[31m95%", out)       # week >= 90: red
        self.assertIn("\033[36m·high", out)     # effort high: cyan
        self.assertIn("\033[36m♻72%", out)      # cache reuse >= 70: cyan

    def test_week_hidden_below_half_and_fast_mark(self):
        doc = stdin("", fast_mode=True, rate_limits={"five_hour": {"used_percentage": 5},
                                                     "seven_day": {"used_percentage": 49}})
        out = self.render(doc)
        self.assertIn("Opus·high⚡", out)
        self.assertNotIn("7d", out)

    def test_cache_five_minutes_and_expired(self):
        doc = stdin("", prompt_cache={"caching_observed": True, "warm": True, "ttl": "5m", "expires_at": NOW + 40})
        self.assertIn("cache 40s(5m)", self.render(doc))
        doc = stdin("", prompt_cache={"caching_observed": True, "warm": False, "ttl": "1h", "expires_at": None})
        self.assertIn("cache exp", self.render(doc))

    def test_cache_from_transcript_when_stdin_has_none(self):
        self.write(self.main, line("r1", "claude-opus-5-5", inp=1, cw=100, c1h=0,
                                   ts="2026-12-02T10:00:00Z"))
        when = tap.epoch("2026-12-02T10:00:00Z")
        doc = stdin(self.main)
        del doc["prompt_cache"]
        out = tap.render(doc, self.cfg, self.root, now=when + 60)
        self.assertIn("cache 4m(5m)", out)

    def test_unpriced_model_falls_back_on_claude_codes_cost(self):
        self.write(self.main, line("r1", "claude-unknown-9", inp=1000, out=1000))
        self.assertIn("$9.99", self.render(stdin(self.main)))
        self.assertIn("tok 2k", self.render(stdin(self.main)))

    def test_without_transcript_only_documented_fields(self):
        out = self.render(stdin("/nowhere/" + SID + ".jsonl"))
        self.assertEqual(out, "Opus·high │ ctx 75% │ $9.99 (10$/h) │ ♻50% │ cache 30m │ time 1h0m"
                              " │ 5h 23% ↺1h2m │ 7d 55%")

    def test_narrow_terminal_drops_the_least_useful_first(self):
        self.standard()
        with mock.patch.dict(os.environ, {"COLUMNS": "40"}):
            out = self.render(stdin(self.main))
        self.assertLessEqual(tap.visible(out), 36)
        self.assertTrue(out.startswith("Opus+·high"))
        self.assertNotIn("time", out)


class PriceTests(Base):
    def test_table_loads_whole_and_matches_ids(self):
        prices = tap.load_prices(PRICES)
        self.assertEqual(len(prices), len(json.loads(read_file(PRICES))["models"]))
        name = lambda m: (tap.price_for(prices, m) or {}).get("name")  # noqa: E731
        self.assertEqual(name("claude-opus-5-5"), "Claude Opus 5.5")
        self.assertEqual(name("claude-opus-5"), "Claude Opus 5")
        self.assertEqual(name("claude-opus-4-20250514"), "Claude Opus 4")
        self.assertEqual(name("claude-opus-4-1-20250805"), "Claude Opus 4.1")
        self.assertEqual(name("claude-haiku-4-5-20251001"), "Claude Haiku 4.5")
        self.assertEqual(name("anthropic.claude-sonnet-5-5"), "Claude Sonnet 5.5")
        self.assertEqual(name("claude-opus-5-5[1m]"), "Claude Opus 5.5")
        self.assertIsNone(name("claude-opus-4-9"))
        self.assertIsNone(name("<synthetic>"))

    def test_cost_rules(self):
        p = tap.price_for(tap.load_prices(PRICES), "claude-opus-5-5")
        self.assertAlmostEqual(tap.cost_of(p, 1e6, 0, 0, 0, 0, 0, False), 4)
        self.assertAlmostEqual(tap.cost_of(p, 0, 0, 0, 1e6, 0, 0, False), 5)        # no split: 5 min write
        self.assertAlmostEqual(tap.cost_of(p, 0, 0, 0, 1e6, 1e6, 0, False), 8)      # 1 h write
        self.assertAlmostEqual(tap.cost_of(p, 0, 0, 1e6, 0, 0, 0, False), 0.2)      # cache read
        self.assertAlmostEqual(tap.cost_of(p, 1e6, 1e6, 0, 0, 0, 0, True), 48)      # fast: 8 + 40
        self.assertAlmostEqual(tap.cost_of(p, 0, 0, 1e6, 0, 0, 0, True), 0.4)       # cache read x fast
        h = tap.price_for(tap.load_prices(PRICES), "claude-haiku-5-5")
        self.assertAlmostEqual(tap.cost_of(h, 1e5, 0, 0, 0, 0, 0, False), 0.01)
        self.assertAlmostEqual(tap.cost_of(h, 1e5 + 1, 0, 0, 0, 0, 0, False), 0.0500005)  # over 100k

    def test_bad_price_entries_are_ignored(self):
        path = os.path.join(self.root, "p.json")
        self.write(path, json.dumps({"models": [{"match": "x", "input": "5"}, {"match": ""}, 3,
                                                {"match": "ok-1", "input": 1, "output": 1, "cache_read": 0,
                                                 "cache_write_5m": 1, "cache_write_1h": 2}]}), "w")
        self.assertEqual(len(tap.load_prices(path)), 1)
        self.assertEqual(tap.load_prices(os.path.join(self.root, "missing.json")), [])


class IncrementalTests(Base):
    def scan(self, cache, budget=16 << 20):
        return tap.scan(self.main, cache, tap.load_prices(PRICES), budget, 5.0)

    def test_second_refresh_reads_only_the_appended_tail(self):
        self.standard()
        cache = {"files": {}}
        self.assertTrue(self.scan(cache))
        size = os.path.getsize(self.main)
        self.assertEqual(cache["files"][self.main]["off"], size)
        added = line("r2", "claude-opus-5-5", inp=5000)
        self.write(self.main, added)
        calls = []
        real = tap.read_more

        def spy(path, ent, *a):
            start = ent["off"]
            used = real(path, ent, *a)
            calls.append((os.path.basename(path), start, used))
            return used
        with mock.patch.object(tap, "read_more", spy):
            self.assertTrue(self.scan(cache))
        self.assertEqual(calls, [(SID + ".jsonl", size, len(added.encode()))])  # the sub file: not read
        self.assertEqual(tap.totals(cache)["fresh"], 370000 + 5000)

    def test_cache_persists_between_runs(self):
        self.standard()
        self.render(stdin(self.main))
        path = os.path.join(self.root, ".claude-advisor", "state", "statusline", SID + ".json")
        saved = json.loads(read_file(path))
        self.assertEqual(saved["files"][self.main]["off"], os.path.getsize(self.main))
        self.assertLess(os.path.getsize(path), 4096)
        self.assertFalse(os.path.exists(path + ".tmp"))
        self.assertEqual(self.render(stdin(self.main)), self.render(stdin(self.main)))

    def test_over_budget_the_detail_waits_and_the_line_prints(self):
        for i in range(400):
            self.write(self.main, line("r%d" % i, "claude-opus-5-5", inp=1000, out=10))
        cfg = ac.merge(self.cfg, {"statusline": {"budget_mb": 0.01}})  # about 10 KB per refresh
        out = self.render(stdin(self.main), cfg)
        self.assertIn("$9.99", out)          # Claude Code's figure while the reading catches up
        self.assertNotIn("tok", out)
        self.assertIn("5h 23%", out)
        for _ in range(100):
            out = self.render(stdin(self.main), cfg)
            if "tok" in out:
                break
        self.assertIn("tok 404k", out)       # caught up over several refreshes, nothing counted twice

    def test_double_count_across_files_and_lines(self):
        self.write(self.main, line("r1", "claude-opus-5-5", inp=1000) * 3)
        self.write(self.sub, line("r1", "claude-opus-5-5", inp=1000))   # a copied response
        cache = {"files": {}}
        self.scan(cache)
        self.assertEqual(tap.totals(cache)["fresh"], 1000)

    def test_the_last_line_of_a_response_holds_its_final_counts(self):
        self.write(self.main, line("r1", "claude-opus-5-5", inp=1000, out=1))
        cache = {"files": {}}
        self.scan(cache)
        self.assertEqual(tap.totals(cache)["fresh"], 1001)       # shown while it may still grow
        self.write(self.main, line("r1", "claude-opus-5-5", inp=1000, out=500))
        self.scan(cache)
        self.assertEqual(tap.totals(cache)["fresh"], 1500)
        self.write(self.main, line("r2", "claude-opus-5-5", inp=10))
        self.scan(cache)
        self.assertEqual(tap.totals(cache)["fresh"], 1510)
        self.assertEqual(cache["files"][self.main]["ids"], ["r1"])

    def test_a_damaged_cache_is_read_again_not_trusted(self):
        self.standard()
        good = self.render(stdin(self.main))
        path = os.path.join(self.root, ".claude-advisor", "state", "statusline", SID + ".json")
        saved = json.loads(read_file(path))
        for damage in ({"fresh": "lots"}, {"off": -5}, {"pending": {"key": 1}}, {"models": [3]}, {"ident": "x"}):
            bad = json.loads(json.dumps(saved))
            bad["files"][self.main].update(damage)
            self.write(path, json.dumps(bad), "w")
            self.assertEqual(self.render(stdin(self.main)), good, damage)
        self.write(path, "{not json", "w")
        self.assertEqual(self.render(stdin(self.main)), good)

    def test_truncated_or_replaced_file_restarts_its_count(self):
        self.write(self.main, line("r1", "claude-opus-5-5", inp=1000) + line("r2", "claude-opus-5-5", inp=1000))
        cache = {"files": {}}
        self.scan(cache)
        self.assertEqual(tap.totals(cache)["fresh"], 2000)
        self.write(self.main, line("r9", "claude-opus-5-5", inp=7), "w")    # shorter: truncated
        self.scan(cache)
        self.assertEqual(tap.totals(cache)["fresh"], 7)
        other = line("q1", "claude-opus-5-5", inp=3) + line("q2", "claude-opus-5-5", inp=4) * 2
        self.write(self.main + ".new", other, "w")
        os.replace(self.main + ".new", self.main)                          # replaced, longer
        self.scan(cache)
        self.assertEqual(tap.totals(cache)["fresh"], 7)

    def test_a_line_being_written_is_not_counted_until_complete(self):
        whole = line("r1", "claude-opus-5-5", inp=1000)
        self.write(self.main, whole[:30])
        cache = {"files": {}}
        self.scan(cache)
        self.assertEqual(cache["files"][self.main]["off"], 0)
        self.write(self.main, whole[30:])
        self.scan(cache)
        self.assertEqual(tap.totals(cache)["fresh"], 1000)


class HostileTests(Base):
    def test_bad_and_giant_lines_and_wrong_types(self):
        giant = '{"type":"assistant","usage":"' + "x" * (5 << 20) + '"}\n'
        self.write(self.main, "not json\n{\n[1,2]\nnull\n" + giant)
        self.write(self.main, json.dumps({"type": "assistant", "message": {"usage": {
            "input_tokens": "100", "output_tokens": True, "cache_read_input_tokens": -5,
            "cache_creation_input_tokens": float("nan")}}}) + "\n")
        self.write(self.main, json.dumps({"type": "assistant", "message": {"model": {"x": 1}, "usage": []}}) + "\n")
        self.write(self.main, b"\xff\xfe garbage\n".decode("latin-1"))
        self.write(self.main, line("ok", "claude-opus-5-5", inp=1234))
        cache = {"files": {}}
        self.assertTrue(tap.scan(self.main, cache, tap.load_prices(PRICES), 64 << 20, 10.0))
        self.assertEqual(tap.totals(cache)["fresh"], 1234)
        self.assertTrue(cache["files"][self.main]["off"] == os.path.getsize(self.main))

    def test_giant_line_over_several_refreshes(self):
        self.write(self.main, '{"type":"assistant","x":"' + "y" * (6 << 20) + '"}\n')
        self.write(self.main, line("ok", "claude-opus-5-5", inp=42))
        cache, prices = {"files": {}}, tap.load_prices(PRICES)
        for _ in range(20):
            if tap.scan(self.main, cache, prices, 1 << 20, 5.0):
                break
        self.assertEqual(tap.totals(cache)["fresh"], 42)

    def test_transcript_paths_that_leave_the_expected_place(self):
        self.standard()
        outside = os.path.join(self.root, "elsewhere.jsonl")
        self.write(outside, line("z", "claude-opus-5-5", inp=999999))
        for p in (outside, self.tdir + "/../transcripts/" + SID + ".jsonl", "relative/" + SID + ".jsonl",
                  self.main[:-6] + ".txt", 42, None, "", "/etc/passwd"):
            out = self.render(stdin(p))
            self.assertNotIn("tok", out, p)
            self.assertIn("Opus", out)

    def test_sub_agent_links_are_not_followed(self):
        self.standard()
        secret_dir = os.path.join(self.root, "secret")
        os.makedirs(secret_dir)
        self.write(os.path.join(secret_dir, "x.jsonl"), line("bad", "claude-opus-5-5", inp=777777))
        try:
            os.symlink(secret_dir, os.path.join(self.tdir, SID, "linked"))
            os.symlink(os.path.join(secret_dir, "x.jsonl"), os.path.join(self.tdir, SID, "subagents", "l.jsonl"))
        except (OSError, NotImplementedError):
            self.skipTest("no symlinks here")
        self.assertEqual(tap.sub_files(self.main), [self.sub])

    def test_control_characters_never_reach_the_terminal(self):
        evil = "\033[31mEvil\033]0;title\007\r\n\x9b2J"
        self.write(self.main, line("r1", evil, inp=10) + line("r2", "claude-opus-5-5", inp=10))
        doc = stdin(self.main, model={"display_name": evil}, effort={"level": "\033[5mhigh"})
        out = self.render(doc)
        for bad in ("\033", "\007", "\r", "\n", "\x9b"):
            self.assertNotIn(bad, out)
        self.assertTrue(out.startswith("[31mEvil]0;title2J+"))
        cfg = ac.merge(self.cfg, {"statusline": {"color": True}})
        coloured = self.render(doc, cfg)
        self.assertEqual(set(__import__("re").findall(r"\033\[[0-9;]*m", coloured)) - set(tap.COL.values()), set())

    def test_wrong_typed_stdin_and_config(self):
        doc = {"model": "x", "context_window": {"used_percentage": "75"}, "cost": [], "rate_limits": 5,
               "prompt_cache": {"caching_observed": True, "ttl": 7, "expires_at": "soon"}, "effort": "high",
               "transcript_path": {"a": 1}, "session_id": ["x"]}
        cfg = ac.merge(self.cfg, {"statusline": {"segments": "all", "budget_mb": "lots", "prices": 5}})
        out = tap.render(doc, cfg, self.root, now=NOW)
        self.assertTrue(out.startswith("?"))


class CliTests(Base):
    def run_tap(self, text, *args, env=None):
        script = os.path.join(TOOLS, "statusline_tap.py")
        return subprocess.run([sys.executable, script] + list(args), input=text.encode("utf-8"),
                              capture_output=True, cwd=self.root, timeout=60,
                              env=dict(os.environ, CLAUDE_PROJECT_DIR=self.root, **(env or {})))

    def test_empty_garbage_and_full_stdin(self):
        for text in ("", "{", "[]", "null", "\x00\x01", '{"model": {"display_name": 5}}'):
            r = self.run_tap(text)
            self.assertEqual(r.returncode, 0, text)
            self.assertEqual(r.stderr, b"", text)
        self.standard()
        doc = stdin(self.main, workspace={"project_dir": self.root})
        r = self.run_tap(json.dumps(doc))
        self.assertEqual(r.returncode, 0)
        out = r.stdout.decode("utf-8")
        self.assertIn("tok 370k", out)
        saved = json.loads(read_file(os.path.join(self.root, ".claude-advisor", "state", "quota.json")))
        self.assertEqual(saved["five_hour"]["used_percentage"], 23.5)    # the quota reading is still written
        self.assertEqual(set(saved), {"at", "source", "five_hour", "seven_day"})

    def test_then_keeps_a_previous_status_line(self):
        r = self.run_tap(json.dumps(stdin("")), "--then", "echo theirs")
        self.assertEqual(r.stdout.decode().strip(), "theirs")
        r = self.run_tap(json.dumps(stdin("")), "--then")             # no command given: ours
        self.assertIn("Opus", r.stdout.decode())

    def test_outside_any_project_still_prints(self):
        script = os.path.join(TOOLS, "statusline_tap.py")
        bare = self.scratch()
        r = subprocess.run([sys.executable, script], input=json.dumps(stdin("")).encode(), capture_output=True,
                           cwd=bare, timeout=60, env={k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"})
        self.assertEqual(r.returncode, 0)
        self.assertIn("Opus", r.stdout.decode())
