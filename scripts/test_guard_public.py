#!/usr/bin/env python3
"""Tests for .claude/hooks/guard-public.py, run in throwaway repositories.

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


class Repo:
    def __init__(self, base, name):
        self.path = Path(base) / name
        remote = f"{self.path}.git"
        subprocess.run(["git", "init", "-q", "--bare", remote], check=True)
        subprocess.run(["git", "init", "-q", "-b", "main", str(self.path)], check=True)
        self.git("config", "user.name", "test")
        self.git("config", "user.email", "test@example.invalid")
        self.write(".gitignore", ".claude/private-terms.txt\n")
        self.write(".claude/private-terms.txt", "# comment\nzebra\\s?corp\n")
        self.write("a.txt", "hello\n")
        self.commit("init")
        self.git("remote", "add", "origin", remote)
        self.git("push", "-q", "origin", "main")

    def git(self, *args):
        subprocess.run(["git", "-C", str(self.path), *args], check=True, capture_output=True)

    def write(self, name, text):
        target = self.path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", message)

    def denied(self, command):
        result = subprocess.run(
            [sys.executable, str(HOOK)], capture_output=True, text=True, check=True,
            input=json.dumps({"tool_input": {"command": command}}),
            env={**os.environ, "CLAUDE_PROJECT_DIR": str(self.path)},
        )
        if TERM.lower() in result.stdout.lower():
            raise AssertionError("the hook printed the private term")
        return '"permissionDecision": "deny"' in result.stdout


def clean(repo):
    repo.write("a.txt", "changed\n")
    before = repo.denied("git commit -am x")
    repo.commit("x")
    return before or repo.denied("git push")


def other_command(repo):
    return repo.denied(f"echo {TERM}") or repo.denied("git status")


def modified_file(repo):
    repo.write("a.txt", TERM)
    return repo.denied("git commit -am x")


def untracked_file(repo):
    repo.write("new.txt", "zebracorp")
    return repo.denied("git add . && git commit -m x")


def file_name(repo):
    repo.write("zebra corp.txt", "hello")
    repo.commit("x")
    return repo.denied("git push")


def message_in_command(repo):
    return repo.denied(f'git commit --allow-empty -m "for {TERM}"')


def message_in_unpushed_commit(repo):
    repo.commit(TERM)
    return repo.denied("git -C . push")


def added_then_removed(repo):
    repo.write("b.txt", TERM)
    repo.commit("add")
    (repo.path / "b.txt").unlink()
    repo.commit("remove")
    return repo.denied("git push origin main")


def other_branch(repo):
    repo.git("checkout", "-q", "-b", "side")
    repo.write("s.txt", TERM)
    repo.commit("side")
    repo.git("checkout", "-q", "main")
    return repo.denied("git push --all")


def missing_list_push(repo):
    (repo.path / ".claude/private-terms.txt").unlink()
    return repo.denied("git push")


def missing_list_commit(repo):
    (repo.path / ".claude/private-terms.txt").unlink()
    return repo.denied("git commit -m x")


def invalid_pattern(repo):
    repo.write(".claude/private-terms.txt", "(")
    return repo.denied("git push")


def commit_and_push(repo):
    return repo.denied("git commit -m x && git push")


def removing_published_term(repo):
    repo.write("a.txt", TERM)
    repo.commit("old")
    repo.git("push", "-q", "origin", "main")
    repo.write("a.txt", "clean")
    return repo.denied("git commit -am clean")


EXPECT_DENIED = [modified_file, untracked_file, file_name, message_in_command,
                 message_in_unpushed_commit, added_then_removed, other_branch,
                 missing_list_push, invalid_pattern, commit_and_push]
EXPECT_ALLOWED = [clean, other_command, missing_list_commit, removing_published_term]


class GuardTest(unittest.TestCase):
    def test_cases(self):
        cases = [(c, True) for c in EXPECT_DENIED] + [(c, False) for c in EXPECT_ALLOWED]
        with tempfile.TemporaryDirectory() as base, ThreadPoolExecutor(4) as pool:
            jobs = [(c, want, pool.submit(lambda c=c: c(Repo(base, c.__name__)))) for c, want in cases]
            for case, want, job in jobs:
                with self.subTest(case.__name__):
                    self.assertEqual(job.result(), want)


if __name__ == "__main__":
    unittest.main()
