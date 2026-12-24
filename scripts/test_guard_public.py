#!/usr/bin/env python3
"""Tests for .claude/hooks/guard-public.py, run in throwaway repositories.

Each case returns the hook's reason for denying ("" means allowed), and the reason
must contain the expected text, so a denial for the wrong cause fails the test.
Run: python3 scripts/test_guard_public.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HOOK = Path(__file__).resolve().parents[1] / ".claude/hooks/guard-public.py"
TERM = "Zebra Corp"
LIST = ".claude/private-terms.txt"
CASES = []


def case(expected):
    def add(function):
        CASES.append((function, expected))
        return function
    return add


class Repo:
    def __init__(self, base, name):
        self.path = Path(base) / name
        remote = f"{self.path}.git"
        subprocess.run(["git", "init", "-q", "--bare", remote], check=True)
        subprocess.run(["git", "init", "-q", "-b", "main", str(self.path)], check=True)
        self.git("config", "user.name", "test")
        self.git("config", "user.email", "test@example.invalid")
        self.write(".gitignore", ".claude/private-terms.txt\n")
        self.write(LIST, "# comment\nzebra corp\n")
        self.write("a.txt", "hello\n")
        self.commit("init")
        self.git("remote", "add", "origin", remote)
        self.git("push", "-q", "origin", "main")

    def git(self, *args):
        subprocess.run(["git", "-C", str(self.path), *args], check=True, capture_output=True)

    def write(self, name, text):
        target = self.path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(text if isinstance(text, bytes) else text.encode())

    def commit(self, message="x"):
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", message)

    def run(self, command):
        result = subprocess.run(
            [sys.executable, str(HOOK)], capture_output=True, text=True,
            input=json.dumps({"tool_input": {"command": command}}),
            env={**os.environ, "CLAUDE_PROJECT_DIR": str(self.path)},
        )
        if result.returncode:
            raise AssertionError(f"the hook crashed: {result.stderr[-300:]}")
        if TERM.lower() in result.stdout.lower():
            raise AssertionError("the hook printed the private term")
        if not result.stdout:
            return ""
        output = json.loads(result.stdout)["hookSpecificOutput"]
        assert output["permissionDecision"] == "deny"
        return output["permissionDecisionReason"]

    def push_with(self, name, text):
        self.write(name, text)
        self.commit()
        return self.run("git push")


# Allowed

@case("")
def clean(repo):
    repo.write("a.txt", "changed\n")
    before = repo.run("git commit -am x")
    repo.commit()
    return before + repo.run("git push")


@case("")
def other_commands(repo):
    return repo.run(f"echo {TERM}") + repo.run("git status") + repo.run(f"gh api repos/x/{TERM}")


@case("")
def missing_list_commit(repo):
    (repo.path / LIST).unlink()
    return repo.run("git commit -m x")


@case("")
def removing_published_content(repo):
    repo.write("zebracorp.txt", TERM)
    repo.write("a.txt", TERM)
    repo.commit()
    repo.git("push", "-q", "origin", "main")
    (repo.path / "zebracorp.txt").unlink()
    repo.write("a.txt", "clean")
    before = repo.run("git commit -am clean")
    repo.commit()
    return before + repo.run("git push")


@case("")
def amending_the_term_away(repo):
    repo.write("a.txt", TERM)
    repo.commit()
    repo.write("a.txt", "clean")
    repo.git("add", "-A")
    return repo.run("git commit --amend --no-edit")


@case("")
def text_about_both_actions(repo):
    quoted = repo.run("git commit -m 'Document the git push rule'")
    return quoted + repo.run("git commit -F - <<'EOF'\nExplain git push\nEOF")


@case("")
def odd_untracked_paths(repo):
    subprocess.run(["git", "init", "-q", str(repo.path / "nested")], check=True)
    (repo.path / "broken").symlink_to("nowhere")
    return repo.run("git commit -m x")


# Denied when committing

@case("uncommitted: a.txt (private-terms.txt line 2)")
def modified_file(repo):
    repo.write("a.txt", TERM)
    return repo.run("git commit -am x")


@case("uncommitted: a.txt")
def external_diff_tool(repo):
    repo.git("config", "diff.external", "true")
    repo.write("a.txt", TERM)
    return repo.run("git commit -am x")


@case("staged: a.txt")
def staged_then_cleaned(repo):
    repo.write("a.txt", TERM)
    repo.git("add", "-A")
    repo.write("a.txt", "clean")
    return repo.run("git commit -m x")


@case("untracked: new.txt")
def untracked_file(repo):
    repo.write("new.txt", "zebra-corp")
    return repo.run("git add . && git commit -m x")


@case("the command itself")
def message_in_command(repo):
    return repo.run(f'git commit --allow-empty -m "for {TERM}"')


@case("text file: msg.txt")
def message_in_file(repo):
    repo.write(".gitignore", "msg.txt\n")
    repo.write("msg.txt", TERM)
    return repo.run("git commit -F msg.txt")


@case("separate commands")
def commit_and_push(repo):
    return repo.run("git commit -m x && git push")


@case("separate commands")
def commit_by_heredoc_and_push(repo):
    return repo.run("git commit -F - <<'EOF' && git push\nmessage\nEOF")


@case("copy of the private list")
def copied_list(repo):
    repo.write(".claude/private-terms.bak", r"zebra\s?corp")
    return repo.run("git add . && git commit -m x")


# Denied when pushing

@case("copy of the private list")
def forced_list(repo):
    repo.git("add", "-f", LIST)
    repo.commit()
    return repo.run("git push")


@case("file name")
def file_name(repo):
    return repo.push_with("zebra corp.txt", "hello")


@case("message")
def message_in_unpushed_commit(repo):
    repo.commit(TERM)
    return repo.run("git -C . push")


@case(": b.txt")
def added_then_removed(repo):
    repo.write("b.txt", TERM)
    repo.commit()
    (repo.path / "b.txt").unlink()
    repo.commit()
    return repo.run("git push origin main")


@case(": s.txt")
def other_branch(repo):
    repo.git("checkout", "-q", "-b", "side")
    repo.write("s.txt", TERM)
    repo.commit()
    repo.git("checkout", "-q", "main")
    return repo.run("git push --all")


@case(": d.txt")
def detached_head(repo):
    repo.git("checkout", "-q", "--detach")
    return repo.push_with("d.txt", TERM)


@case(": t.txt")
def commit_only_on_a_tag(repo):
    repo.git("checkout", "-q", "--detach")
    repo.write("t.txt", TERM)
    repo.commit()
    repo.git("tag", "v1")
    repo.git("checkout", "-q", "main")
    return repo.run("git push --tags")


@case(": a.txt")
def added_in_a_merge(repo):
    repo.git("config", "log.diffMerges", "off")
    repo.git("checkout", "-q", "-b", "side")
    repo.write("s.txt", "side")
    repo.commit()
    repo.git("checkout", "-q", "main")
    repo.git("merge", "-q", "--no-ff", "--no-commit", "side")
    repo.write("a.txt", TERM)
    repo.commit("merge")
    return repo.run("git push")


@case("message")
def config_hides_messages(repo):
    repo.git("config", "format.pretty", "oneline")
    repo.git("commit", "-q", "--allow-empty", "-m", "title", "-m", TERM)
    return repo.run("git push")


@case(": a.txt")
def config_changes_diffs(repo):
    repo.git("config", "color.ui", "always")
    repo.git("config", "diff.noprefix", "true")
    repo.git("config", "diff.external", "true")
    return repo.push_with("a.txt", TERM)


@case(": a.txt")
def wrapped_over_two_lines(repo):
    return repo.push_with("a.txt", "work for Zebra\n  Corp today\n")


@case(": a.txt")
def after_a_carriage_return(repo):
    return repo.push_with("a.txt", b"x\rzebra corp\x0c\n")


@case(": u.txt")
def utf16_text(repo):
    return repo.push_with("u.txt", TERM.encode("utf-16"))


@case(": n.svg")
def marked_as_binary(repo):
    repo.write(".gitattributes", "*.svg -diff\n")
    return repo.push_with("n.svg", f"<svg>{TERM}</svg>")


@case("a branch or tag")
def tag_message(repo):
    repo.git("tag", "-a", "v1", "-m", TERM)
    return repo.run("git push --tags")


@case("a branch or tag")
def branch_name(repo):
    repo.git("branch", "zebracorp-demo")
    return repo.run("git push -u origin HEAD")


@case(": a.txt")
def pushed_to_another_remote(repo):
    subprocess.run(["git", "init", "-q", "--bare", f"{repo.path}-backup.git"], check=True)
    repo.git("remote", "add", "backup", f"{repo.path}-backup.git")
    repo.write("a.txt", TERM)
    repo.commit()
    repo.git("push", "-q", "backup", "main")
    return repo.run("git push origin main")


@case("message")
def split_command(repo):
    repo.commit(TERM)
    return repo.run("git \\\n push origin main")


@case("message")
def quoted_command(repo):
    repo.commit(TERM)
    return repo.run('bash -c "git push"') and repo.run("git -c x='a|b' push")


@case("the command itself")
def pull_request_text(repo):
    return repo.run(f'gh pr create --title x --body "for {TERM}"')


@case("the command itself")
def repo_description(repo):
    return repo.run(f'gh repo edit --description "{TERM}"')


# The list itself

@case("missing or empty")
def missing_list_push(repo):
    (repo.path / LIST).unlink()
    return repo.run("git push")


@case("could not run")
def invalid_pattern(repo):
    repo.write(LIST, "(")
    return repo.run("git push")


@case("could not run")
def wrong_encoding(repo):
    repo.write(LIST, "Café".encode("cp1252"))
    return repo.run("git push")


@case("line 1")
def byte_order_mark(repo):
    repo.write(LIST, b"\xef\xbb\xbfzebra corp\n")
    return repo.push_with("a.txt", TERM)


@case("line 1")
def accents_and_apostrophes(repo):
    repo.write(LIST, "caf\u00e9 d'or\n")
    return repo.push_with("a.txt", "Cafe\u0301 d\u2019Or")


class GuardTest(unittest.TestCase):
    def test_cases(self):
        with tempfile.TemporaryDirectory() as base, ThreadPoolExecutor(4) as pool:
            jobs = [(f, want, pool.submit(lambda f=f: f(Repo(base, f.__name__)))) for f, want in CASES]
            for function, want, job in jobs:
                with self.subTest(function.__name__):
                    if want:
                        self.assertIn(want, job.result())
                    else:
                        self.assertEqual(job.result(), "")

    def test_scan_finds_published_text(self):
        with tempfile.TemporaryDirectory() as base:
            repo = Repo(base, "scan")
            repo.write("a.txt", TERM)
            repo.commit()
            repo.git("push", "-q", "origin", "main")
            result = subprocess.run([sys.executable, str(HOOK), "--scan"], capture_output=True, text=True,
                                    env={**os.environ, "CLAUDE_PROJECT_DIR": str(repo.path)})
            self.assertEqual(result.returncode, 1)
            self.assertIn("current file: a.txt", result.stdout)


if __name__ == "__main__":
    unittest.main()
