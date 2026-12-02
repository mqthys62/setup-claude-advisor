#!/usr/bin/env python3
"""Status line tap: keeps the quota reading for quota_gauge.py, prints a short status line.

Claude Code runs the status line command with a JSON document on stdin. For claude.ai
subscribers that document carries `rate_limits.five_hour` and `rate_limits.seven_day`
(`used_percentage`, `resets_at` in epoch seconds), once the session has had its first answer.
This script copies only those numbers (never anything else: no token, no account data) into the
project's quota file, then prints one line.

  statusline_tap.py                 print "<model> | week N % | 5 h N %"
  statusline_tap.py --then CMD      also pipe the same JSON to your previous status line
                                    command and print its output instead of ours

Configure it in .claude/settings.local.json (personal, not committed), with the absolute path:
  {"statusLine": {"type": "command", "command": "python3 /abs/path/.claude-advisor/tools/statusline_tap.py"}}
"""
import json
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import advisor_common as ac  # noqa: E402


def extract(doc, now=None):
    """The reading kept from a status line document, or None when it has no rate limits."""
    rl = (doc or {}).get("rate_limits") or {}
    out = {"at": time.time() if now is None else now, "source": "statusline"}
    for window in ("five_hour", "seven_day"):
        w = rl.get(window) or {}
        pct, reset = w.get("used_percentage"), w.get("resets_at")
        if isinstance(pct, (int, float)) and not isinstance(pct, bool):
            out[window] = {"used_percentage": float(pct),
                           "resets_at": reset if isinstance(reset, (int, float)) else None}
    return out if ("five_hour" in out or "seven_day" in out) else None


def project_root(doc):
    here = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    if os.path.isfile(os.path.join(here, ac.CONFIG_REL)):
        return here
    ws = (doc or {}).get("workspace") or {}
    return ac.find_root(ws.get("project_dir") or doc.get("cwd"))


def main(argv):
    raw = sys.stdin.read()
    try:
        doc = json.loads(raw)
    except ValueError:
        doc = {}
    text = ""
    try:
        reading = extract(doc)
        if reading:
            root = project_root(doc)
            cfg = ac.load_config(root)
            ac.write_json(ac.path_in(root, cfg["quota"]["file"]), reading)
        model = ((doc.get("model") or {}).get("display_name")) or ""
        bits = [model] if model else []
        if reading and "seven_day" in reading:
            bits.append("week %.0f %%" % reading["seven_day"]["used_percentage"])
        if reading and "five_hour" in reading:
            bits.append("5 h %.0f %%" % reading["five_hour"]["used_percentage"])
        text = " | ".join(bits)
    except BaseException as e:  # a status line must never crash
        text = "advisor tap: %s" % e
    if "--then" in argv:
        cmd = argv[argv.index("--then") + 1]
        r = subprocess.run(cmd, shell=True, input=raw, capture_output=True, text=True)
        text = r.stdout.rstrip("\n") or text
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
