#!/usr/bin/env python3
"""List docs pull requests still open, or closed unmerged, after their code
pull request merged.

Usage:
  pending_docs.py [--grace-days N] [--summary FILE]

The docs gate accepts an open companion docs pull request, and the merge order
(writing-docs.md, "Merge order") is code first, then the docs straight away. A
docs pull request still open N days (default 2) after the code pull request
that links it was merged is drift: the code on main is undocumented. So is
a docs pull request closed without merging after its code merged, unless
another docs pull request the code pull request links has merged. The
nightly drift check runs this over the 50 most recently updated closed pull
requests in each code repository. Exits 1 if it finds any.

GH_TOKEN, if set, raises the GitHub API rate limit.
"""

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from docs_gate import DOCS_PR_RE, DOCS_REPO, NO_DOCS_RE, PLACEHOLDER_REASONS, strip_comments  # noqa: E402

CODE_REPOS = ["BenjaminBriggs/Bunting-Admin", "BenjaminBriggs/Bunting-Swift", "BenjaminBriggs/Bunting-Android"]


def github(path):
    request = urllib.request.Request(
        f"https://api.github.com/{path}",
        headers={"Accept": "application/vnd.github+json", "User-Agent": "bunting-docs-drift"},
    )
    token = os.environ.get("GH_TOKEN")
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def parse_time(value):
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def waived(pr):
    """Whether a code pull request said it needs no docs: the no-docs-needed
    label, or a ticked "No docs needed" with a reason (see docs_gate.decide)."""
    if any(label.get("name") == "no-docs-needed" for label in pr.get("labels") or []):
        return True
    tick = NO_DOCS_RE.search(strip_comments(pr.get("body")))
    return bool(tick) and tick.group(1).strip().lower().strip(" .") not in PLACEHOLDER_REASONS


def pending(fetch=github, now=None, grace=timedelta(days=2)):
    """[(code repo, code PR number, merged at, docs PR number, state)] for
    code pull requests merged more than `grace` ago none of whose linked docs
    pull requests has merged. state is "open", "closed" (closed without
    merging) or "missing" (no such pull request). When several are linked,
    the most actionable is reported: an open one, then a closed one, then a
    missing one."""
    now = now or datetime.now(timezone.utc)
    found, docs_state = [], {}

    def state(number):
        if number not in docs_state:
            try:
                docs = fetch(f"repos/{DOCS_REPO}/pulls/{number}")
                docs_state[number] = "merged" if docs.get("merged_at") else docs.get("state")
            except urllib.error.HTTPError as error:
                if error.code != 404:
                    raise
                docs_state[number] = "missing"
        return docs_state[number]

    for repo in CODE_REPOS:
        for pr in fetch(f"repos/{repo}/pulls?state=closed&sort=updated&direction=desc&per_page=50"):
            if not pr.get("merged_at") or now - parse_time(pr["merged_at"]) < grace:
                continue
            if waived(pr):
                continue  # passed the gate by label or "No docs needed"
            numbers = list(dict.fromkeys(DOCS_PR_RE.findall(strip_comments(pr.get("body")))))
            if not numbers or any(state(n) == "merged" for n in numbers):
                continue
            rank = {"open": 0, "closed": 1, "missing": 2}
            number = min(numbers, key=lambda n: rank.get(state(n), 3))
            found.append((repo, pr["number"], pr["merged_at"][:10], number, state(number)))
    return found


def report(found):
    lines = ["## Docs pull requests not merged after the code merged", ""]
    for repo, number, merged, docs_number, state in found:
        what = {"open": "is still open", "closed": "was closed without merging"}.get(state, "doesn't exist")
        lines.append(f"- {repo}#{number} (merged {merged}) is documented by {DOCS_REPO}#{docs_number}, which {what}.")
    lines += ["", "Merge each open docs pull request. Replace a closed or missing one with a new docs pull request, and add its link to the code pull request's description, so `main` is documented."]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--grace-days", type=float, default=2)
    parser.add_argument("--summary", type=Path, help="write the Markdown report here when anything is pending")
    args = parser.parse_args()
    found = pending(grace=timedelta(days=args.grace_days))
    if not found:
        print("No docs pull requests are waiting on merged code.")
        return 0
    text = report(found)
    print(text)
    if args.summary:
        args.summary.write_text(text + "\n", encoding="utf-8")
    return 1


if __name__ == "__main__":
    sys.exit(main())
