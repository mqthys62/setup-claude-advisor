#!/usr/bin/env python3
"""Install the orchestrator setup into a project.

  python3 install.py TARGET            dry run: print what would be done (the default)
  python3 install.py TARGET --apply    do it

Standard library only. Idempotent: a second run changes nothing. It writes only inside TARGET:
  - files of template/ (dot-claude/ goes to .claude/, dot-claude-advisor/ to .claude-advisor/);
  - an existing file that differs is replaced only after a dated backup (NAME.bak-YYYYMMDD-HHMMSS);
  - the project's own files (config, HANDOFF.md, decisions, ledger, memory index) are created
    when absent and never touched afterwards;
  - CLAUDE.md gets one block between markers; the rest of the file is left as it is.
It refuses any destination that would leave TARGET (a "..", an absolute path, a symlink on the way).
Exit status: 0 when everything is fine, 1 when something was refused, 2 on bad usage.
"""
import os
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(HERE, "template")
RENAMES = {"dot-claude": ".claude", "dot-claude-advisor": ".claude-advisor"}
BLOCK_SOURCE = "CLAUDE.block.md"
BEGIN = "<!-- setup-claude-advisor:begin (managed block: edit .claude-advisor/ instead) -->"
END = "<!-- setup-claude-advisor:end -->"
KEEP = {  # the project's own files: created once, never overwritten
    ".claude/.gitignore",
    ".claude-advisor/config.json",
    ".claude-advisor/decisions.md",
    ".claude-advisor/ledger.md",
    ".claude-advisor/memory/INDEX.md",
    "HANDOFF.md",
}
SKIP_NAMES = {"__pycache__", ".DS_Store"}


def plan_files():
    """(relative destination, absolute source) for every template file but the CLAUDE.md block."""
    out = []
    for dirpath, dirnames, filenames in os.walk(TEMPLATE):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_NAMES)
        for name in sorted(filenames):
            if name in SKIP_NAMES or name.endswith(".pyc"):
                continue
            src = os.path.join(dirpath, name)
            rel = os.path.relpath(src, TEMPLATE).replace(os.sep, "/")
            if rel == BLOCK_SOURCE:
                continue
            parts = rel.split("/")
            parts[0] = RENAMES.get(parts[0], parts[0])
            out.append(("/".join(parts), src))
    return out


def safe_dest(target, rel):
    """The absolute destination for `rel`, or raise ValueError when it would leave `target`."""
    if not rel or os.path.isabs(rel) or rel.startswith(("/", "\\")) or ":" in rel.split("/")[0]:
        raise ValueError("absolute path")
    parts = rel.replace("\\", "/").split("/")
    if any(p in ("", ".", "..") for p in parts):
        raise ValueError("path with an empty, '.' or '..' part")
    real_target = os.path.realpath(target)
    cur = target
    for p in parts:
        cur = os.path.join(cur, p)
        if os.path.islink(cur):
            raise ValueError("symlink on the way: " + os.path.relpath(cur, target))
    dest = os.path.join(target, *parts)
    real_parent = os.path.realpath(os.path.dirname(dest))
    if os.path.commonpath([real_parent, real_target]) != real_target:
        raise ValueError("leaves the target")
    if os.path.isdir(dest):
        raise ValueError("a directory is in the way")
    return dest


def backup_name(path, now):
    base = "%s.bak-%s" % (path, time.strftime("%Y%m%d-%H%M%S", time.localtime(now)))
    name, n = base, 2
    while os.path.exists(name):
        name, n = "%s-%d" % (base, n), n + 1
    return name


def merged_claude_md(existing, block):
    """New CLAUDE.md text, or raise ValueError when the markers are broken."""
    nl = "\r\n" if existing is not None and "\r\n" in existing else "\n"
    managed = BEGIN + "\n" + block.strip("\n") + "\n" + END
    managed = managed.replace("\n", nl)
    if existing is None:
        return managed + nl
    b, e = existing.count(BEGIN), existing.count(END)
    if b == 0 and e == 0:
        return existing.rstrip("\r\n") + nl + nl + managed + nl
    if b != 1 or e != 1 or existing.index(BEGIN) > existing.index(END):
        raise ValueError("CLAUDE.md holds broken advisor markers: fix them by hand")
    i, j = existing.index(BEGIN), existing.index(END) + len(END)
    return existing[:i] + managed + existing[j:]


def read_bytes(path):
    with open(path, "rb") as f:
        return f.read()


def install(target, apply=False, now=None, out=print):
    """Returns the number of refusals. Prints one line per file."""
    now = time.time() if now is None else now
    target = os.path.abspath(target)
    if not os.path.isdir(target):
        out("refused: target is not a directory: " + target)
        return 1
    if os.path.realpath(target) == os.path.realpath(HERE):
        out("refused: install into a project, not into this repository")
        return 1
    refused = 0
    actions = []  # (verb, rel, dest, data bytes, src for mode or None)
    for rel, src in plan_files():
        try:
            dest = safe_dest(target, rel)
        except ValueError as e:
            out("refuse  %s: %s" % (rel, e))
            refused += 1
            continue
        data = read_bytes(src)
        if not os.path.exists(dest):
            actions.append(("create", rel, dest, data, src))
        elif rel in KEEP:
            out("keep    %s (exists: the project's own)" % rel)
        elif read_bytes(dest) == data:
            out("same    %s" % rel)
        else:
            actions.append(("update", rel, dest, data, src))
    # CLAUDE.md block
    try:
        dest = safe_dest(target, "CLAUDE.md")
        with open(os.path.join(TEMPLATE, BLOCK_SOURCE), encoding="utf-8") as f:
            block = f.read()
        existing = None
        if os.path.exists(dest):
            with open(dest, encoding="utf-8", newline="") as f:
                existing = f.read()
        new = merged_claude_md(existing, block)
        if existing is None:
            actions.append(("create", "CLAUDE.md", dest, new.encode("utf-8"), None))
        elif new == existing:
            out("same    CLAUDE.md (advisor block)")
        else:
            actions.append(("update", "CLAUDE.md", dest, new.encode("utf-8"), None))
    except ValueError as e:
        out("refuse  CLAUDE.md: %s" % e)
        refused += 1
    for verb, rel, dest, data, src in actions:
        note = ""
        if verb == "update":
            bak = backup_name(dest, now)
            note = " (backup %s)" % os.path.relpath(bak, target)
        out("%s  %s%s%s" % (verb, rel, note, "" if apply else "  [dry run]"))
        if not apply:
            continue
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        if verb == "update":
            shutil.copy2(dest, bak)
        tmp = dest + ".advisor-tmp"
        with open(tmp, "wb") as f:
            f.write(data)
        if src:
            shutil.copymode(src, tmp)
        os.replace(tmp, dest)
    if not actions and not refused:
        out("nothing to do: already installed and up to date")
    elif not apply:
        out("dry run: nothing written. Run again with --apply to install.")
    else:
        out("installed. Next: open Claude Code in the project and type /kickoff")
    return refused


def main(argv):
    args = [a for a in argv if not a.startswith("--")]
    flags = {a for a in argv if a.startswith("--")}
    unknown = flags - {"--apply", "--dry-run", "--help"}
    if "--help" in flags or len(args) != 1 or unknown or {"--apply", "--dry-run"} <= flags:
        print(__doc__)
        return 2
    return 1 if install(args[0], apply="--apply" in flags) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
