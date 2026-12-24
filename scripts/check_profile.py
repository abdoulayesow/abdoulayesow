#!/usr/bin/env python3
"""Check README.md: length, banned wording, links, linked repos and private terms.

Exits 1 if anything fails. A WARN needs a human look, for example a site that
refuses automated requests. Only http(s) links are requested. Standard library only.
"""
import json
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAX_LINES = 100
MIN_REAL_FILES = 3
BANNED = [
    "superpower", "arsenal", "high-agency", "always shipping", "cutting-edge", "seamless",
    "leverage", "spearhead", "orchestrat", "delve", "tapestry", "proven track record",
    "passionate", "guarantee", "air-gapped", "zero-leakage", "100%", "world-class",
]
BOILERPLATE = re.compile(r"(^|/)(\.gitignore|LICENSE|README)(\.\w+)?$", re.I)
REPO = re.compile(r"https://github\.com/(abdoulayesow/[\w.-]+?)(?:\.git)?(?:[/?#].*)?$", re.I)


def fetch(url):
    url = urllib.parse.quote(url, safe=":/?#[]@!$&'()*+,;=%~")
    request = urllib.request.Request(url, headers={"User-Agent": "link-check/1.0"})
    with urllib.request.urlopen(request, timeout=20) as response:
        return response.read()


def check_link(url):
    """Return (level, message). A repository must also hold real files."""
    try:
        fetch(url)
    except urllib.error.HTTPError as error:
        return ("FAIL" if error.code in (404, 410) else "WARN"), f"{url} returned {error.code}"
    except Exception as error:
        return "WARN", f"{url}: {type(error).__name__}"
    repo = REPO.match(url)
    if not repo:
        return "ok", url
    try:
        tree = json.loads(fetch(f"https://api.github.com/repos/{repo[1]}/git/trees/HEAD?recursive=1"))
        real = [f for f in tree["tree"] if f["type"] == "blob" and not BOILERPLATE.search(f["path"])]
        if len(real) < MIN_REAL_FILES:
            return "FAIL", f"{url} has only {len(real)} real files"
        return "ok", url
    except urllib.error.HTTPError as error:
        if error.code == 409:
            return "FAIL", f"{url} is an empty repository"
        return "WARN", f"{url} opens, but its files could not be listed ({error.code})"
    except Exception as error:
        return "WARN", f"{url} opens, but its files could not be listed ({type(error).__name__})"


def find_links(text):
    """Return web addresses and relative paths used in the text."""
    web = {u.rstrip(".,;:!`*") for u in re.findall(r"https?://(?:[^\s()\"'<>]|\([^\s()]*\))+", text)}
    targets = re.findall(r"\]\(([^)\s]+)", text) + re.findall(r"(?:src|href)=[\"']([^\"']+)", text)
    local = {t.split("#")[0] for t in targets if not re.match(r"[a-z]+:|#", t, re.I)}
    return sorted(web), sorted(local - {""})


def main():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    lines = text.splitlines()
    results = [("ok" if len(lines) <= MAX_LINES else "FAIL", f"{len(lines)} lines (limit {MAX_LINES})")]
    for number, line in enumerate(lines, 1):
        results += [("FAIL", f"line {number}: banned wording '{w}'") for w in BANNED
                    if w in re.sub(r"<[^>]*>|https?://\S+", " ", line).lower()]
    urls, paths = find_links(text)
    results += [("ok" if (ROOT / p).exists() else "FAIL", f"file {p}") for p in paths]
    with ThreadPoolExecutor(8) as pool:
        results += pool.map(check_link, urls)
    guard = subprocess.run([sys.executable, str(ROOT / ".claude/hooks/guard-public.py"), "--scan"],
                           capture_output=True, text=True)
    results.append(("FAIL" if guard.returncode else "ok", (guard.stdout or guard.stderr).strip()))
    for level, message in results:
        print(f"{level:4} {message}")
    return 1 if any(level == "FAIL" for level, _ in results) else 0


if __name__ == "__main__":
    sys.exit(main())
