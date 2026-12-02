#!/usr/bin/env python3
"""What a lot costs, to size the next similar one.

  lot_cost.py start LOT KIND [--agent ID | --transcript PATH]
  lot_cost.py end LOT
  lot_cost.py stats

At `start` it notes the weekly quota reading and, when a worker transcript is known, its current
size. At `end` it sums the token usage written since into one "input-token equivalent" figure
(weights in config lot_cost.weights: an estimate, adjust to your plan), and the weekly points
moved. The weekly points include everything else that ran meanwhile: tokens are the precise
figure, points the check.

Transcript location: config lot_cost.transcript_glob ({agent} is replaced by the worker id).
That layout is internal to Claude Code and may change; pass --transcript to name the file, or
measure points only.
"""
import glob
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import advisor_common as ac  # noqa: E402


def find_transcript(pattern, agent):
    hits = glob.glob(os.path.expanduser(pattern.replace("{agent}", glob.escape(agent))))
    return max(hits, key=os.path.getmtime) if hits else None


def weekly(root, cfg):
    q = ac.read_json(ac.path_in(root, cfg["quota"]["file"]), {}) or {}
    wk = q.get("seven_day") or {}
    return {"pct": wk.get("used_percentage"), "reset": wk.get("resets_at")}


def spent(path, offset, weights):
    """Usage of each assistant message written after `offset`, counted once per message id."""
    seen = {}
    with open(path, "rb") as f:
        f.seek(offset)
        for raw in f:
            if b'"usage"' not in raw:
                continue
            try:
                m = json.loads(raw).get("message") or {}
            except ValueError:
                continue
            if isinstance(m, dict) and m.get("usage") and m.get("id"):
                seen[m["id"]] = m["usage"]  # a streamed message's last line holds its final counts
    t = {"input": 0, "cache_write_5m": 0, "cache_write_1h": 0, "cache_read": 0, "output": 0, "turns": len(seen)}
    for u in seen.values():
        c = u.get("cache_creation") or {}
        w1h, w5 = c.get("ephemeral_1h_input_tokens", 0), c.get("ephemeral_5m_input_tokens", 0)
        if not (w1h or w5):
            w5 = u.get("cache_creation_input_tokens", 0)
        t["input"] += u.get("input_tokens", 0)
        t["cache_write_5m"] += w5
        t["cache_write_1h"] += w1h
        t["cache_read"] += u.get("cache_read_input_tokens", 0)
        t["output"] += u.get("output_tokens", 0)
    t["mteq"] = round(sum(weights.get(k, 0) * t[k] for k in weights) / 1e6, 2)
    return t


def main(argv):
    root = ac.find_root()
    cfg = ac.load_config(root)
    state = ac.path_in(root, cfg["paths"]["state"])
    open_path, ledger = os.path.join(state, "lots-open.json"), os.path.join(state, "lots-cost.jsonl")
    opened = ac.read_json(open_path, {}) or {}
    if len(argv) >= 3 and argv[0] == "start":
        lot, kind = argv[1], argv[2]
        path = None
        if "--transcript" in argv:
            path = argv[argv.index("--transcript") + 1]
        elif "--agent" in argv:
            path = find_transcript(cfg["lot_cost"]["transcript_glob"], argv[argv.index("--agent") + 1])
            if not path:
                print("no transcript found for that agent: measuring weekly points only")
        opened[lot] = {"kind": kind, "path": path, "offset": os.path.getsize(path) if path else 0,
                       "t0": time.time(), "q0": weekly(root, cfg)}
        ac.write_json(open_path, opened)
        print("lot %s (%s) opened, weekly %s %%" % (lot, kind, opened[lot]["q0"]["pct"]))
    elif len(argv) == 2 and argv[0] == "end":
        if argv[1] not in opened:
            raise SystemExit("lot not opened: " + argv[1])
        s = opened.pop(argv[1])
        t = spent(s["path"], s["offset"], cfg["lot_cost"]["weights"]) if s.get("path") else None
        q1 = weekly(root, cfg)
        same = s["q0"]["reset"] == q1["reset"] and None not in (s["q0"]["pct"], q1["pct"])
        row = {"lot": argv[1], "kind": s["kind"], "hours": round((time.time() - s["t0"]) / 3600, 2),
               "tokens": t, "weekly_points": round(q1["pct"] - s["q0"]["pct"], 1) if same else None,
               "ended": ac.stamp()}
        os.makedirs(state, exist_ok=True)
        with open(ledger, "a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")
        ac.write_json(open_path, opened)
        pts = row["weekly_points"]
        print("lot %s: %s, %.1f h, weekly %s points (all sessions together)"
              % (row["lot"], ("%.2f Mteq in %d turns" % (t["mteq"], t["turns"])) if t else "tokens not measured",
                 row["hours"], "n/a" if pts is None else "%.1f" % pts))
    elif argv == ["stats"]:
        kinds = {}
        if os.path.exists(ledger):
            with open(ledger, encoding="utf-8") as f:
                for line in f:
                    try:
                        r = json.loads(line)
                    except ValueError:
                        continue
                    kinds.setdefault(r.get("kind", "?"), []).append(r)
        if not kinds:
            print("no lot measured yet")
        for k, rows in sorted(kinds.items()):
            m = [r["tokens"]["mteq"] for r in rows if r.get("tokens")]
            p = [r["weekly_points"] for r in rows if r.get("weekly_points") is not None]
            print("%-10s %2d lots  %s, %.1f h, weekly %s" % (
                k, len(rows), ("mean %.1f Mteq" % (sum(m) / len(m))) if m else "tokens n/a",
                sum(r["hours"] for r in rows) / len(rows), ("%.1f points" % (sum(p) / len(p))) if p else "n/a"))
        if opened:
            print("open: " + ", ".join("%s (%s)" % (k, v["kind"]) for k, v in opened.items()))
    else:
        raise SystemExit(__doc__)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
