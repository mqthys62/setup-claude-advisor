import json
import os
import subprocess
import sys
import unittest

from helpers import HOOKS, ScratchCase, ac

import advisor_guard as guard
import lot_cost
import machine_free


class GuardTests(unittest.TestCase):
    BLOCKED = [
        "rm -rf build", "rm file.txt", "/bin/rm x", "cd src && rm -r old", "ls; rm x", "echo hi | xargs rm",
        "sudo apt install x", "FOO=1 sudo make", "nohup rm x &", "timeout 10 rm x", "find . -name '*.tmp' -delete",
        "find . -exec rm {} ;", "git clean -fdx", "git -C sub clean -f", "git reset --hard HEAD~1",
        "git push --force origin main", "git push -f", "git push origin +main", "git push --force-with-lease",
        "bash -c 'rm -rf /tmp/x'", "sh -c \"cd x && sudo ls\"", "rmdir empty", "shred secret.txt",
        "(cd a; rm b)", "echo 'unbalanced",
    ]
    ALLOWED = [
        "ls -la", "git status", "git commit -m 'do not rm anything'", "echo rm", "grep -r sudo docs/",
        "python3 -m pytest -q", "git push origin main", "git reset --soft HEAD~1", "npm run format",
        "find . -name '*.py'", "cat rm.txt", "git log --grep=clean", "./scripts/rmdir_helper.sh --help",
    ]

    def test_blocked_commands(self):
        for cmd in self.BLOCKED:
            code, msg = guard.decide({"tool_name": "Bash", "tool_input": {"command": cmd}}, "/nonexistent")
            self.assertEqual(code, 2, cmd)
            self.assertTrue(msg.startswith("Blocked by the project guard"), cmd)

    def test_allowed_commands(self):
        for cmd in self.ALLOWED:
            code, msg = guard.decide({"tool_name": "Bash", "tool_input": {"command": cmd}}, "/nonexistent")
            self.assertEqual(code, 0, "%s -> %s" % (cmd, msg))

    def test_protected_paths(self):
        root = "/proj"
        ev = lambda p: {"tool_name": "Write", "tool_input": {"file_path": p}}  # noqa: E731
        for p in ("/proj/.env", ".env.local", "/proj/certs/server.pem", "deep/a/b.key", "/elsewhere/.env"):
            self.assertEqual(guard.decide(ev(p), root)[0], 2, p)
        for p in ("/proj/src/app.py", "/proj/environment.md", "/proj/docs/keys.md"):
            self.assertEqual(guard.decide(ev(p), root)[0], 0, p)
        nb = {"tool_name": "NotebookEdit", "tool_input": {"notebook_path": "/proj/.env"}}
        self.assertEqual(guard.decide(nb, root)[0], 2)

    def test_other_tools_pass(self):
        self.assertEqual(guard.decide({"tool_name": "Read", "tool_input": {"file_path": ".env"}}, "/p")[0], 0)
        self.assertEqual(guard.decide({}, "/p")[0], 0)

    def test_cli_exit_codes(self):
        script = os.path.join(HOOKS, "advisor_guard.py")

        def call(stdin):
            return subprocess.run([sys.executable, script], input=stdin, capture_output=True, text=True,
                                  env=dict(os.environ, CLAUDE_PROJECT_DIR="/nonexistent"))
        r = call(json.dumps({"tool_name": "Bash", "tool_input": {"command": "rm -rf x"}}))
        self.assertEqual(r.returncode, 2)
        self.assertIn("no rm", r.stderr)
        self.assertEqual(call(json.dumps({"tool_name": "Bash", "tool_input": {"command": "ls"}})).returncode, 0)
        self.assertEqual(call("garbage").returncode, 1)
        self.assertEqual(call("[1, 2]").returncode, 1)


class LotCostTests(ScratchCase):
    def test_spent_counts_each_message_once_and_skips_garbage(self):
        d = self.scratch()
        path = os.path.join(d, "agent-abc.jsonl")
        lines = [
            json.dumps({"message": {"id": "old", "usage": {"input_tokens": 999999}}}),
        ]
        with open(path, "w") as f:
            f.write("\n".join(lines) + "\n")
        offset = os.path.getsize(path)
        more = [
            json.dumps({"message": {"id": "m1", "usage": {"input_tokens": 10, "output_tokens": 1}}}),
            json.dumps({"message": {"id": "m1", "usage": {"input_tokens": 100, "output_tokens": 20,
                                                          "cache_read_input_tokens": 1000}}}),
            "{not json \"usage\"",
            json.dumps({"message": {"id": "m2", "usage": {"input_tokens": 0, "cache_creation": {
                "ephemeral_1h_input_tokens": 50}}}}),
            json.dumps({"message": "a string \"usage\""}),
        ]
        with open(path, "a") as f:
            f.write("\n".join(more) + "\n")
        t = lot_cost.spent(path, offset, ac.DEFAULTS["lot_cost"]["weights"])
        self.assertEqual(t["turns"], 2)
        self.assertEqual((t["input"], t["output"], t["cache_read"], t["cache_write_1h"]), (100, 20, 1000, 50))
        self.assertAlmostEqual(t["mteq"], round((100 + 5 * 20 + 0.1 * 1000 + 2 * 50) / 1e6, 2))

    def test_find_transcript_escapes_glob(self):
        d = self.scratch()
        open(os.path.join(d, "agent-x1.jsonl"), "w").close()
        pattern = os.path.join(d, "agent-{agent}.jsonl")
        self.assertTrue(lot_cost.find_transcript(pattern, "x1"))
        self.assertIsNone(lot_cost.find_transcript(pattern, "*"))

    def test_start_end_stats_cli(self):
        root = self.scratch()
        os.makedirs(os.path.join(root, ".claude-advisor", "state"))
        with open(os.path.join(root, ".claude-advisor", "config.json"), "w") as f:
            json.dump({"project": "x"}, f)
        with open(os.path.join(root, ".claude-advisor", "state", "quota.json"), "w") as f:
            json.dump({"at": 1, "seven_day": {"used_percentage": 10, "resets_at": 99}}, f)
        tr = os.path.join(root, "t.jsonl")
        open(tr, "w").close()
        env = dict(os.environ, CLAUDE_PROJECT_DIR=root, PYTHONDONTWRITEBYTECODE="1")
        script = os.path.join(os.path.dirname(lot_cost.__file__), "lot_cost.py")

        def call(*a):
            return subprocess.run([sys.executable, script] + list(a), capture_output=True, text=True, env=env,
                                  cwd=root)
        self.assertEqual(call("start", "l1", "backend", "--transcript", tr).returncode, 0)
        with open(tr, "a") as f:
            f.write(json.dumps({"message": {"id": "a", "usage": {"input_tokens": 2_000_000}}}) + "\n")
        with open(os.path.join(root, ".claude-advisor", "state", "quota.json"), "w") as f:
            json.dump({"at": 2, "seven_day": {"used_percentage": 13, "resets_at": 99}}, f)
        r = call("end", "l1")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("2.00 Mteq", r.stdout)
        self.assertIn("weekly 3.0 points", r.stdout)
        self.assertIn("backend", call("stats").stdout)
        self.assertNotEqual(call("end", "nope").returncode, 0)
        self.assertEqual(call("start", "l2", "docs").returncode, 0)  # no transcript: points only
        self.assertIn("tokens not measured", call("end", "l2").stdout)


class MachineFreeTests(ScratchCase):
    def cfg(self, **machine):
        return ac.merge(ac.DEFAULTS, {"machine": machine})

    def test_verdicts(self):
        root = self.scratch()
        self.assertEqual(machine_free.verdict(self.cfg(), root, set(), 0.1, 4)[0], 0)
        self.assertEqual(machine_free.verdict(self.cfg(), root, set(), 9.0, 4)[0], 1)
        self.assertEqual(machine_free.verdict(self.cfg(busy_processes=["Encoder"]), root, {"encoder.exe"}, 0, 4)[0], 1)
        self.assertEqual(machine_free.verdict(self.cfg(busy_processes=["encoder"]), root, None, 0, 4)[0], 2)
        os.makedirs(os.path.join(root, ".claude-advisor", "state"))
        open(os.path.join(root, ".claude-advisor", "state", "hands-off"), "w").close()
        code, why = machine_free.verdict(self.cfg(), root, set(), 0, 4)
        self.assertEqual(code, 1)
        self.assertIn("hands-off", why)

    def test_running_names_lists_something(self):
        names = machine_free.running_names()
        self.assertTrue(names is None or len(names) > 0)


if __name__ == "__main__":
    unittest.main()
