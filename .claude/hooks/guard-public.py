#!/usr/bin/env python3
"""Keep confidential words out of this public repository.

As a PreToolUse hook on Bash, it checks commands that commit, push or send something
with gh, and denies them when a private term would be saved or published. A commit is
checked together with untracked files, in case the command also adds them. If the check
cannot finish, it denies. Run with --scan to check everything by hand.

.claude/private-terms.txt holds one case-insensitive regular expression per line.
# starts a comment. Spaces and \\s match any punctuation, spacing or nothing, and
accents are ignored. Escape ( ) . + ? when you mean the character. Git ignores the file,
and this hook refuses any file named like it. Reports show line numbers, never the term.

Limits: it cannot read images or compressed documents (PDF, Office, zip), or commits
that are already public. It does not see git aliases, scripts, shell variables, or
commands typed outside Claude Code. It scans this repository, not others you push.
"""
import glob
import html
import json
import os
import re
import shlex
import subprocess
import sys
import time
import unicodedata
import urllib.parse
from pathlib import Path

ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).resolve().parents[2])
TERMS = ROOT / ".claude" / "private-terms.txt"
MAX_BYTES = 20_000_000
DEADLINE = time.monotonic() + 20  # the hook itself is stopped after 30 seconds
HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1([^\n]*)\n.*?^\s*\2$", re.S | re.M)
PUNCTUATION = ";&|()\n"
SHELLS = {"bash", "sh", "zsh", "eval"}
GIT_VALUE_OPTIONS = {"-c", "-C", "--git-dir", "--work-tree", "--namespace"}
GIT_SAFE_WITH_PUSH = {"push", "status", "log", "diff", "show", "rev-parse", "ls-remote", "ls-files", "config"}
GH_READ_GROUPS = {"search", "status", "browse", "help", "version", "config", "completion", "auth"}
GH_READ_ACTIONS = {"view", "list", "ls", "status", "diff", "checks", "download", "clone", "watch", "checkout"}
GH_API_WRITE = re.compile(r"-[XfF]|--(method|field|raw-field|input)\b")
DIFF = ("--text", "--no-textconv", "--no-ext-diff", "--no-color", "--no-renames",
        "--src-prefix=a/", "--dst-prefix=b/")
COMMIT = "\x01commit "


class CannotCheck(Exception):
    """The message is safe to show."""


def decode(data):
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        pass
    lines = []
    for line in data.split(b"\n"):
        try:
            lines.append(line.decode("utf-8"))
        except UnicodeDecodeError:
            lines.append(line.decode("latin-1"))
    return "\n".join(lines)


def git(*args):
    return decode(subprocess.run(
        ["git", "-C", str(ROOT), "-c", "core.quotePath=false", "-c", "log.showRoot=true", *args],
        capture_output=True, check=True, timeout=max(1, DEADLINE - time.monotonic()),
    ).stdout)


def fold(text):
    """Ignore accents and the style of apostrophes."""
    text = re.sub("[\u0300-\u036f]", "", unicodedata.normalize("NFKD", text))
    return re.sub("[\u2018\u2019\u02bc]", "'", text)


def normalize(text):
    """Also ignore line breaks, UTF-16 padding, and URL and HTML escapes."""
    text = html.unescape(text.replace("\0", ""))
    return re.sub(r"\s+", " ", fold(urllib.parse.unquote(text)))


def load_terms():
    if not TERMS.is_file():
        return []
    terms = []
    for number, line in enumerate(TERMS.read_text(encoding="utf-8-sig").splitlines(), 1):
        line = re.sub(r"(^|\s+)#.*", "", line).strip()
        if line:
            # Keep [classes] and escaped characters; turn spaces and \s into a loose separator.
            line = re.sub(r"(\[[^\]]*\]|\\[^s\s])|\\s[?*+]?|\\?\s+",
                          lambda m: m[1] or r"[\W_]*", fold(line))
            terms.append((number, re.compile(line, re.I)))
    return terms


def redact(terms, text):
    text = normalize(text)
    for _, rx in terms:
        text = rx.sub("[private]", text)
    return text


def match(terms, text, where):
    where = redact(terms, where)
    if len(text) > MAX_BYTES:
        raise CannotCheck(f"{where} is too large to check. Move it away or ignore it.")
    if time.monotonic() > DEADLINE:
        raise CannotCheck("The check took too long.")
    text = normalize(text)
    return [f"{where} (private-terms.txt line {n})" for n, rx in terms if rx.search(text)]


def match_file(terms, name, text, where):
    found = match(terms, name, f"{where}: file name") + match(terms, text, f"{where}: {name}")
    if "private-terms" in name:
        found.append(f"{where}: {redact(terms, name)} looks like a copy of the private list")
    return found


def scan_patch(terms, patch, label):
    """Check added lines and file names. Removed content is fine."""
    found = []
    for part in re.split(r"^(?=\x01commit |diff --git )", patch, flags=re.M):
        if part.startswith(COMMIT):
            label = "commit " + part[len(COMMIT):][:8]
        elif part.startswith("diff --git "):
            header, *lines = part.split("\n")
            if not any(line.startswith("deleted file mode") for line in lines[:2]):
                added = "\n".join(line[1:] for line in lines if line.startswith("+"))
                found += match_file(terms, header.split(" b/")[-1], added, label)
    return found


def read(path):
    if path.is_symlink():
        return os.readlink(path)
    with open(path, "rb") as file:
        return decode(file.read(MAX_BYTES + 1))


def scan_uncommitted(terms):
    found = scan_patch(terms, git("diff", *DIFF), "uncommitted")
    found += scan_patch(terms, git("diff", "--cached", *DIFF), "staged")
    for name in git("ls-files", "-z", "--others", "--exclude-standard").split("\0"):
        if name and not name.endswith("/"):
            found += match_file(terms, name, read(ROOT / name), "untracked")
    return found


def scan_unpublished(terms, sources=()):
    outgoing = ["HEAD", "--branches", "--tags", *sources, "--not", "--remotes=origin"]
    found = scan_patch(terms, git("log", "-p", "--diff-merges=separate", "--format=%x01commit %H",
                                  *DIFF, *outgoing), "commit")
    for entry in git("log", "--format=%x01%H%n%an %ae%n%cn %ce%n%B", *outgoing).split("\x01"):
        found += match(terms, entry, f"commit {entry[:8]}: message")
    refs = git("for-each-ref", "refs/heads", "refs/tags", "--format="
               "%(refname:short) %(if:equals=tag)%(objecttype)%(then)%(contents)%(end)%01")
    for ref in refs.split("\x01"):
        found += match(terms, ref, "a branch or tag: " + ref.strip().split(" ")[0])
    return found


def scan_tracked(terms):
    names = [n for n in git("ls-files", "-z").split("\0") if n and (ROOT / n).is_file()]
    return [hit for n in names for hit in match_file(terms, n, read(ROOT / n), "current file")]


def split_commands(command):
    """Yield (separator before it, words) for each simple command, including nested ones."""
    text = re.sub(r"^\s*#.*$", "", HEREDOC.sub(r"\3", command), flags=re.M)
    lexer = shlex.shlex(text, posix=True, punctuation_chars=PUNCTUATION)
    lexer.whitespace, lexer.commenters, lexer.whitespace_split = " \t\r", "", True
    before, words, commands = "", [], []
    for word in [*lexer, ";"]:
        if word and not word.strip(PUNCTUATION):
            if words:
                commands.append((before, words))
            before, words = word.strip("\n") or ";", []
        else:
            words.append(word)
    for before, words in commands:
        yield before, words
        nested = SHELLS & {os.path.basename(w) for w in words}
        for word in words:
            if "$(" in word or (nested and re.search(r"\s", word)):
                yield from split_commands(word)


def git_subcommand(args):
    args = list(args)
    while args and args[0].startswith("-"):
        del args[:2 if args[0] in GIT_VALUE_OPTIONS else 1]
    return (args[0], args[1:]) if args else ("", [])


def gh_publishes(args):
    words, rest = [], list(args)
    while rest:
        word = rest.pop(0)
        if word in ("-R", "--repo", "--hostname"):
            del rest[:1]
        elif not word.startswith("-"):
            words.append(word)
    if not words or words[0] in GH_READ_GROUPS:
        return False
    if words[0] == "api":
        return any(GH_API_WRITE.match(a) for a in args)
    return len(words) > 1 and words[1] not in GH_READ_ACTIONS


def files_in(args, folder):
    """Return (name, path) for each existing file that the arguments name."""
    files = {}
    for arg in args:
        if len(arg) > 1000 or "\n" in arg:
            continue
        names = {arg, arg.lstrip("<"), arg.split("#")[0]} | {arg[m.end():] for m in re.finditer("[=@]", arg)}
        if arg.startswith("-"):
            names.add(arg[2:])
        for name in names - {""}:
            path = folder / os.path.expanduser(name)
            for found in [path] if path.exists() else map(Path, glob.glob(str(path))):
                if found.is_file():
                    files[str(found)] = (name if found == path else found.name, found)
    return files.values()


def push_sources(args):
    """Return the commits named in a push, such as other/main in 'other/main:main'."""
    if "--mirror" in args:
        return ["--all"]
    sources = []
    for ref in [a for a in args if not a.startswith("-")][1:]:
        source = ref.lstrip("+").split(":")[0]
        if source and not subprocess.run(["git", "-C", str(ROOT), "rev-parse", "-q", "--verify",
                                          f"{source}^{{commit}}"], capture_output=True).returncode:
            sources.append(source)
    return sources


def check_command(command, folder=ROOT):
    """Return the reasons to deny this command; an empty list allows it."""
    if not re.search(r"\b(git|gh)\b", command):
        return []
    command = command.replace("\\\n", " ")
    try:
        commands = list(split_commands(command))
    except ValueError:  # unbalanced quotes: the shell would probably refuse it too
        if re.search(r"\b(commit|push|gh)\b", command):
            return ["The command could not be read. Check its quotes, or split it into simpler commands."]
        return []

    actions, sources, files, publishes = set(), [], [], False
    for before, words in commands:
        if words[0] == "cd" and len(words) > 1:
            folder = folder / os.path.expanduser(words[1])
        at = next((i for i, w in enumerate(words) if os.path.basename(w) in ("git", "gh")), None)
        if at is None:
            continue
        args = words[at + 1:]
        if os.path.basename(words[at]) == "git":
            action, args = git_subcommand(args)
            actions.add(action)
            if action == "push":
                publishes = True
                sources += push_sources(args)
            elif action == "commit":
                files += files_in(args, folder)
        elif gh_publishes(args):
            publishes = True
            files += files_in(args, folder)
            text = [re.sub(r"\$\(\s*cat\s*\)", "", a) for a in args]
            if before == "|" or any("$(" in a or a.endswith("$") or re.search(r"`\s*cat\b", a) for a in text):
                return ["gh would send the output of another command, which cannot be checked. "
                        "Write the text to a file and pass the file."]
    if publishes and actions - GIT_SAFE_WITH_PUSH - {""}:
        return ["Run git commands that change commits separately from git push or gh, "
                "so the result can be checked before it is published."]
    if not publishes and "commit" not in actions:
        return []

    terms = load_terms()
    if not terms:
        return [".claude/private-terms.txt is missing or empty, so nothing can be checked. "
                "Restore it first."] if publishes else []
    found = match(terms, command, "the command itself")
    for name, path in files:
        found += match_file(terms, name, read(path), "file in the command")
    if "commit" in actions:
        found += scan_uncommitted(terms)
    if publishes:
        found += scan_tracked(terms) + scan_unpublished(terms, sources)
    return list(dict.fromkeys(found))


def scan_all():
    terms = load_terms()
    if not terms:
        return [".claude/private-terms.txt is missing or empty, so nothing can be checked."]
    return list(dict.fromkeys(scan_tracked(terms) + scan_uncommitted(terms) + scan_unpublished(terms)))


def guarded(check, *args):
    try:
        return check(*args)
    except CannotCheck as error:
        return [str(error)]
    except Exception as error:  # show only the type: the message could contain a term
        return [f"The check could not run: {type(error).__name__}"]


def check_input():
    data = json.loads(sys.stdin.buffer.read())
    return check_command(data["tool_input"]["command"], Path(data.get("cwd") or ROOT))


def main():
    if "--scan" in sys.argv:
        found = guarded(scan_all)
        print("\n".join(found) or "No private terms in current files or unpublished commits.")
        return 1 if found else 0
    found = guarded(check_input)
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
