#!/usr/bin/env python3
"""Keep confidential words out of this public repository.

As a PreToolUse hook on Bash, it checks commands that commit, push or publish text
with gh, and denies them when a private term would be saved or published. If the
check itself fails, it denies. Run with --scan to check everything by hand.

.claude/private-terms.txt holds one case-insensitive regular expression per line;
# starts a comment. A space also matches a hyphen, an underscore or nothing. Escape
( ) . + ? when you mean the character. Git ignores the file, and this hook refuses
any file named like it. Reports never show the term, only its line number.

Limits: it cannot read images or compressed documents (PDF, Office, zip), or commits
that are already public. It does not see git aliases, scripts, or commands typed
outside Claude Code.
"""
import json
import os
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).resolve().parents[2])
TERMS = ROOT / ".claude" / "private-terms.txt"
GIT_ACTION = re.compile(r"\bgit\b[^\n;&|]*?\s(commit|push)\b")
GH_PUBLISH = re.compile(
    r"\bgh\s+(?:(?:pr|issue|release|gist|repo)\s+(?:create|edit|comment|review|merge)\b"
    r"|api\b[^\n;&|]*\s(?:-X|--method|-f|-F|--field|--raw-field|--input)\b)")
HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1([^\n]*)\n.*?^\s*\2$", re.S | re.M)
QUOTED = re.compile(r"'[^']*'|\"(?:\\.|[^\"\\])*\"")
TEXT_FILE = re.compile(r"\s(?:-F|--file|--body-file|--notes-file|--input)[ =]([^\s'\"-][^\s'\"]*)")
DIFF = ("--text", "--no-textconv", "--no-ext-diff", "--no-color", "--no-renames",
        "--src-prefix=a/", "--dst-prefix=b/")
COMMIT = "\x01commit "


def git(*args):
    return subprocess.run(
        ["git", "-C", str(ROOT), "-c", "core.quotePath=false", "-c", "log.showRoot=true", *args],
        capture_output=True, check=True, timeout=20,
    ).stdout.decode("utf-8", "replace")


def normalize(text):
    """Make line breaks, accents, apostrophes and UTF-16 padding irrelevant."""
    text = unicodedata.normalize("NFKC", text.replace("\0", ""))
    return re.sub(r"\s+", " ", re.sub("[\u2018\u2019\u02bc]", "'", text))


def load_terms():
    if not TERMS.is_file():
        return []
    lines = TERMS.read_text(encoding="utf-8-sig").splitlines()
    return [(n, re.compile(normalize(line).strip().replace(" ", r"[\s_-]*"), re.I))
            for n, line in enumerate(lines, 1) if line.strip() and not line.lstrip().startswith("#")]


def match(terms, text, where):
    text = normalize(text)
    where = normalize(where)
    for _, rx in terms:
        where = rx.sub("[private]", where)
    return [f"{where} (private-terms.txt line {n})" for n, rx in terms if rx.search(text)]


def match_file(terms, name, text, where):
    found = match(terms, name, f"{where}: file name") + match(terms, text, f"{where}: {name}")
    if "private-terms" in name:
        found.append(f"{where}: {name} looks like a copy of the private list")
    return found


def scan_patch(terms, patch, label):
    """Check added lines, file names and commit messages. Removed content is fine."""
    found = []
    for part in re.split(r"^(?=\x01commit |diff --git )", patch, flags=re.M):
        if part.startswith(COMMIT):
            label = "commit " + part[len(COMMIT):][:8]
            found += match(terms, part, f"{label}: message")
        elif part.startswith("diff --git "):
            header, *lines = part.split("\n")
            if not any(line.startswith("deleted file mode") for line in lines[:2]):
                added = "\n".join(line[1:] for line in lines if line.startswith("+"))
                found += match_file(terms, header.split(" b/")[-1], added, label)
    return found


def read(path):
    data = os.readlink(path).encode() if path.is_symlink() else path.read_bytes()
    return data.decode("utf-8", "replace")


def scan_uncommitted(terms):
    found = scan_patch(terms, git("diff", *DIFF), "uncommitted")
    found += scan_patch(terms, git("diff", "--cached", *DIFF), "staged")
    for name in git("ls-files", "-z", "--others", "--exclude-standard").split("\0"):
        if name and not name.endswith("/"):
            found += match_file(terms, name, read(ROOT / name), "untracked")
    return found


def scan_unpublished(terms):
    log = git("log", "-p", "--diff-merges=separate", "--format=%x01commit %H%n%an %ae%n%cn %ce%n%B", *DIFF,
              "HEAD", "--branches", "--tags", "--not", "--remotes=origin")
    found = scan_patch(terms, log, "commit")
    refs = git("for-each-ref", "refs/heads", "refs/tags", "--format="
               "%(refname:short) %(if:equals=tag)%(objecttype)%(then)%(contents)%(end)%01")
    for ref in refs.split("\x01"):
        found += match(terms, ref, "a branch or tag: " + ref.strip().split(" ")[0])
    return found


def scan_tracked(terms):
    names = [n for n in git("ls-files", "-z").split("\0") if n and (ROOT / n).is_file()]
    return [hit for n in names for hit in match_file(terms, n, read(ROOT / n), "current file")]


def check_command(command):
    """Return the reasons to deny this command; an empty list allows it."""
    command = command.replace("\\\n", " ")
    outside_text = QUOTED.sub("Q", HEREDOC.sub(r"\3", command))
    direct = set(GIT_ACTION.findall(outside_text))
    actions = direct | set(GIT_ACTION.findall(command))
    publishes = "push" in actions or bool(GH_PUBLISH.search(command))
    if not actions and not publishes:
        return []
    if {"commit", "push"} <= direct:
        return ["Run git commit and git push as separate commands, so the commit can be checked."]
    terms = load_terms()
    if not terms:
        return [".claude/private-terms.txt is missing or empty, so nothing can be checked. "
                "Restore it first."] if publishes else []
    found = match(terms, command, "the command itself")
    for name in TEXT_FILE.findall(command):
        if (ROOT / name).is_file():
            found += match_file(terms, name, read(ROOT / name), "text file")
    if "commit" in actions:
        found += scan_uncommitted(terms)
    if publishes:
        found += scan_unpublished(terms)
    return list(dict.fromkeys(found))


def scan_all():
    terms = load_terms()
    if not terms:
        return [".claude/private-terms.txt is missing or empty, so nothing can be checked."]
    return list(dict.fromkeys(scan_tracked(terms) + scan_uncommitted(terms) + scan_unpublished(terms)))


def main():
    if "--scan" in sys.argv:
        found = scan_all()
        print("\n".join(found) or "No private terms in current files or unpublished commits.")
        return 1 if found else 0
    try:
        command = json.load(sys.stdin).get("tool_input", {}).get("command", "")
    except (ValueError, AttributeError):
        return 0
    try:
        found = check_command(command)
    except Exception as error:  # an unchecked push must not go through
        found = [f"The check could not run: {type(error).__name__}"]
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
