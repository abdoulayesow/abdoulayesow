# CLAUDE.md

This repository is Abdoulaye Sow's GitHub profile. `README.md` is shown at github.com/abdoulayesow.

**Goal:** a recruiter or hiring manager for an AI Product Manager role understands in 20 seconds what Abdoulaye builds, and finds nothing that fails when checked.

## Rules

1. **Everything here is public**, including this file, commit messages and git history. Never write client names, street addresses, phone numbers or private project details. Deleting a file later does not remove it from history.
2. **Every claim needs evidence**: code you have read, a public page, or Abdoulaye's confirmation. Documentation and earlier summaries are not enough for status or numbers. Read the latest code on GitHub, because local copies can be months old. If there is no evidence, leave the claim out.
3. **State the real status**: production, MVP, prototype, or documents only. Never imply users, accuracy or uptime that nobody measured.
4. **Link only to repositories with real content.**
5. **Ask before every push**, and show the diff first. Commit and push in separate commands.

## Writing

- Plain words and short sentences. Say what it does, who uses it and what was decided.
- 100 lines at most. No badge walls, stats cards or emoji headings, and at most one diagram.
- The banned words are the `BANNED` list in `scripts/check_profile.py`.

## Tools

| Tool | Use |
| :--- | :--- |
| `python3 scripts/check_profile.py` | Checks length, wording, links, linked repositories and private terms |
| `python3 scripts/test_guard_public.py` | Tests the hook; run it after changing the hook |
| `/review-profile` | Runs the checks and a hostile review, and changes nothing |
| `/update-profile` | Adds or corrects content, with evidence for each claim |
| `profile-critic` agent | Reads the README as a recruiter, a hiring manager and a staff engineer |
| `guard-public.py` hook | Checks Claude's `git commit`, `git push` and `gh` commands, and blocks them if it finds a private term |

The hook reads `.claude/private-terms.txt`, which git ignores. On a new computer, ask Abdoulaye to restore it; pushes are blocked without it. The format and the limits are at the top of the hook file. It does not check images, PDF or Office files, scripts, or commands typed outside Claude Code, so check those by hand.
