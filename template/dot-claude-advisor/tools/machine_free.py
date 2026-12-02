#!/usr/bin/env python3
"""May a heavy job run on this machine now? Run it before any build, benchmark or long suite.

  machine_free.py        prints the reason; exit 0 free, 1 busy, 2 unknown

Busy when:
  - the hands-off file exists (machine.hands_off_file): the user's way to say "not now"
    (create it to pause heavy work; delete it yourself when you are done);
  - one of machine.busy_processes runs (names, case-insensitive; e.g. a video call, a screen
    recording, another build you do not want to compete with);
  - the 1-minute load average is above machine.max_load_per_cpu x CPU count.
One heavy job at a time is still the rule: this check does not replace it.
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import advisor_common as ac  # noqa: E402


def running_names():
    """Lower-case names of running processes, or None when they cannot be listed."""
    names = set()
    if os.path.isdir("/proc"):
        for pid in os.listdir("/proc"):
            if pid.isdigit():
                try:
                    with open("/proc/%s/comm" % pid, encoding="utf-8", errors="replace") as f:
                        names.add(f.read().strip().lower())
                except OSError:
                    pass
        return names
    for cmd in (["ps", "-A", "-o", "comm="], ["tasklist", "/fo", "csv", "/nh"]):
        try:
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=20).stdout
        except (OSError, subprocess.TimeoutExpired):
            continue
        for line in out.splitlines():
            n = line.split(",")[0].strip().strip('"')
            names.add(os.path.basename(n).lower())
        return names
    return None


def verdict(cfg, root, names, load, cpus):
    m = cfg["machine"]
    if os.path.exists(ac.path_in(root, m["hands_off_file"])):
        return 1, "busy: the hands-off file is there (the user asked for no heavy work)"
    wanted = {n.lower() for n in m["busy_processes"]}
    if wanted:
        if names is None:
            return 2, "unknown: cannot list processes"
        hit = sorted(n for n in names if n in wanted or os.path.splitext(n)[0] in wanted)
        if hit:
            return 1, "busy: " + ", ".join(hit) + " running"
    if load is not None and cpus and load > float(m["max_load_per_cpu"]) * cpus:
        return 1, "busy: load %.1f over %.1f" % (load, float(m["max_load_per_cpu"]) * cpus)
    return 0, "free"


def main():
    root = ac.find_root()
    cfg = ac.load_config(root)
    try:
        load = os.getloadavg()[0]
    except (OSError, AttributeError):
        load = None
    code, why = verdict(cfg, root, running_names() if cfg["machine"]["busy_processes"] else set(),
                        load, os.cpu_count())
    print(why)
    return code


if __name__ == "__main__":
    sys.exit(main())
