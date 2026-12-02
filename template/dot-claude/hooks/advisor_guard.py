#!/usr/bin/env python3
"""PreToolUse guard (an example to adapt, not a sandbox).

Claude Code sends the tool call as JSON on stdin; exit 2 blocks it and stderr tells Claude why.
Blocked here:
  Bash   rm / rmdir / shred / unlink, sudo / doas, git clean, git reset --hard, a forced git push,
         find -delete or find -exec rm, also inside bash -c / sh -c strings
  Edit, Write, NotebookEdit
         a file matching protected_paths of .claude-advisor/config.json
Deletions are done one by one from a reviewed list, by the user or with the user's word, never by
pattern. A blocked action is reported to the user, never retried another way or by another agent.
Malformed input: exit 1 (a visible, non-blocking error).
"""
import fnmatch
import json
import os
import re
import shlex
import sys

DELETERS = {"rm", "rmdir", "shred", "unlink"}
ELEVATE = {"sudo", "doas"}
PREFIXES = {"xargs", "exec", "nohup", "env", "time", "command", "nice", "ionice", "timeout", "builtin"}
SEPARATORS = {";", "&&", "||", "|", "&", "(", ")", "\n", "|&", ";;"}
DEFAULT_PROTECTED = [".env", ".env.*", "**/*.pem", "**/*.key"]


def segments(command):
    lex = shlex.shlex(command, posix=True, punctuation_chars=";&|()")
    lex.whitespace_split = True
    lex.commenters = ""
    seg = []
    for tok in lex:
        if tok in SEPARATORS or set(tok) <= set(";&|()"):
            if seg:
                yield seg
            seg = []
        else:
            seg.append(tok)
    if seg:
        yield seg


def bash_problem(command, depth=0):
    """Why this shell command is blocked, or None."""
    if depth > 3:
        return "nested shell strings too deep to check"
    try:
        segs = list(segments(command))
    except ValueError:
        return "a shell command the guard cannot parse (unbalanced quotes): rewrite it plainly"
    for seg in segs:
        words = [w for w in seg if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", w)]
        i = 0
        while i < len(words) and (os.path.basename(words[i]) in PREFIXES or words[i].startswith("-")
                                  or re.match(r"^[0-9.]+[smhd]?$", words[i])):
            i += 1
        if i >= len(words):
            continue
        prog = os.path.basename(words[i])
        args = words[i + 1:]
        if prog in ELEVATE:
            return "no sudo: ask the user to run it"
        if prog in DELETERS:
            return "no %s: list the files to delete and let the user decide, one by one" % prog
        if prog == "git":
            sub, skip = [], False
            for a in args:
                if skip:
                    skip = False
                elif a in ("-C", "-c", "--git-dir", "--work-tree", "--namespace"):
                    skip = True
                elif not a.startswith("-"):
                    sub.append(a)
            verb = sub[0] if sub else ""
            if verb == "clean":
                return "no git clean: it deletes untracked files in bulk"
            if verb == "reset" and "--hard" in args:
                return "no git reset --hard: it throws work away"
            if verb == "push" and (any(a in ("-f", "--force") or a.startswith("--force") for a in args)
                                   or any(a.startswith("+") for a in sub[1:])):
                return "no forced push"
        if prog == "find" and ("-delete" in args or any(
                a in ("-exec", "-execdir", "-ok") and j + 1 < len(args) and os.path.basename(args[j + 1]) in DELETERS
                for j, a in enumerate(args))):
            return "no find -delete / -exec rm: delete one by one from a reviewed list"
        if prog in ("bash", "sh", "zsh", "dash") and "-c" in args:
            j = args.index("-c")
            if j + 1 < len(args):
                why = bash_problem(args[j + 1], depth + 1)
                if why:
                    return why
    return None


def protected(path, root, patterns):
    rel = os.path.relpath(os.path.abspath(os.path.join(root, path)), root).replace(os.sep, "/")
    base = rel.rsplit("/", 1)[-1]
    for pat in patterns:
        bare = pat[3:] if pat.startswith("**/") else pat
        if fnmatch.fnmatch(rel, pat) or fnmatch.fnmatch(rel, bare) or fnmatch.fnmatch(base, bare):
            return pat
    return None


def load_patterns(root):
    try:
        with open(os.path.join(root, ".claude-advisor", "config.json"), encoding="utf-8") as f:
            return json.load(f).get("protected_paths", DEFAULT_PROTECTED)
    except (OSError, ValueError):
        return DEFAULT_PROTECTED


def decide(event, root):
    """(exit code, message) for one PreToolUse event."""
    tool = event.get("tool_name", "")
    inp = event.get("tool_input") or {}
    if tool == "Bash":
        why = bash_problem(str(inp.get("command", "")))
        return (2, "Blocked by the project guard: " + why) if why else (0, "")
    if tool in ("Edit", "Write", "NotebookEdit"):
        path = inp.get("file_path") or inp.get("notebook_path") or ""
        pat = protected(path, root, load_patterns(root)) if path else None
        if pat:
            return 2, "Blocked by the project guard: %s matches protected path %r; ask the user" % (path, pat)
    return 0, ""


def main():
    try:
        event = json.loads(sys.stdin.read())
        if not isinstance(event, dict):
            raise ValueError("not an object")
    except ValueError as e:
        print("advisor guard: unreadable hook input (%s)" % e, file=sys.stderr)
        return 1
    root = os.environ.get("CLAUDE_PROJECT_DIR") or event.get("cwd") or os.getcwd()
    code, msg = decide(event, root)
    if msg:
        print(msg, file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
