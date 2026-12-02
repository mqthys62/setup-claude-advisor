import json
import os
import unittest

from helpers import read_file, ScratchCase, ac, git, make_handback, make_project

import gate
import land

GOOD = "def add(a, b):\n    return b + a\n"


class GateLandTests(ScratchCase):
    def project(self, name="proj", **kw):
        root = os.path.join(self.scratch(), name)
        os.makedirs(root)
        cfg = make_project(root, **kw)
        return root, cfg

    def gate(self, root, cfg, lot, hb):
        return gate.run_gate(root, cfg, lot, hb)

    def test_green_gate_then_land_commits_only_the_lot(self):
        root, cfg = self.project("my proj")  # a space in the path
        hb = make_handback(root, "l1", GOOD, {"tests/test_add.py": "# new test\n"})
        # another session's stray work in the shared tree: must not be committed
        with open(os.path.join(root, "notes-of-someone.txt"), "w") as f:
            f.write("not ours\n")
        with open(os.path.join(root, "check.py"), "a") as f:
            f.write("# someone's uncommitted edit\n")
        rec = self.gate(root, cfg, "l1", hb)
        self.assertTrue(rec["green"], rec["problems"])
        self.assertEqual(rec["files"], ["app.py", "tests/test_add.py"])
        # the gate tree is a clean checkout at the head with the patch, not the dirty shared tree
        self.assertNotIn("someone", read_file(os.path.join(rec["worktree"], "check.py")))
        ok, out = land.land(root, cfg, "l1", entry=os.path.join(hb, "entry.md"), apply=False)
        self.assertTrue(ok, out)
        self.assertIn("dry run", out[0])
        self.assertEqual(git(root, "log", "--oneline").count("\n"), 1)  # nothing committed yet
        ok, out = land.land(root, cfg, "l1", entry=os.path.join(hb, "entry.md"), apply=True)
        self.assertTrue(ok, out)
        committed = git(root, "show", "--name-only", "--format=", "HEAD").split()
        self.assertEqual(sorted(committed), ["HANDOFF.md", "app.py", "tests/test_add.py"])
        msg = git(root, "log", "-1", "--format=%B")
        self.assertIn("l1: change add", msg)
        self.assertIn("Gated on", msg)
        handoff = read_file(os.path.join(root, "HANDOFF.md"))
        self.assertLess(handoff.index("### lot l1 ("), handoff.index("### older entry"))
        self.assertNotIn("{T}", handoff)
        status = git(root, "status", "--porcelain")
        self.assertIn("notes-of-someone.txt", status)
        self.assertIn(" M check.py", status)
        self.assertIn("not pushed", out[-1])
        # the landing is recorded in the gate record (the tracker reads it) and is never repeated
        rec = ac.read_json(os.path.join(ac.path_in(root, cfg["paths"]["gates"]), "l1.json"))
        self.assertEqual(rec["landed"], git(root, "rev-parse", "HEAD").strip())
        ok, out = land.land(root, cfg, "l1", apply=True, allow_missing_docs=True)
        self.assertFalse(ok)
        self.assertTrue(any("already landed" in p for p in out), out)

    def test_red_suite_never_lands(self):
        root, cfg = self.project()
        hb = make_handback(root, "l2", "FAIL = 1\n")
        rec = self.gate(root, cfg, "l2", hb)
        self.assertFalse(rec["green"])
        self.assertTrue(any("test failed" in p for p in rec["problems"]))
        ok, out = land.land(root, cfg, "l2", apply=True, allow_missing_docs=True)
        self.assertFalse(ok)
        self.assertIn("red", out[0])
        self.assertEqual(git(root, "log", "--oneline").count("\n"), 1)

    def test_no_test_command_cannot_be_green(self):
        root, cfg = self.project(test_cmd="")
        hb = make_handback(root, "l3", GOOD)
        rec = self.gate(root, cfg, "l3", hb)
        self.assertFalse(rec["green"])
        self.assertTrue(any("no test command" in p for p in rec["problems"]))

    def test_list_mismatch_is_red(self):
        root, cfg = self.project()
        hb = make_handback(root, "l4", GOOD, {"extra.txt": "x\n"}, list_override="M\tapp.py\n")
        rec = self.gate(root, cfg, "l4", hb)
        self.assertFalse(rec["green"])
        self.assertTrue(any("not in list.txt: A extra.txt" in p for p in rec["problems"]))

    def test_checksum_mismatch_is_red(self):
        root, cfg = self.project()
        hb = make_handback(root, "l5", GOOD)
        with open(os.path.join(hb, "commit-msg.txt"), "a") as f:
            f.write("tampered\n")
        rec = self.gate(root, cfg, "l5", hb)
        self.assertFalse(rec["green"])
        self.assertIn("checksum differs: commit-msg.txt", rec["problems"])

    def test_checksum_entry_escaping_folder_is_red(self):
        root, cfg = self.project()
        hb = make_handback(root, "l6", GOOD)
        with open(os.path.join(hb, "sha256.txt"), "a") as f:
            f.write("%s  ../../app.py\n" % ("0" * 64))
        rec = self.gate(root, cfg, "l6", hb)
        self.assertFalse(rec["green"])
        self.assertTrue(any("outside the hand-back folder" in p for p in rec["problems"]))

    def test_patch_that_does_not_apply_is_red(self):
        root, cfg = self.project()
        hb = make_handback(root, "l7", GOOD)
        # main moves under the worker: the same lines changed differently
        with open(os.path.join(root, "app.py"), "w") as f:
            f.write("def add(x, y):\n    return x + y  # moved\n")
        git(root, "commit", "-qam", "main moved")
        rec = self.gate(root, cfg, "l7", hb)
        self.assertFalse(rec["green"])
        self.assertTrue(any("does not apply" in p for p in rec["problems"]))

    def test_missing_patch_is_red(self):
        root, cfg = self.project()
        hb = os.path.join(root, ".hb", "empty")
        os.makedirs(hb)
        rec = self.gate(root, cfg, "l8", hb)
        self.assertFalse(rec["green"])
        self.assertIn("missing diff.patch", rec["problems"])

    def test_gate_tree_never_reused(self):
        root, cfg = self.project()
        hb = make_handback(root, "l9", GOOD)
        self.assertTrue(self.gate(root, cfg, "l9", hb)["green"])
        rec = self.gate(root, cfg, "l9", hb)
        self.assertFalse(rec["green"])
        self.assertTrue(any("never reused" in p for p in rec["problems"]))

    def test_land_refuses_when_head_moved(self):
        root, cfg = self.project()
        hb = make_handback(root, "m1", GOOD)
        self.assertTrue(self.gate(root, cfg, "m1", hb)["green"])
        with open(os.path.join(root, "README"), "w") as f:
            f.write("x\n")
        git(root, "add", "README")
        git(root, "commit", "-qm", "other landing")
        ok, out = land.land(root, cfg, "m1", entry=os.path.join(hb, "entry.md"), apply=True)
        self.assertFalse(ok)
        self.assertTrue(any("HEAD moved" in l for l in out))

    def test_land_refuses_staged_foreign_files(self):
        root, cfg = self.project()
        hb = make_handback(root, "m2", GOOD)
        self.assertTrue(self.gate(root, cfg, "m2", hb)["green"])
        with open(os.path.join(root, "foreign.txt"), "w") as f:
            f.write("x\n")
        git(root, "add", "foreign.txt")
        ok, out = land.land(root, cfg, "m2", entry=os.path.join(hb, "entry.md"), apply=True)
        self.assertFalse(ok)
        self.assertTrue(any("already staged" in l for l in out))

    def test_land_refuses_dirty_lot_file(self):
        root, cfg = self.project()
        hb = make_handback(root, "m3", GOOD)
        self.assertTrue(self.gate(root, cfg, "m3", hb)["green"])
        with open(os.path.join(root, "app.py"), "a") as f:
            f.write("# local edit\n")
        ok, out = land.land(root, cfg, "m3", entry=os.path.join(hb, "entry.md"), apply=True)
        self.assertFalse(ok)
        self.assertTrue(any("uncommitted changes" in l for l in out))

    def test_land_refuses_patch_changed_after_gate(self):
        root, cfg = self.project()
        hb = make_handback(root, "m4", GOOD)
        self.assertTrue(self.gate(root, cfg, "m4", hb)["green"])
        with open(os.path.join(hb, "diff.patch"), "a") as f:
            f.write("\n")
        ok, out = land.land(root, cfg, "m4", entry=os.path.join(hb, "entry.md"), apply=True)
        self.assertFalse(ok)
        self.assertTrue(any("patch changed" in l for l in out))

    def test_land_requires_state_docs(self):
        root, cfg = self.project()
        hb = make_handback(root, "m5", GOOD)
        self.assertTrue(self.gate(root, cfg, "m5", hb)["green"])
        ok, out = land.land(root, cfg, "m5", entry=None, apply=False)
        self.assertFalse(ok)
        self.assertTrue(any("HANDOFF.md is not in the lot" in l for l in out))
        ok, out = land.land(root, cfg, "m5", entry=None, apply=False, allow_missing_docs=True)
        self.assertTrue(ok, out)

    def test_land_without_gate(self):
        root, cfg = self.project()
        ok, out = land.land(root, cfg, "never-gated", apply=True)
        self.assertFalse(ok)
        self.assertIn("no gate record", out[0])

    def test_journal_marker_must_be_unique(self):
        root, cfg = self.project()
        hp = os.path.join(root, "H.md")
        with open(hp, "w") as f:
            f.write("no marker\n")
        with self.assertRaises(SystemExit):
            land.insert_entry(hp, "<!-- advisor:journal -->", "x", "10:00")
        with open(hp, "w") as f:
            f.write("<!-- advisor:journal -->")  # marker at the very end, no newline
        self.assertEqual(land.insert_entry(hp, "<!-- advisor:journal -->", "e {T}\n", "10:00"),
                         "<!-- advisor:journal -->\ne 10:00\n")

    def test_lot_name_validated(self):
        with self.assertRaises(SystemExit):
            gate.main(["../evil"])


if __name__ == "__main__":
    unittest.main()
