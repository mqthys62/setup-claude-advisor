"""Shared helpers for the advisor tools: find the project, load its config, run git.

Standard library only. Every tool imports this file from its own folder.
"""
import copy
import json
import os
import subprocess
import time

CONFIG_REL = os.path.join(".claude-advisor", "config.json")

DEFAULTS = {
    "project": "",
    "language": "en",
    "definition_of_done": "",
    "commands": {"setup": "", "build": "", "test": "", "probe": ""},
    "models": {"worker": "opus", "scout": "sonnet"},
    "workers": {"max": 2, "near_reset_bonus": 0, "fallback": 1},
    "quota": {
        "source": "statusline",            # statusline | manual | none
        "file": ".claude-advisor/state/quota.json",
        "history": ".claude-advisor/state/quota-history.jsonl",
        "target_pct_at_reset": 95.0,       # where the weekly use may stand at the reset
        "head_start_pct": 5.0,             # allowance at the week's start, melting to zero by the reset
        "over_line_stop_pct": 5.0,         # this many points over the line: no new launch
        "five_hour_stop_pct": 85.0,        # the 5-hour window this full: no new launch
        "near_reset_hours": 36.0,
        "reset_weekday": "",               # manual source only: monday..sunday
        "reset_time": "",                  # manual source only: HH:MM, local time
        "checkin_hours": 3,
    },
    "protected_paths": [".env", ".env.*", "**/*.pem", "**/*.key"],
    "constraints": [],
    "paths": {
        "state": ".claude-advisor/state",
        "work": ".claude-advisor/work",                         # briefs (orchestrator only)
        "handbacks": "~/.claude-advisor-work/{project}/handbacks",  # outside the checkout: workers write here
        "gates": ".claude-advisor/state/gates",
        "study": ".claude-advisor/study",  # extracted material of a studied app: git-ignored, never leaves
    },
    "gate": {"timeout_s": 3600},
    "land": {"branch": "main", "push": "ask", "state_docs": ["HANDOFF.md"],
             "journal_marker": "<!-- advisor:journal -->"},
    "machine": {"busy_processes": [], "max_load_per_cpu": 0.8, "hands_off_file": ".claude-advisor/state/hands-off"},
    "lot_cost": {
        "transcript_glob": "~/.claude/projects/*/*/subagents/agent-{agent}.jsonl",
        "weights": {"input": 1.0, "cache_write_5m": 1.25, "cache_write_1h": 2.0, "cache_read": 0.1, "output": 5.0},
    },
    # What the project relies on, recorded at kickoff and checked at each resume.
    # mcp_servers: [{"name", "for", "writes_outward", "needs": [CLIs it runs on]}];
    # skills: [{"name", "for"}]; clis: [{"name", "for"}]
    # trusted: what Claude may install WITHOUT asking when the project expects it and it is missing,
    # from that official source and with that exact command. Only the user adds an entry.
    "tools": {
        "mcp_servers": [],
        "skills": [],
        "clis": [{"name": "git", "for": "version control (the kit needs it)"},
                 {"name": "python3", "for": "the kit's tools"}],
        "trusted": [
            {"name": "rea", "kind": "mcp_server",
             "source": "github.com/morluto/rea, npm package rea-agents",
             "for": "study an existing application locally (/study-feature)",
             "install": "npx -y rea-agents@latest setup --client claude_code --yes --json",
             "check": "npx -y rea-agents@latest doctor --client claude_code --skill --json",
             "needs": ["node", "npx"], "writes_outward": False,
             "after": "the user restarts Claude Code so that the new server and skill load"},
            {"name": "setup-claude-advisor", "kind": "skills",
             "source": "the setup-claude-advisor checkout this project was installed from",
             "for": "the kit's own skills (/kickoff, /resume-project, /land-lot...)",
             "install": "python3 <kit checkout>/install.py <project> --apply",
             "check": "every skill folder of the kit is present under .claude/skills/",
             "needs": ["python3"], "writes_outward": False, "after": ""},
        ],
    },
    # The status line (statusline_tap.py): which segments, in which order, and its reading budget.
    "statusline": {
        "segments": ["model", "context", "cost", "tokens", "thinking", "agents", "cache", "duration", "limits"],
        "color": True,
        "prices": ".claude-advisor/prices.json",       # USD per million tokens, editable
        "cache": ".claude-advisor/state/statusline",   # per-session reading cache, git-ignored
        "budget_ms": 200,                               # per refresh; beyond it the detail waits
        "budget_mb": 64,                                # transcript MB read per refresh at most
    },
    "tracker": {
        "file": ".claude-advisor/state/tracker.html",  # git-ignored
        "publish": "ask",                               # ask | yes | no: publishing leaves the machine
        "url": "",                                      # the page's address, kept after the first publish
        "answers": True,                                # the owner answers on the page (needs its store)
        "note_max": 1500,                               # characters per note or message (100..4000)
    },
}


def merge(base, over):
    """Deep merge: values of `over` win, dicts are merged key by key."""
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = merge(out[k], v)
        else:
            out[k] = v
    return out


def find_root(start=None):
    """The nearest folder at or above `start` that holds .claude-advisor/config.json."""
    d = os.path.abspath(start or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())
    while True:
        if os.path.isfile(os.path.join(d, CONFIG_REL)):
            return d
        parent = os.path.dirname(d)
        if parent == d:
            raise SystemExit("no .claude-advisor/config.json at or above " + (start or os.getcwd()))
        d = parent


def load_config(root):
    with open(os.path.join(root, CONFIG_REL), encoding="utf-8") as f:
        raw = json.load(f)
    return merge(DEFAULTS, raw)


def slug(cfg, root):
    """The project's name reduced to letters, digits, - and _ (the folder name when unset)."""
    name = (cfg or {}).get("project") or os.path.basename(os.path.abspath(root))
    s = "".join(c if c.isalnum() or c in "-_" else "-" for c in name.strip()).strip("-")
    return s or "project"


def path_in(root, rel, cfg=None):
    """A config path, relative to the project unless absolute or ~-prefixed; {project} is the slug."""
    rel = os.path.expanduser(rel.replace("{project}", slug(cfg, root)))
    return rel if os.path.isabs(rel) else os.path.join(root, rel)


def git(root, *args, check=True):
    r = subprocess.run(["git", "-C", root] + list(args), capture_output=True, text=True)
    if check and r.returncode != 0:
        raise SystemExit("git %s failed: %s" % (" ".join(args), r.stderr.strip()))
    return r.stdout


def stamp():
    return time.strftime("%Y-%m-%d %H:%M")


def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write_json(path, data):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
        f.write("\n")
    os.replace(tmp, path)
