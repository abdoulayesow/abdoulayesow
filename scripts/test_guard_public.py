#!/usr/bin/env python3
"""Tests for .claude/hooks/guard-public.py, run in throwaway repositories.

Each case returns the hook's reason for denying ("" means allowed), and the reason
must match the expected pattern, so a denial for the wrong cause fails the test.
Run: python3 scripts/test_guard_public.py
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time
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
        if re.search(r"zebra[\W_]*corp", result.stdout, re.I):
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


@case("")
def push_as_an_ordinary_word(repo):
    (repo.path / LIST).unlink()
    commands = ["git add push-notes.md && git commit -m x", "git stash push b.txt && git commit -m x",
                'grep -rn "git push" README.md', "git log --oneline --grep push",
                "git config commit.gpgsign false"]
    return "".join(map(repo.run, commands))


@case("")
def push_with_read_only_commands(repo):
    return repo.run("git config commit.gpgsign false && git push 2>&1 | tail -1; git status -sb")


@case("")
def gh_with_clean_text(repo):
    body = "gh pr create --title x --body \"$(cat <<'EOF'\nIt's `fine`\nEOF\n)\""
    return repo.run(body) + repo.run("gh pr list | head") + repo.run("gh release create v1 a.txt")


# Denied when committing

@case(r"uncommitted: a\.txt \(private-terms\.txt line 2\)")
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


@case("file in the command: msg.txt")
def message_in_file(repo):
    repo.write(".gitignore", "msg.txt\n")
    repo.write("msg.txt", TERM)
    return repo.run("git commit -F msg.txt")


@case("separately from git push")
def commit_and_push(repo):
    return repo.run("git commit -m x && git push")


@case("separately from git push")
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


@case(r"commit \w+: file name")
def file_name(repo):
    return repo.push_with("zebra corp.txt", "hello")


@case(r"commit \w+: file name")
def accented_file_name(repo):
    repo.write(LIST, "caf\u00e9\n")
    return repo.push_with("caf\u00e9.txt", "hello")


@case(r"commit \w+: file name")
def renamed_file(repo):
    repo.git("config", "diff.renames", "true")
    repo.git("mv", "a.txt", "zebra-corp.txt")
    repo.commit()
    return repo.run("git push")


@case(r"commit \w+: r\.txt")
def unrelated_first_commit(repo):
    repo.git("config", "log.showRoot", "false")
    repo.git("checkout", "-q", "--orphan", "fresh")
    repo.write("r.txt", TERM)
    repo.commit()
    repo.git("checkout", "-q", "main")
    return repo.run("git push --all")


@case("message")
def message_in_unpushed_commit(repo):
    repo.commit(TERM)
    return repo.run("git -C . push")


@case(r"commit \w+: b\.txt")
def added_then_removed(repo):
    repo.write("b.txt", TERM)
    repo.commit()
    (repo.path / "b.txt").unlink()
    repo.commit()
    return repo.run("git push origin main")


@case(r"commit \w+: s\.txt")
def other_branch(repo):
    repo.git("checkout", "-q", "-b", "side")
    repo.write("s.txt", TERM)
    repo.commit()
    repo.git("checkout", "-q", "main")
    return repo.run("git push --all")


@case(r"commit \w+: d\.txt")
def detached_head(repo):
    repo.git("checkout", "-q", "--detach")
    return repo.push_with("d.txt", TERM)


@case(r"commit \w+: t\.txt")
def commit_only_on_a_tag(repo):
    repo.git("checkout", "-q", "--detach")
    repo.write("t.txt", TERM)
    repo.commit()
    repo.git("tag", "v1")
    repo.git("checkout", "-q", "main")
    return repo.run("git push --tags")


@case(r"commit \w+: a\.txt")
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


@case(r"commit \w+: a\.txt")
def config_changes_diffs(repo):
    repo.git("config", "color.ui", "always")
    repo.git("config", "diff.noprefix", "true")
    repo.git("config", "diff.external", "true")
    return repo.push_with("a.txt", TERM)


@case(r"commit \w+: a\.txt")
def wrapped_over_two_lines(repo):
    return repo.push_with("a.txt", "work for Zebra\n  Corp today\n")


@case(r"commit \w+: a\.txt")
def after_a_carriage_return(repo):
    return repo.push_with("a.txt", b"x\rzebra corp\x0c\n")


@case(r"commit \w+: u\.txt")
def utf16_text(repo):
    return repo.push_with("u.txt", TERM.encode("utf-16"))


@case(r"commit \w+: n\.svg")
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


@case(r"commit \w+: a\.txt")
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


def many(repo, commands):
    """Every command must be denied; return all the reasons."""
    reasons = [(c, repo.run(c)) for c in commands]
    allowed = [c for c, reason in reasons if not reason]
    if allowed:
        raise AssertionError(f"allowed: {allowed}")
    return " | ".join(reason for _, reason in reasons)


@case("the command itself")
def gh_text_in_other_commands(repo):
    return many(repo, [f'gh {c}' for c in (
        f'-R a/b issue create -b "{TERM}"', f'issue -R a/b create -b "{TERM}"', f'pr new -b "{TERM}"',
        f'issue close 3 --comment "{TERM}"', "repo rename zebra-corp", f'label create "{TERM}"',
        f'release create v1 --notes "{TERM}"', f'gist edit 1 -d "{TERM}"',
        f'workflow run x.yml -f name="{TERM}"', f'api repos/a/b/issues -fbody="{TERM}"')])


@case("notes.md")
def gh_sends_a_file(repo):
    repo.write(".gitignore", "notes.md\n")
    repo.write("notes.md", TERM)
    repo.write("docs/notes.md", TERM)
    return many(repo, [
        "gh gist create notes.md", "gh gist create < notes.md", "gh release create v1 *.md --notes hi",
        "gh release upload v1 'notes.md#Notes'", 'gh pr create --title x --body-file "notes.md"',
        "gh pr create -t x -Fnotes.md", "gh pr create -t x --body-file=notes.md",
        "gh api repos/a/b/issues -F body=@notes.md", "cd docs && gh pr create -t x --body-file notes.md"])


@case("copy of the private list")
def gh_sends_the_list(repo):
    return many(repo, ["gh gist create --public .claude/private-terms.txt",
                       "cd .claude && gh gist create private-terms.txt", "gh gist create .claude/*"])


@case("output of another command")
def gh_sends_command_output(repo):
    repo.write("notes.md", "clean")
    return many(repo, ['gh pr create --title x --body "$(cat notes.md)"', "gh pr create -b $(cat notes.md)",
                       "cat notes.md | gh pr create --title x --body-file -"])


@case("message")
def gh_with_an_unpushed_commit(repo):
    repo.commit(TERM)
    return repo.run("gh pr create --fill")


@case("message")
def git_options_before_push(repo):
    repo.commit(TERM)
    return many(repo, ["git -c commit.gpgsign=false push origin main", "git -C . -c commit.gpgsign=false push",
                       "timeout 9 git push", "(git push)", "X=1 /usr/bin/git push --force-with-lease"])


@case("separately from git push")
def changing_commits_then_pushing(repo):
    return many(repo, [f"git {c} && git push origin main" for c in (
        "merge backup/main", "pull backup main", "am w.patch", "cherry-pick ORIG_HEAD", "reset --hard ORIG_HEAD")]
        + ['bash -c "git merge x && git push"'])


@case("message")
def commit_from_another_remote(repo):
    subprocess.run(["git", "init", "-q", "--bare", f"{repo.path}-backup.git"], check=True)
    repo.git("remote", "add", "backup", f"{repo.path}-backup.git")
    repo.commit(TERM)
    repo.git("push", "-q", "backup", "main")
    repo.git("reset", "-q", "--hard", "origin/main")
    assert not repo.run("git push origin main")
    return repo.run("git push origin backup/main:main")


@case("message")
def mirror_with_a_stash(repo):
    repo.write("a.txt", "x")
    repo.git("stash", "push", "-m", TERM)
    return repo.run("git push --mirror")


@case("current file: a.txt")
def split_over_two_commits(repo):
    repo.write("a.txt", "for Zebra\n")
    repo.commit()
    return repo.push_with("a.txt", "for Zebra\nCorp\n")


@case("message")
def message_that_looks_like_a_diff(repo):
    repo.commit(f"x\n\ndiff --git a/x b/x\n{TERM}")
    return repo.run("git push")


@case(r"commit \w+: a\.txt")
def converted_before_diff(repo):
    repo.write(".gitattributes", "a.txt diff=hide\n")
    repo.git("config", "diff.hide.textconv", "true")
    repo.write("a.txt", TERM)
    repo.commit()
    repo.write("a.txt", "clean")
    repo.commit()
    return repo.run("git push")


@case("message")
def author_name(repo):
    repo.git("config", "user.name", TERM)
    repo.commit("x")
    return repo.run("git push")


@case("file name")
def list_copy_named_after_a_term(repo):
    repo.write("private-terms-zebra-corp.txt", "x")
    return repo.run("git add . && git commit -m x")


@case("too large")
def very_large_file(repo):
    repo.write("video.bin", bytes(20_000_001))
    return repo.run("git add . && git commit -m x")


@case("could not be read")
def unbalanced_quotes(repo):
    return repo.run("git push 'origin")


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
    repo.write("a.txt", "Cafe\u0301 d\u2019Or")
    repo.write("b.txt", "cafe d'or")
    repo.write("c.txt", "caf\u00e9 d'or".encode("latin-1"))
    repo.commit()
    reason = repo.run("git push")
    return reason if all(f": {n}.txt" in reason for n in "abc") else "MISSED"


@case("line 1")
def other_spellings(repo):
    repo.write(LIST, "zebra corp  # a client\n12 zebra\\s?street\n")
    texts = ["Zebra%20Corp", "Zebra&nbsp;Corp", "Zebra **Corp**", "zebra\u2011corp", "> Zebra\n> Corp",
             "# Zebra\n# Corp", "zebra_corp", "?q=12+Zebra+Street"]
    for number, text in enumerate(texts):
        repo.write(f"t{number}.txt", text)
    reason = repo.run("git add . && git commit -m x")
    missed = [t for n, t in enumerate(texts) if f": t{n}.txt" not in reason]
    return f"MISSED {len(missed)}" if missed else reason


class GuardTest(unittest.TestCase):
    def test_cases(self):
        with tempfile.TemporaryDirectory() as base, ThreadPoolExecutor(4) as pool:
            jobs = [(f, want, pool.submit(lambda f=f: f(Repo(base, f.__name__)))) for f, want in CASES]
            for function, want, job in jobs:
                with self.subTest(function.__name__):
                    if want:
                        self.assertRegex(job.result(), want)
                    else:
                        self.assertEqual(job.result(), "")

    def test_unreadable_input_is_denied(self):
        for data in (b'{"tool_input": {"command": "git push \xff"}}', b"[]", b""):
            result = subprocess.run([sys.executable, str(HOOK)], input=data, capture_output=True)
            self.assertIn(b'"deny"', result.stdout)

    def test_a_failing_hook_blocks(self):
        settings = json.loads((HOOK.parents[1] / "settings.json").read_text())
        self.assertEqual(settings["hooks"]["PreToolUse"][0]["hooks"][0]["onFailure"], "block")

    def test_long_commands_are_quick(self):
        with tempfile.TemporaryDirectory() as base:
            repo = Repo(base, "long")
            for text in ("git " * 15000, '\\" ' * 30000 + "git", "git commit -F - <<'EOF'\n" + "it's x\n" * 50000 + "EOF"):
                start = time.monotonic()
                repo.run(text)
                self.assertLess(time.monotonic() - start, 5)

    def scan(self, repo):
        return subprocess.run([sys.executable, str(HOOK), "--scan"], capture_output=True, text=True,
                              env={**os.environ, "CLAUDE_PROJECT_DIR": str(repo.path)})

    def test_scan_finds_unpushed_text_and_hides_errors(self):
        with tempfile.TemporaryDirectory() as base:
            repo = Repo(base, "scan")
            repo.commit(TERM)
            self.assertIn("message", self.scan(repo).stdout)
            repo.write(LIST, "(?P<x>a)(?P=zebracorp)")
            result = self.scan(repo)
            self.assertEqual(result.returncode, 1)
            self.assertNotIn("zebracorp", result.stdout + result.stderr)

    def test_scan_finds_published_text(self):
        with tempfile.TemporaryDirectory() as base:
            repo = Repo(base, "scan")
            repo.write("a.txt", TERM)
            repo.commit()
            repo.git("push", "-q", "origin", "main")
            result = self.scan(repo)
            self.assertEqual(result.returncode, 1)
            self.assertIn("current file: a.txt", result.stdout)


if __name__ == "__main__":
    unittest.main()
