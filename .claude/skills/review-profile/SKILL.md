---
name: review-profile
description: Review the public profile README without changing it. Use when asked to review, audit or check the profile, or before publishing an update.
---

# Review the profile

1. In one step, run `python3 scripts/check_profile.py` and start the `profile-critic` agent on `README.md`. Give the agent the file only, not your own opinion of it.
2. Check the critic's most serious findings yourself. For private projects, read the code: the critic cannot see it.
3. Report one ranked list: what is wrong, the evidence, and the fix. Separate what you confirmed from what you could not check.
4. If `/update-profile` called this review, return the findings and continue there. Otherwise stop: changes go through `/update-profile` once Abdoulaye agrees.
