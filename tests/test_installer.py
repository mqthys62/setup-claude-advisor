import io
import json
import os
import sys
import unittest

from helpers import read_file, REPO, ScratchCase, ac, run

import install


def run_install(target, apply):
    lines = []
    refused = install.install(target, apply=apply, out=lines.append)
    return refused, lines


def snapshot(root):
    out = {}
    for d, _, files in os.walk(root):
        for f in files:
            p = os.path.join(d, f)
            with open(p, "rb") as g:
                out[os.path.relpath(p, root)] = g.read()
    return out


class InstallerTests(ScratchCase):
    def test_dry_run_writes_nothing(self):
        t = self.scratch()
        refused, lines = run_install(t, apply=False)
        self.assertEqual(refused, 0)
        self.assertEqual(os.listdir(t), [])
        self.assertTrue(any("dry run" in l for l in lines))

    def test_apply_then_second_run_changes_nothing(self):
        t = self.scratch()
        refused, _ = run_install(t, apply=True)
        self.assertEqual(refused, 0)
        for rel in (".claude/agents/worker.md", ".claude/skills/kickoff/SKILL.md", ".claude/hooks/advisor_guard.py",
                    ".claude-advisor/config.json", ".claude-advisor/tools/gate.py", "HANDOFF.md", "CLAUDE.md",
                    ".claude/skills/tracker/SKILL.md", ".claude/skills/study-feature/SKILL.md", ".claude-advisor/tools/tracker_build.py",
                    ".claude-advisor/tools/tracker_answers.py",
                    ".claude-advisor/tools/tools_check.py", ".claude-advisor/templates/skill.md",
                    ".claude-advisor/mcp.example.json", ".claude-advisor/prices.json"):
            self.assertTrue(os.path.isfile(os.path.join(t, rel)), rel)
        json.loads(read_file(os.path.join(t, ".claude-advisor", "mcp.example.json")))  # valid JSON
        json.loads(read_file(os.path.join(t, ".claude-advisor", "prices.json")))
        # the status line's reading cache goes into the git-ignored state folder
        d = ac.DEFAULTS
        self.assertTrue(d["statusline"]["cache"].startswith(d["paths"]["state"] + "/"))
        self.assertIn("mcp__*", read_file(os.path.join(t, ".claude", "agents", "worker.md")))
        # the tracker's default output and the study folder are git-ignored by the installed .gitignore
        self.assertIn("state/", read_file(os.path.join(t, ".claude-advisor", ".gitignore")))
        run(["git", "init", "-q"], t)
        for rel in (".claude-advisor/state/tracker.html", ".claude-advisor/study/x/evidence.md"):
            self.assertEqual(run(["git", "check-ignore", "-q", rel], t, check=False).returncode, 0, rel)
        # the kit's own root CLAUDE.md (for working ON the kit) is never installed into a target
        kit_claude = read_file(os.path.join(REPO, "CLAUDE.md"))
        self.assertNotIn(kit_claude.splitlines()[0], read_file(os.path.join(t, "CLAUDE.md")))
        for _, src in install.plan_files():
            self.assertTrue(src.startswith(install.TEMPLATE + os.sep), src)
        self.assertNotIn("CLAUDE.md", [rel for rel, _ in install.plan_files()])
        # the installer stays offline: no network module and no command run
        src = read_file(os.path.join(REPO, "install.py"))
        for mod in ("urllib", "socket", "http.client", "subprocess", "npx", "npm "):
            self.assertNotIn(mod, src)
        before = snapshot(t)
        refused, lines = run_install(t, apply=True)
        self.assertEqual(refused, 0)
        self.assertEqual(snapshot(t), before)
        self.assertIn("nothing to do: already installed and up to date", lines)
        self.assertFalse(any(".bak-" in p for p in before))

    def test_tools_keep_exec_bit(self):
        t = self.scratch()
        run_install(t, apply=True)
        src = os.path.join(REPO, "template", "dot-claude-advisor", "tools", "gate.py")
        dst = os.path.join(t, ".claude-advisor", "tools", "gate.py")
        self.assertEqual(os.stat(src).st_mode & 0o111, os.stat(dst).st_mode & 0o111)

    def test_target_with_spaces(self):
        t = os.path.join(self.scratch(), "my project (copy)")
        os.makedirs(t)
        refused, _ = run_install(t, apply=True)
        self.assertEqual(refused, 0)
        self.assertTrue(os.path.isfile(os.path.join(t, ".claude-advisor", "config.json")))

    def test_existing_claude_md_kept_and_block_appended_with_backup(self):
        t = self.scratch()
        own = "# My project\n\nOur own rules.\n"
        with open(os.path.join(t, "CLAUDE.md"), "w") as f:
            f.write(own)
        run_install(t, apply=True)
        text = read_file(os.path.join(t, "CLAUDE.md"))
        self.assertTrue(text.startswith(own.rstrip("\n")))
        self.assertEqual(text.count(install.BEGIN), 1)
        self.assertIn("@.claude-advisor/method.md", text)
        baks = [f for f in os.listdir(t) if f.startswith("CLAUDE.md.bak-")]
        self.assertEqual(len(baks), 1)
        self.assertEqual(read_file(os.path.join(t, baks[0])), own)
        # the user edits outside the block; a re-run leaves it alone
        with open(os.path.join(t, "CLAUDE.md"), "a") as f:
            f.write("\nA line added later.\n")
        snap = read_file(os.path.join(t, "CLAUDE.md"))
        refused, lines = run_install(t, apply=True)
        self.assertEqual(read_file(os.path.join(t, "CLAUDE.md")), snap)

    def test_block_inside_markers_is_refreshed(self):
        t = self.scratch()
        stale = "intro\n%s\nold block text\n%s\noutro\n" % (install.BEGIN, install.END)
        with open(os.path.join(t, "CLAUDE.md"), "w") as f:
            f.write(stale)
        run_install(t, apply=True)
        text = read_file(os.path.join(t, "CLAUDE.md"))
        self.assertTrue(text.startswith("intro\n") and text.endswith("outro\n"))
        self.assertNotIn("old block text", text)

    def test_broken_markers_refused(self):
        t = self.scratch()
        with open(os.path.join(t, "CLAUDE.md"), "w") as f:
            f.write("%s\nno end marker\n" % install.BEGIN)
        refused, lines = run_install(t, apply=True)
        self.assertEqual(refused, 1)
        self.assertTrue(any(l.startswith("refuse  CLAUDE.md") for l in lines))
        self.assertEqual(read_file(os.path.join(t, "CLAUDE.md")), "%s\nno end marker\n" % install.BEGIN)

    def test_crlf_claude_md_stays_crlf(self):
        t = self.scratch()
        with open(os.path.join(t, "CLAUDE.md"), "wb") as f:
            f.write(b"# Rules\r\nkeep\r\n")
        run_install(t, apply=True)
        data = read_file(os.path.join(t, "CLAUDE.md"), "rb")
        self.assertNotIn(b"\n", data.replace(b"\r\n", b""))

    def test_project_files_never_overwritten(self):
        t = self.scratch()
        run_install(t, apply=True)
        cfg_path = os.path.join(t, ".claude-advisor", "config.json")
        cfg = json.loads(read_file(cfg_path))
        cfg["project"] = "billing service"
        with open(cfg_path, "w") as f:
            json.dump(cfg, f)
        with open(os.path.join(t, "HANDOFF.md"), "w") as f:
            f.write("ours\n")
        refused, lines = run_install(t, apply=True)
        self.assertEqual(json.loads(read_file(cfg_path))["project"], "billing service")
        self.assertEqual(read_file(os.path.join(t, "HANDOFF.md")), "ours\n")
        self.assertTrue(any(l.startswith("keep    HANDOFF.md") for l in lines))

    def test_changed_tool_replaced_after_dated_backup(self):
        t = self.scratch()
        run_install(t, apply=True)
        p = os.path.join(t, ".claude-advisor", "tools", "gate.py")
        with open(p, "w") as f:
            f.write("# local edit\n")
        refused, lines = run_install(t, apply=False)
        self.assertEqual(read_file(p), "# local edit\n")  # dry run: untouched
        run_install(t, apply=True)
        baks = [f for f in os.listdir(os.path.dirname(p)) if f.startswith("gate.py.bak-")]
        self.assertEqual(len(baks), 1)
        self.assertEqual(read_file(os.path.join(os.path.dirname(p), baks[0])), "# local edit\n")
        self.assertNotEqual(read_file(p), "# local edit\n")

    def test_symlink_escaping_target_refused(self):
        base = self.scratch()
        t, outside = os.path.join(base, "proj"), os.path.join(base, "outside")
        os.makedirs(t)
        os.makedirs(outside)
        os.symlink(outside, os.path.join(t, ".claude"))
        refused, lines = run_install(t, apply=True)
        self.assertGreater(refused, 0)
        self.assertEqual(os.listdir(outside), [])
        self.assertTrue(all("symlink" in l for l in lines if l.startswith("refuse")))
        # the rest still installed inside the target
        self.assertTrue(os.path.isfile(os.path.join(t, ".claude-advisor", "config.json")))

    def test_symlinked_file_refused(self):
        base = self.scratch()
        t, outside = os.path.join(base, "proj"), os.path.join(base, "victim.txt")
        os.makedirs(t)
        with open(outside, "w") as f:
            f.write("keep me")
        os.symlink(outside, os.path.join(t, "CLAUDE.md"))
        refused, _ = run_install(t, apply=True)
        self.assertGreater(refused, 0)
        self.assertEqual(read_file(outside), "keep me")

    def test_safe_dest_rejects_escapes(self):
        t = self.scratch()
        for bad in ("../x", "a/../../x", "/etc/passwd", "a//b", "./a", "", "C:/x"):
            with self.assertRaises(ValueError, msg=bad):
                install.safe_dest(t, bad)
        self.assertEqual(install.safe_dest(t, "a b/c.md"), os.path.join(t, "a b", "c.md"))

    def test_target_must_be_a_directory(self):
        base = self.scratch()
        f = os.path.join(base, "file.txt")
        open(f, "w").close()
        self.assertEqual(run_install(f, apply=True)[0], 1)
        self.assertEqual(run_install(os.path.join(base, "missing"), apply=True)[0], 1)

    def test_refuses_to_install_into_itself(self):
        self.assertEqual(run_install(REPO, apply=False)[0], 1)

    def test_cli_usage_and_exit_codes(self):
        t = self.scratch()
        py = sys.executable
        self.assertEqual(run([py, "install.py"], REPO, check=False).returncode, 2)
        self.assertEqual(run([py, "install.py", t, "--bogus"], REPO, check=False).returncode, 2)
        self.assertEqual(run([py, "install.py", t, "--apply", "--dry-run"], REPO, check=False).returncode, 2)
        r = run([py, "install.py", t, "--dry-run"], REPO)
        self.assertIn("dry run", r.stdout)
        self.assertEqual(os.listdir(t), [])
        self.assertEqual(run([py, "install.py", t, "--apply"], REPO).returncode, 0)
        r = run([py, "install.py", t, "--apply"], REPO)
        self.assertIn("nothing to do", r.stdout)

    def test_installed_skills_and_agents_have_front_matter(self):
        t = self.scratch()
        run_install(t, apply=True)
        for d, _, files in os.walk(os.path.join(t, ".claude")):
            for f in files:
                if f.endswith(".md"):
                    text = read_file(os.path.join(d, f))
                    self.assertTrue(text.startswith("---\n"), f)
                    head = text.split("---\n")[1]
                    self.assertIn("description:", head, f)
                    if "agents" in d:
                        self.assertIn("name:", head, f)
                        self.assertIn("model:", head, f)


if __name__ == "__main__":
    unittest.main()
