#!/usr/bin/env python3
"""Land a lot whose gate is green: apply its patch in the shared tree and commit only its files.

  land.py LOT [--entry FILE] [--apply] [--allow-missing-docs]

Without --apply it only checks and says what it would do (dry run).
Refuses when:
  - the gate of LOT is missing or red (<paths.gates>/LOT.json, written by gate.py);
  - LOT is already landed (the commit is recorded in that same file after landing);
  - HEAD moved since the gate (gate again on the new head);
  - something is already staged in the shared tree (perhaps another session's work);
  - one of the lot's files has uncommitted changes in the shared tree;
  - the patch changed since the gate;
  - a state doc of land.state_docs is neither in the lot nor brought by --entry
    (--allow-missing-docs overrides, and the report says so).
--entry FILE: a journal entry inserted into HANDOFF.md right after the land.journal_marker line;
"{T}" in it becomes the current local time. HANDOFF.md then joins the same commit.
The commit message is <handback>/commit-msg.txt plus a line naming the gate. Only the lot's
files are committed; nothing else in the shared tree is touched.
Push: land.push = "always" pushes land.branch, "ask" (default) and "never" do not push.
"""
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import advisor_common as ac  # noqa: E402
import gate as gate_mod  # noqa: E402


def insert_entry(handoff_path, marker, entry_text, when):
    with open(handoff_path, encoding="utf-8") as f:
        text = f.read()
    if text.count(marker) != 1:
        raise SystemExit("HANDOFF.md must hold the journal marker exactly once: " + marker)
    entry = entry_text.replace("{T}", when).rstrip("\n") + "\n"
    i = text.index(marker) + len(marker)
    j = text.index("\n", i) + 1 if "\n" in text[i:] else len(text)
    if j == len(text) and not text.endswith("\n"):
        text += "\n"
        j = len(text)
    return text[:j] + entry + text[j:]


def checks(root, cfg, lot, entry, allow_missing_docs):
    gates = ac.path_in(root, cfg["paths"]["gates"])
    rec = ac.read_json(os.path.join(gates, lot + ".json"))
    problems, warnings = [], []
    if not rec:
        return None, ["no gate record for %s: run gate.py %s first" % (lot, lot)], []
    if rec.get("landed"):
        problems.append("already landed as %s" % rec["landed"][:8])
    if not rec.get("green"):
        problems.append("the gate is red: the lot goes back to its worker, it is never landed")
    head = ac.git(root, "rev-parse", "HEAD").strip()
    if head != rec.get("base"):
        problems.append("HEAD moved since the gate (%s -> %s): gate again" % (rec.get("base", "?")[:8], head[:8]))
    if ac.git(root, "diff", "--cached", "--name-only").strip():
        problems.append("something is already staged in the shared tree: not ours, not committed; ask the user")
    files = rec.get("files") or []
    if files:
        dirty = ac.git(root, "status", "--porcelain", "--", *files).strip()
        if dirty:
            problems.append("the lot's files have uncommitted changes in the shared tree:\n" + dirty)
    if os.path.exists(rec["patch"]) and gate_mod.sha256(rec["patch"]) != rec.get("patch_sha256"):
        problems.append("the patch changed since the gate: gate again")
    for doc in cfg["land"]["state_docs"]:
        if doc in files or (doc == "HANDOFF.md" and entry):
            continue
        msg = "state doc %s is not in the lot (docs that record state move in the same commit)" % doc
        if allow_missing_docs:
            warnings.append("warning: " + msg + " (overridden by --allow-missing-docs)")
        else:
            problems.append(msg)
    msg = os.path.join(rec["handback"], "commit-msg.txt")
    text = ""
    if os.path.isfile(msg):
        with open(msg, encoding="utf-8") as f:
            text = f.read().strip()
    if not text:
        problems.append("missing or empty commit-msg.txt in the hand-back")
    return rec, problems, warnings


def land(root, cfg, lot, entry=None, apply=False, allow_missing_docs=False):
    rec, problems, warnings = checks(root, cfg, lot, entry, allow_missing_docs)
    if problems:
        return False, problems
    r = subprocess.run(["git", "-C", root, "apply", "--check", "--binary", rec["patch"]], capture_output=True, text=True)
    if r.returncode != 0:
        return False, ["the patch does not apply in the shared tree: " + r.stderr.strip()[:300]]
    if not apply:
        return True, warnings + ["dry run: would apply %s (%d files) on %s, commit%s%s" % (
            lot, len(rec.get("files") or []), rec["base"][:8], " with the HANDOFF entry" if entry else "",
            ", then push" if cfg["land"]["push"] == "always" else "")]
    subprocess.run(["git", "-C", root, "apply", "--index", "--binary", rec["patch"]], check=True)
    expected = set(rec.get("files") or [])
    if entry:
        hp = os.path.join(root, "HANDOFF.md")
        with open(entry, encoding="utf-8") as f:
            new = insert_entry(hp, cfg["land"]["journal_marker"], f.read(), time.strftime("%H:%M"))
        with open(hp, "w", encoding="utf-8") as f:
            f.write(new)
        ac.git(root, "add", "--", "HANDOFF.md")
        expected.add("HANDOFF.md")
    staged = set(ac.git(root, "diff", "--cached", "--name-only", "--no-renames").split("\n")) - {""}
    if staged != expected:
        return False, ["staged files differ from the gated list (nothing committed; inspect with git status): "
                       "extra %s, missing %s" % (sorted(staged - expected), sorted(expected - staged))]
    with open(os.path.join(rec["handback"], "commit-msg.txt"), encoding="utf-8") as f:
        body = f.read().rstrip()
    cmds = ", ".join("%s exit %s" % (c["name"], c["exit"]) for c in rec.get("commands", []))
    body += "\n\nGated on %s in a clean tree: %s.\n" % (rec["base"][:8], cmds or "no command")
    msg_path = os.path.join(ac.path_in(root, cfg["paths"]["gates"]), lot + "-commit-msg.txt")
    with open(msg_path, "w", encoding="utf-8") as f:  # kept as the record of what was committed
        f.write(body)
    ac.git(root, "commit", "-q", "-F", msg_path)
    rec["landed"] = ac.git(root, "rev-parse", "HEAD").strip()
    rec["landed_at"] = ac.stamp()
    ac.write_json(os.path.join(ac.path_in(root, cfg["paths"]["gates"]), lot + ".json"), rec)  # read by the tracker
    out = warnings + ["landed %s as %s" % (lot, ac.git(root, "log", "--oneline", "-1").strip())]
    if cfg["land"]["push"] == "always":
        r = subprocess.run(["git", "-C", root, "push", "-q", "origin", cfg["land"]["branch"]],
                           capture_output=True, text=True)
        out.append("pushed" if r.returncode == 0 else "push FAILED: " + r.stderr.strip()[:300])
    else:
        out.append("not pushed (land.push = %s): push when the user says so" % cfg["land"]["push"])
    return True, out


def main(argv):
    if not argv or argv[0].startswith("-"):
        raise SystemExit(__doc__)
    root = ac.find_root()
    cfg = ac.load_config(root)
    entry = argv[argv.index("--entry") + 1] if "--entry" in argv else None
    ok, lines = land(root, cfg, argv[0], entry, "--apply" in argv, "--allow-missing-docs" in argv)
    for line in lines:
        print(("" if ok else "refused: ") + line)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
