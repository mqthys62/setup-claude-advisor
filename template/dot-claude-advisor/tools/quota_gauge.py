#!/usr/bin/env python3
"""Quota gauge: how many workers the weekly quota allows right now, in one line.

  quota_gauge.py                  one line of advice
  quota_gauge.py --json           the same reading as JSON
  quota_gauge.py --session-start  a short line for a SessionStart hook (never fails)
  quota_gauge.py --set-used PCT [--five PCT]
                                  record a reading by hand (source "manual": you read /usage yourself)

The reading comes from a pluggable source (config quota.source):
  statusline  statusline_tap.py writes quota.file from the status line's rate_limits fields
  manual      you record the weekly percentage with --set-used; the reset comes from
              quota.reset_weekday / quota.reset_time
  none        no reading: the advice is workers.fallback

The budget line is linear from the week's start to the reset: at the reset it reaches
quota.target_pct_at_reset (the user's choice: near 100 to use the whole week, lower to keep a margin).
"""
import datetime
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import advisor_common as ac  # noqa: E402

WEEK = 7 * 86400
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def next_reset(weekday, hhmm, now):
    """The next local time at `weekday` `hhmm` after `now` (epoch seconds), or None if not configured."""
    if not weekday or not hhmm or weekday.lower() not in DAYS:
        return None
    h, m = (int(x) for x in hhmm.split(":"))
    t = datetime.datetime.fromtimestamp(now)
    cand = t.replace(hour=h, minute=m, second=0, microsecond=0)
    cand += datetime.timedelta(days=(DAYS.index(weekday.lower()) - t.weekday()) % 7)
    if cand.timestamp() <= now:
        cand += datetime.timedelta(days=7)
    return cand.timestamp()


def compute(q, reading, hist, now, max_workers, bonus=0, fallback=1):
    """Pure advice. `q` is the config's quota block, `reading` the last reading (or None),
    `hist` earlier readings [{at, used, reset}]. Returns a dict; `agents` is how many workers may run."""
    target = float(q["target_pct_at_reset"])
    if not reading:
        return {"agents": fallback, "why": "no reading yet: fallback number of workers", "stale": True}
    wk = reading.get("seven_day") or {}
    used, reset = wk.get("used_percentage"), wk.get("resets_at")
    if used is None or not reset:
        return {"agents": fallback, "why": "the weekly limit is not in the reading: fallback", "stale": True}
    at = reading.get("at", now)
    age_min = (now - at) / 60
    if now >= reset:
        return {"agents": max_workers, "why": "the reading predates the weekly reset: new week",
                "used": 0.0, "stale": True, "age_min": age_min}
    elapsed = min(max((at - (reset - WEEK)) / WEEK, 0.0), 1.0)
    hours_left = (reset - at) / 3600
    line = target * elapsed + float(q["head_start_pct"]) * (1 - elapsed)
    delta = used - line
    # Recent burn: against the oldest reading of the same week between 6 h and 2 h old
    # (percentages come in whole points: a shorter span is noise).
    rate = None
    same = [h for h in hist if h.get("reset") == reset and at - 6 * 3600 <= h["at"] <= at - 2 * 3600]
    if same:
        rate = (used - same[0]["used"]) / ((at - same[0]["at"]) / 3600)
    if rate is not None:
        proj = used + rate * hours_left
    else:
        proj = used / elapsed if elapsed > 0.02 else None
    five = (reading.get("five_hour") or {}).get("used_percentage")

    if used >= target:
        agents, why = 0, "the week's share is spent: finish cleanly and tell the user"
    elif five is not None and five >= float(q["five_hour_stop_pct"]):
        agents, why = 0, "no new launch before the 5-hour window resets"
    elif delta > float(q["over_line_stop_pct"]):
        agents, why = 0, "over the line: no new worker until back under it (running lots finish)"
    elif delta > 0 or (proj is not None and proj > target + 3):
        agents, why = min(1, max_workers), "close to the line"
    elif (bonus and hours_left <= float(q["near_reset_hours"]) and delta < -5
          and proj is not None and proj < target - 8):
        agents, why = max_workers + bonus, "well under the line near the reset: extra worker allowed (nothing heavy)"
    else:
        agents, why = max_workers, "under the line"
    return {"agents": agents, "why": why, "used": used, "line": line, "delta": delta, "elapsed": elapsed,
            "hours_left": hours_left, "reset": reset, "rate": rate, "proj": proj, "five": five,
            "age_min": age_min, "target": target, "stale": False}


def history(path):
    rows = []
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    pass
    return rows


def record_history(path, reading):
    wk = reading.get("seven_day") or {}
    if wk.get("used_percentage") is None:
        return
    rows = history(path)
    if rows and rows[-1].get("at") == reading.get("at"):
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps({"at": reading["at"], "used": wk["used_percentage"], "reset": wk.get("resets_at")}) + "\n")


def gauge(root, cfg, now=None):
    now = time.time() if now is None else now
    q = cfg["quota"]
    w = cfg["workers"]
    reading = None
    if q["source"] in ("statusline", "manual"):
        reading = ac.read_json(ac.path_in(root, q["file"]))
    hist_path = ac.path_in(root, q["history"])
    if reading:
        record_history(hist_path, reading)
    return compute(q, reading, history(hist_path), now, int(w["max"]), int(w["near_reset_bonus"]), int(w["fallback"]))


def line(g):
    if g.get("stale") and "line" not in g:
        return "quota: %s -> %d worker(s)" % (g["why"], g["agents"])
    parts = ["weekly %.0f %% used" % g["used"],
             "line %.0f %% (%.0f %% of the week gone, %.0f h left)" % (g["line"], g["elapsed"] * 100, g["hours_left"])]
    if g["rate"] is not None:
        parts.append("recent %.2f %%/h" % g["rate"])
    if g["proj"] is not None:
        parts.append("projected %.0f %% at reset" % g["proj"])
    if g["five"] is not None:
        parts.append("5 h window %.0f %%" % g["five"])
    parts.append("reading %.0f min old" % g["age_min"])
    return "quota: " + ", ".join(parts) + " -> %d worker(s): %s" % (g["agents"], g["why"])


def set_used(root, cfg, used, five=None, now=None):
    now = time.time() if now is None else now
    q = cfg["quota"]
    reset = next_reset(q["reset_weekday"], q["reset_time"], now)
    if reset is None:
        raise SystemExit("set quota.reset_weekday and quota.reset_time in the config first")
    reading = {"at": now, "source": "manual", "seven_day": {"used_percentage": float(used), "resets_at": reset}}
    if five is not None:
        reading["five_hour"] = {"used_percentage": float(five)}
    ac.write_json(ac.path_in(root, q["file"]), reading)
    return reading


def main(argv):
    if "--session-start" in argv:
        try:
            root = ac.find_root()
            print("[advisor] " + line(gauge(root, ac.load_config(root))) +
                  ". Read HANDOFF.md first; /resume-project gives the full catch-up.")
        except BaseException as e:  # a SessionStart hook must never break the session
            print("[advisor] quota gauge unavailable (%s)" % e)
        return 0
    root = ac.find_root()
    cfg = ac.load_config(root)
    if "--set-used" in argv:
        i = argv.index("--set-used")
        five = float(argv[argv.index("--five") + 1]) if "--five" in argv else None
        set_used(root, cfg, float(argv[i + 1]), five)
    g = gauge(root, cfg)
    print(json.dumps(g) if "--json" in argv else line(g))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
