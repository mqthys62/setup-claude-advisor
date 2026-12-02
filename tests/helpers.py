"""Test helpers: import the template tools, make scratch folders and small git projects.

Scratch folders go under $ADVISOR_TEST_TMP when it is set (and are then kept for inspection),
otherwise under the system temp folder (and are cleaned up by the test case).
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(REPO, "template", "dot-claude-advisor", "tools")
HOOKS = os.path.join(REPO, "template", "dot-claude", "hooks")
for p in (REPO, TOOLS, HOOKS):
    if p not in sys.path:
        sys.path.insert(0, p)

import advisor_common as ac  # noqa: E402


class ScratchCase(unittest.TestCase):
    def scratch(self, prefix="t-"):
        base = os.environ.get("ADVISOR_TEST_TMP")
        if base:
            os.makedirs(base, exist_ok=True)
            return tempfile.mkdtemp(prefix=prefix, dir=base)
        d = tempfile.TemporaryDirectory(prefix=prefix)
        self.addCleanup(d.cleanup)
        return d.name


def read_file(path, mode="r"):
    with open(path, mode) as f:
        return f.read()


def run(cmd, cwd, check=True, env=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, env=env)
    if check and r.returncode != 0:
        raise AssertionError("%s failed: %s %s" % (cmd, r.stdout, r.stderr))
    return r


def git(cwd, *args):
    return run(["git"] + list(args), cwd).stdout


def make_project(root, test_cmd="python3 check.py", extra_cfg=None):
    """A git project with the advisor config, one tracked file and a test script."""
    os.makedirs(os.path.join(root, ".claude-advisor"), exist_ok=True)
    git(root, "init", "-q", "-b", "main")
    git(root, "config", "user.name", "Test")
    git(root, "config", "user.email", "test@example.invalid")
    git(root, "config", "commit.gpgsign", "false")
    cfg = {"project": "demo api", "commands": {"test": test_cmd, "build": "", "setup": ""},
           "paths": {"handbacks": os.path.join(root, ".hb")},
           "land": {"state_docs": ["HANDOFF.md"]}}
    cfg = ac.merge(cfg, extra_cfg or {})
    with open(os.path.join(root, ".claude-advisor", "config.json"), "w") as f:
        json.dump(cfg, f)
    with open(os.path.join(root, ".claude-advisor", ".gitignore"), "w") as f:
        f.write("state/\nwork/\n")
    with open(os.path.join(root, ".gitignore"), "w") as f:
        f.write(".hb/\n")
    with open(os.path.join(root, "app.py"), "w") as f:
        f.write("def add(a, b):\n    return a + b\n")
    # the "whole suite": fails when app.py says FAIL
    with open(os.path.join(root, "check.py"), "w") as f:
        f.write("import sys\nsys.exit(1 if 'FAIL' in open('app.py').read() else 0)\n")
    with open(os.path.join(root, "HANDOFF.md"), "w") as f:
        f.write("# HANDOFF\n\n## Journal\n<!-- advisor:journal -->\n### older entry\n")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "base")
    return ac.load_config(root)


def make_handback(root, lot, new_app, extra_files=None, list_override=None):
    """A worker's hand-back made in a side worktree, as the brief asks."""
    cfg = ac.load_config(root)
    hb = os.path.join(ac.path_in(root, cfg["paths"]["handbacks"], cfg), lot)
    os.makedirs(hb, exist_ok=True)
    base = git(root, "rev-parse", "HEAD").strip()
    wt = os.path.join(root, ".hb", "wt-" + lot)
    git(root, "worktree", "add", "-q", "-b", lot, wt, base)
    with open(os.path.join(wt, "app.py"), "w") as f:
        f.write(new_app)
    for rel, text in (extra_files or {}).items():
        os.makedirs(os.path.dirname(os.path.join(wt, rel)) or wt, exist_ok=True)
        with open(os.path.join(wt, rel), "w") as f:
            f.write(text)
    git(wt, "add", "-A")
    with open(os.path.join(hb, "diff.patch"), "w") as f:
        f.write(git(wt, "diff", "--cached", "--binary", base))
    listing = list_override if list_override is not None else git(wt, "diff", "--cached", "--name-status",
                                                                    "--no-renames", base)
    with open(os.path.join(hb, "list.txt"), "w") as f:
        f.write(listing)
    with open(os.path.join(hb, "commit-msg.txt"), "w") as f:
        f.write("%s: change add\n\nBody.\n" % lot)
    with open(os.path.join(hb, "entry.md"), "w") as f:
        f.write("### lot %s ({T})\n- Done: add changed.\n" % lot)
    import hashlib
    with open(os.path.join(hb, "sha256.txt"), "w") as f:
        for name in ("diff.patch", "list.txt", "commit-msg.txt", "entry.md"):
            with open(os.path.join(hb, name), "rb") as g:
                f.write("%s  %s\n" % (hashlib.sha256(g.read()).hexdigest(), name))
    return hb
