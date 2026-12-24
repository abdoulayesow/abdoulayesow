#!/usr/bin/env python3
"""Keep confidential words out of this public repository.

As a PreToolUse hook on Bash, it checks `git commit` and `git push` commands and
denies them when a private term appears in the command, in uncommitted text, or in
any commit that is not on a remote yet. Run with --scan to check by hand.

The terms live in .claude/private-terms.txt, which git ignores. Reports give the
location and the term's line number, never the term itself.

Limits: it reads text, not images, and it only sees commands Claude runs.
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).resolve().parents[2])
TERMS = ROOT / ".claude" / "private-terms.txt"
GIT_ACTION = re.compile(r"\bgit\b[^\n;&|]*?\s(commit|push)\b")


def git(*args):
    return subprocess.run(
        ["git", "-C", str(ROOT), "-c", "core.quotePath=false", *args],
        capture_output=True, check=True, timeout=20,
    ).stdout.decode("utf-8", "replace")


def load_terms():
    if not TERMS.is_file():
        return []
    lines = TERMS.read_text(encoding="utf-8").splitlines()
    return [(n, re.compile(line.strip(), re.I)) for n, line in enumerate(lines, 1)
            if line.strip() and not line.lstrip().startswith("#")]


def match(terms, text, where):
    for _, rx in terms:
        where = rx.sub("[private]", where)
    return [f"{where} (private-terms.txt line {n})" for n, rx in terms if rx.search(text)]


def scan_patch(terms, patch, label):
    """Check added lines, file names and commit messages. Removed lines are fine."""
    found, name = [], "message"
    for line in patch.splitlines():
        if line.startswith("commit "):
            label, name = line[:15], "message"
        elif line.startswith("diff --git "):
            name = line.split(" b/")[-1]
            found += match(terms, name, f"{label}: file name")
        elif line.startswith("+") or name == "message":
            found += match(terms, line, f"{label}: {name}")
    return found


def scan_repo(terms):
    found = scan_patch(terms, git("diff", "HEAD", "--no-ext-diff"), "uncommitted")
    for name in git("ls-files", "-z", "--others", "--exclude-standard").split("\0"):
        if name:
            text = (ROOT / name).read_bytes().decode("utf-8", "replace")
            found += match(terms, f"{name}\n{text}", f"untracked: {name}")
    outgoing = git("log", "-p", "-m", "--no-ext-diff", "--no-color", "HEAD",
                   "--branches", "--tags", "--not", "--remotes")
    return list(dict.fromkeys(found + scan_patch(terms, outgoing, "commit")))


def problems(command=""):
    actions = set(GIT_ACTION.findall(command))
    if {"commit", "push"} <= actions:
        return ["Run git commit and git push as separate commands, so the commit can be checked."]
    try:
        terms = load_terms()
        if not terms:
            if actions == {"commit"}:
                return []
            return [".claude/private-terms.txt is missing or empty, so nothing can be checked. Restore it first."]
        return match(terms, command, "the command itself") + scan_repo(terms)
    except (OSError, re.error, subprocess.SubprocessError) as error:
        return [f"The check could not run: {type(error).__name__}"]


def main():
    if "--scan" in sys.argv:
        found = problems()
        print("\n".join(found) or "No private terms found.")
        return 1 if found else 0
    try:
        command = json.load(sys.stdin).get("tool_input", {}).get("command", "")
    except (ValueError, AttributeError):
        return 0
    if not GIT_ACTION.search(command):
        return 0
    found = problems(command)
    if found:
        reason = "Blocked by guard-public.py, because this repository is public:\n- " + "\n- ".join(found[:10])
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
