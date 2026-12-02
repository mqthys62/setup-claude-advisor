import datetime
import io
import json
import os
import sys
import unittest
from unittest import mock

from helpers import TOOLS, ScratchCase, ac, run

import quota_gauge as qg
import statusline_tap as tap

Q = ac.DEFAULTS["quota"]
WEEK = 7 * 86400
NOW = 1_800_000_000.0


def reading(used, reset_in_h, five=None, at=NOW):
    r = {"at": at, "seven_day": {"used_percentage": used, "resets_at": at + reset_in_h * 3600}}
    if five is not None:
        r["five_hour"] = {"used_percentage": five, "resets_at": at + 3600}
    return r


class ComputeTests(unittest.TestCase):
    def advise(self, r, hist=(), bonus=0, q=None):
        return qg.compute(q or Q, r, list(hist), NOW, max_workers=2, bonus=bonus, fallback=1)

    def test_no_reading_gives_fallback(self):
        self.assertEqual(self.advise(None)["agents"], 1)
        self.assertEqual(self.advise({"at": NOW})["agents"], 1)

    def test_under_the_line(self):
        g = self.advise(reading(20.0, 84))  # half the week gone, line about 50
        self.assertEqual(g["agents"], 2)
        self.assertAlmostEqual(g["elapsed"], 0.5)
        self.assertAlmostEqual(g["line"], 95 * 0.5 + 5 * 0.5)

    def test_close_to_the_line_one_worker(self):
        self.assertEqual(self.advise(reading(52.0, 84))["agents"], 1)

    def test_well_over_the_line_none(self):
        self.assertEqual(self.advise(reading(60.0, 84))["agents"], 0)

    def test_spent(self):
        g = self.advise(reading(95.0, 10))
        self.assertEqual(g["agents"], 0)
        self.assertIn("spent", g["why"])

    def test_five_hour_window_full(self):
        self.assertEqual(self.advise(reading(10.0, 84, five=90))["agents"], 0)

    def test_reading_older_than_reset_means_new_week(self):
        g = qg.compute(Q, reading(99.0, 1, at=NOW - 7200), [], NOW, 2)
        self.assertEqual(g["agents"], 2)

    def test_near_reset_bonus_only_when_configured(self):
        r = reading(40.0, 20)  # 88 % of the week gone, line about 84
        hist = [{"at": NOW - 4 * 3600, "used": 39.0, "reset": NOW + 20 * 3600}]
        self.assertEqual(self.advise(r, hist)["agents"], 2)
        self.assertEqual(self.advise(r, hist, bonus=1)["agents"], 3)

    def test_fast_burn_projected_over_target_slows_down(self):
        r = reading(40.0, 84)
        hist = [{"at": NOW - 3 * 3600, "used": 25.0, "reset": NOW + 84 * 3600}]  # 5 %/h
        g = self.advise(r, hist)
        self.assertGreater(g["proj"], 95)
        self.assertEqual(g["agents"], 1)

    def test_history_of_another_week_ignored(self):
        r = reading(20.0, 84)
        hist = [{"at": NOW - 3 * 3600, "used": 1.0, "reset": NOW - 999}]
        self.assertIsNone(self.advise(r, hist)["rate"])

    def test_max_zero_never_launches(self):
        g = qg.compute(Q, reading(1.0, 160), [], NOW, max_workers=0)
        self.assertEqual(g["agents"], 0)

    def test_line_text(self):
        self.assertIn("worker(s)", qg.line(self.advise(reading(20.0, 84))))
        self.assertIn("fallback", qg.line(self.advise(None)))


class ResetTests(unittest.TestCase):
    def test_next_reset_is_in_the_future_within_a_week(self):
        now = datetime.datetime(2030, 1, 2, 12, 0).timestamp()  # a Wednesday
        r = qg.next_reset("monday", "09:00", now)
        d = datetime.datetime.fromtimestamp(r)
        self.assertEqual((d.weekday(), d.hour, d.minute), (0, 9, 0))
        self.assertTrue(0 < r - now <= WEEK)
        same_day_later = qg.next_reset("wednesday", "13:00", now)
        self.assertAlmostEqual(same_day_later - now, 3600, delta=1)
        same_day_past = qg.next_reset("wednesday", "11:00", now)
        self.assertGreater(same_day_past - now, 6 * 86400)

    def test_next_reset_unconfigured(self):
        self.assertIsNone(qg.next_reset("", "09:00", NOW))
        self.assertIsNone(qg.next_reset("funday", "09:00", NOW))


class TapTests(ScratchCase):
    def test_extract_keeps_only_numbers(self):
        doc = {"session_id": "s", "model": {"display_name": "M"}, "rate_limits": {
            "five_hour": {"used_percentage": 23.5, "resets_at": 1738425600},
            "seven_day": {"used_percentage": 41.2, "resets_at": 1738857600, "extra": "x"}},
            "cost": {"total_cost_usd": 1}}
        r = tap.extract(doc, now=5)
        self.assertEqual(r, {"at": 5, "source": "statusline",
                             "five_hour": {"used_percentage": 23.5, "resets_at": 1738425600},
                             "seven_day": {"used_percentage": 41.2, "resets_at": 1738857600}})

    def test_extract_hostile_values(self):
        self.assertIsNone(tap.extract({}))
        self.assertIsNone(tap.extract({"rate_limits": None}))
        self.assertIsNone(tap.extract({"rate_limits": {"seven_day": {"used_percentage": "99"}}}))
        self.assertIsNone(tap.extract({"rate_limits": {"seven_day": {"used_percentage": True}}}))
        r = tap.extract({"rate_limits": {"seven_day": {"used_percentage": 3, "resets_at": "soon"}}})
        self.assertIsNone(r["seven_day"]["resets_at"])

    def test_tap_cli_writes_reading_and_survives_garbage(self):
        root = self.scratch()
        os.makedirs(os.path.join(root, ".claude-advisor"))
        with open(os.path.join(root, ".claude-advisor", "config.json"), "w") as f:
            json.dump({"project": "x"}, f)
        script = os.path.join(TOOLS, "statusline_tap.py")
        doc = {"model": {"display_name": "Model"}, "workspace": {"project_dir": root}, "cwd": root,
               "rate_limits": {"seven_day": {"used_percentage": 12, "resets_at": NOW}}}
        import subprocess
        r = subprocess.run([sys.executable, script], input="", capture_output=True, text=True, cwd=root)
        self.assertEqual(r.returncode, 0)
        r = subprocess.run([sys.executable, script], input=json.dumps(doc), capture_output=True, text=True, cwd=root)
        self.assertEqual(r.returncode, 0)
        # sca4: the full line hides the week below 50 % (the owner's line); the short line still has it
        self.assertIn("Model", r.stdout)
        self.assertEqual(tap.short_line(doc, tap.extract(doc)), "Model | week 12 %")
        with open(os.path.join(root, ".claude-advisor", "state", "quota.json")) as f:
            saved = json.load(f)
        self.assertEqual(saved["seven_day"]["used_percentage"], 12.0)
        r = subprocess.run([sys.executable, script], input="not json{", capture_output=True, text=True, cwd=root)
        self.assertEqual(r.returncode, 0)
        r = subprocess.run([sys.executable, script, "--then", "echo theirs"], input=json.dumps(doc),
                           capture_output=True, text=True, cwd=root)
        self.assertEqual(r.stdout.strip(), "theirs")


class GaugeFileTests(ScratchCase):
    def project(self, quota=None):
        root = self.scratch()
        os.makedirs(os.path.join(root, ".claude-advisor"))
        with open(os.path.join(root, ".claude-advisor", "config.json"), "w") as f:
            json.dump({"project": "x", "quota": quota or {}}, f)
        return root, ac.load_config(root)

    def test_manual_source_round_trip_and_history(self):
        root, cfg = self.project({"source": "manual", "reset_weekday": "monday", "reset_time": "09:00"})
        qg.set_used(root, cfg, 30, five=10, now=NOW)
        g = qg.gauge(root, cfg, now=NOW + 60)
        self.assertEqual(g["used"], 30.0)
        qg.gauge(root, cfg, now=NOW + 120)  # same reading: history not duplicated
        hist = qg.history(ac.path_in(root, cfg["quota"]["history"]))
        self.assertEqual(len(hist), 1)

    def test_manual_without_reset_refused(self):
        root, cfg = self.project({"source": "manual"})
        with self.assertRaises(SystemExit):
            qg.set_used(root, cfg, 30)

    def test_source_none_and_corrupt_file(self):
        root, cfg = self.project({"source": "none"})
        self.assertEqual(qg.gauge(root, cfg, now=NOW)["agents"], cfg["workers"]["fallback"])
        root, cfg = self.project()
        os.makedirs(os.path.join(root, ".claude-advisor", "state"))
        with open(os.path.join(root, ".claude-advisor", "state", "quota.json"), "w") as f:
            f.write("{broken")
        self.assertEqual(qg.gauge(root, cfg, now=NOW)["agents"], 1)

    def test_session_start_never_fails(self):
        empty = self.scratch()
        r = run([sys.executable, os.path.join(TOOLS, "quota_gauge.py"), "--session-start"], empty,
                env=dict(os.environ, CLAUDE_PROJECT_DIR=empty, PYTHONDONTWRITEBYTECODE="1"))
        self.assertEqual(r.returncode, 0)
        self.assertIn("[advisor]", r.stdout)


if __name__ == "__main__":
    unittest.main()
