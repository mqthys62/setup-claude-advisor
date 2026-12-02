#!/usr/bin/env python3
"""Gate a worker's hand-back in a clean tree at the current head, before anything is landed.

  gate.py LOT [--handback DIR]

DIR defaults to <paths.handbacks>/LOT and must hold diff.patch and list.txt
(git name-status lines: "M<TAB>path"), and may hold sha256.txt ("<hex>  <file>" lines).
Steps, each one able to make the gate red:
  1. the checksums in sha256.txt match the files in DIR;
  2. a new detached worktree at HEAD, under paths.gates (an existing one is never reused or deleted);
  3. the patch applies there (git apply --index --binary);
  4. the files the patch touches are exactly those of list.txt;
  5. commands.setup, commands.build and commands.test (the whole suite) each exit 0.
No test command configured means the gate cannot be green.
The result goes to <paths.gates>/LOT.json (read by land.py) and the full output to
<paths.gates>/LOT-output.txt. Exit 0 when green, 1 when red.
The worktree is left in place for inspection; remove it yourself with `git worktree remove PATH`.
"""
import hashlib
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import advisor_common as ac  # noqa: E402


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 16), b""):
            h.update(block)
    return h.hexdigest()


def check_sums(handback):
    """Problems found in sha256.txt (empty list when absent or all good)."""
    path = os.path.join(handback, "sha256.txt")
    if not os.path.exists(path):
        return []
    bad = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            parts = line.strip().split(None, 1)
            if len(parts) != 2:
                continue
            want, name = parts[0].lower(), parts[1].lstrip("*")
            target = os.path.normpath(os.path.join(handback, name))
            if os.path.dirname(target) != os.path.normpath(handback):
                bad.append("checksum entry outside the hand-back folder: " + name)
            elif not os.path.exists(target):
                bad.append("checksum names a missing file: " + name)
            elif sha256(target) != want:
                bad.append("checksum differs: " + name)
    return bad


def read_list(path):
    out = set()
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if not line.strip():
                continue
            st, _, p = line.partition("\t")
            if not p:
                raise SystemExit("list.txt line without a tab: %r" % line)
            out.add((st.strip()[:1], p))
    return out


def run_gate(root, cfg, lot, handback):
    gates = ac.path_in(root, cfg["paths"]["gates"])
    os.makedirs(gates, exist_ok=True)
    patch, listing = os.path.join(handback, "diff.patch"), os.path.join(handback, "list.txt")
    rec = {"lot": lot, "handback": handback, "patch": patch, "green": False, "problems": [], "commands": [],
           "at": ac.stamp()}
    log = [("gate %s at %s" % (lot, rec["at"]))]
    for p in (patch, listing):
        if not os.path.isfile(p):
            rec["problems"].append("missing " + os.path.basename(p))
    rec["problems"] += check_sums(handback)
    head = ac.git(root, "rev-parse", "HEAD").strip()
    rec["base"] = head
    if not rec["problems"]:
        rec["patch_sha256"] = sha256(patch)
        wt = os.path.join(gates, "%s-%s" % (lot, head[:8]))
        rec["worktree"] = wt
        if os.path.exists(wt):
            rec["problems"].append("gate tree already exists (never reused): " + wt)
        else:
            ac.git(root, "worktree", "add", "--detach", wt, head)
            r = subprocess.run(["git", "-C", wt, "apply", "--index", "--binary", patch],
                               capture_output=True, text=True)
            log.append("$ git apply --index --binary diff.patch\n" + r.stdout + r.stderr)
            if r.returncode != 0:
                rec["problems"].append("the patch does not apply at %s: %s" % (head[:8], r.stderr.strip()[:300]))
            else:
                got = set()
                for line in ac.git(wt, "diff", "--cached", "--name-status", "--no-renames").splitlines():
                    st, _, p = line.partition("\t")
                    got.add((st[:1], p))
                rec["files"] = sorted(p for _, p in got)
                want = read_list(listing)
                if got != want:
                    for st, p in sorted(want - got):
                        rec["problems"].append("in list.txt, not in the patch: %s %s" % (st, p))
                    for st, p in sorted(got - want):
                        rec["problems"].append("in the patch, not in list.txt: %s %s" % (st, p))
                cmds = [(k, cfg["commands"].get(k, "")) for k in ("setup", "build", "test")]
                if not cfg["commands"].get("test"):
                    rec["problems"].append("no test command configured (commands.test): cannot be green")
                for name, cmd in cmds:
                    if not cmd or rec["problems"]:
                        continue
                    try:
                        r = subprocess.run(cmd, shell=True, cwd=wt, capture_output=True, text=True,
                                           timeout=int(cfg["gate"]["timeout_s"]))
                        code, out = r.returncode, r.stdout + r.stderr
                    except subprocess.TimeoutExpired:
                        code, out = -1, "timed out"
                    log.append("$ %s\n%s\n(exit %s)" % (cmd, out, code))
                    tail = "\n".join(out.strip().splitlines()[-5:])
                    rec["commands"].append({"name": name, "command": cmd, "exit": code, "tail": tail})
                    if code != 0:
                        rec["problems"].append("%s failed (exit %s): %s" % (name, code, tail))
    rec["green"] = not rec["problems"]
    ac.write_json(os.path.join(gates, lot + ".json"), rec)
    with open(os.path.join(gates, lot + "-output.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(log + ["problems:"] + rec["problems"] + ["GREEN" if rec["green"] else "RED"]) + "\n")
    return rec


def main(argv):
    if not argv or argv[0].startswith("-"):
        raise SystemExit(__doc__)
    lot = argv[0]
    if not lot.replace("-", "").replace("_", "").isalnum():
        raise SystemExit("a lot name is letters, digits, - and _ only")
    root = ac.find_root()
    cfg = ac.load_config(root)
    hb = argv[argv.index("--handback") + 1] if "--handback" in argv else \
        os.path.join(ac.path_in(root, cfg["paths"]["handbacks"], cfg), lot)
    rec = run_gate(root, cfg, lot, os.path.abspath(hb))
    for c in rec["commands"]:
        print("%-6s exit %s  %s" % (c["name"], c["exit"], c["tail"].splitlines()[-1] if c["tail"] else ""))
    for p in rec["problems"]:
        print("problem: " + p)
    print("%s: gate %s on %s%s" % (lot, "GREEN" if rec["green"] else "RED", rec["base"][:8],
                                   ("; tree " + rec["worktree"]) if rec.get("worktree") else ""))
    return 0 if rec["green"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
