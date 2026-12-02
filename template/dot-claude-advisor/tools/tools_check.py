#!/usr/bin/env python3
"""Check that the command-line tools the project relies on are installed.

  tools_check.py [--json]

Reads the `tools` section of .claude-advisor/config.json (filled at /kickoff) and looks each
expected CLI up on PATH. Prints one line per gap, then the MCP servers and skills Claude must
compare with its own session: no script can see which MCP servers or skills a Claude Code session
has loaded, so that half of the check is Claude's own reading (its tool list, or /mcp and /skills).
Nothing is run: a CLI is only looked up, never executed.
Exit 0: every expected CLI found. Exit 1: at least one missing.
"""
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import advisor_common as ac  # noqa: E402


def entries(items):
    """Config entries as (name, purpose); a bare string is a name. Empty names are skipped."""
    out = []
    for it in items or []:
        if isinstance(it, str):
            name, purpose, extra = it, "", {}
        elif isinstance(it, dict):
            name, purpose, extra = str(it.get("name") or ""), str(it.get("for") or ""), it
        else:
            continue
        name = name.strip()
        if name:
            out.append((name, purpose, extra))
    return out


def check(tools, which=shutil.which):
    """Returns {"missing": [(name, purpose)], "found": [name], "mcp": [...], "skills": [...]}."""
    found, missing = [], []
    for name, purpose, _ in entries(tools.get("clis")):
        # A name with a path separator or a space is not looked up: it is not a plain command name.
        if os.sep in name or "/" in name or " " in name or not which(name):
            missing.append((name, purpose))
        else:
            found.append(name)
    mcp = [(n, p, bool(x.get("writes_outward"))) for n, p, x in entries(tools.get("mcp_servers"))]
    skills = [(n, p) for n, p, _ in entries(tools.get("skills"))]
    return {"missing": missing, "found": found, "mcp": mcp, "skills": skills}


def report(r):
    lines = []
    for name, purpose in r["missing"]:
        lines.append("GAP: CLI %s not found on PATH%s" % (name, (" (" + purpose + ")") if purpose else ""))
    lines.append("CLIs: %d found, %d missing" % (len(r["found"]), len(r["missing"])))
    if r["mcp"]:
        lines.append("Claude, compare with your session (tools named mcp__<server>__...; the user sees /mcp):")
        for name, purpose, outward in r["mcp"]:
            lines.append("  MCP server %s%s%s" % (name, (": " + purpose) if purpose else "",
                                                 " [writes outward: the user's word before each use]" if outward else ""))
    if r["skills"]:
        lines.append("Claude, compare with your skill list (the user sees /skills):")
        for name, purpose in r["skills"]:
            lines.append("  skill %s%s" % (name, (": " + purpose) if purpose else ""))
    return lines


def main(argv):
    root = ac.find_root()
    cfg = ac.load_config(root)
    r = check(cfg.get("tools") or {})
    if "--json" in argv:
        print(json.dumps(r, indent=1))
    else:
        print("\n".join(report(r)))
    return 1 if r["missing"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
