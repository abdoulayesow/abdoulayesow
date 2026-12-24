---
name: update-profile
description: Add or correct content in the public profile README, with evidence for each claim. Use when there is new work to show, a fact has changed, or review findings need fixing.
---

# Update the profile

1. **Find what changed.** Use the request, or list recently updated public repositories with `gh repo list abdoulayesow --visibility public`.
2. **Collect evidence before writing.** For each new claim, open the code or page that proves it. Check status and numbers in the code or with Abdoulaye, not in old summaries.
3. **Ask** about anything only Abdoulaye knows: client counts, business results, and what may be public. Leave out what is not confirmed.
4. **Edit `README.md`** following `CLAUDE.md`. When something goes in, consider what should come out.
5. **Check** with `python3 scripts/check_profile.py`. For more than a small fix, also run `/review-profile`.
6. **Show the diff** and list the evidence for each new claim. Wait for a clear yes before pushing.
