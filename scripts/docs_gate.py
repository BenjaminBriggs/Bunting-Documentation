#!/usr/bin/env python3
"""Docs gate for pull requests in the Bunting code repositories.

A pull request that changes user-facing code must do one of:
  - link a companion pull request in BenjaminBriggs/Bunting-Documentation from
    its description. That pull request must exist, be open or merged, and link
    back to this pull request from its own description;
  - tick "No docs needed" in the pull request template and give a reason; or
  - carry the `no-docs-needed` label (applied by a maintainer).

Which paths count as user-facing is set per repository by the caller
(WATCHED_PATHS, minus IGNORED_PATHS). Bot pull requests are exempt.

Writes docs_ref to GITHUB_OUTPUT for the workflow's fact check: the ref of
the first linked docs pull request that passes the checks above and isn't
merged yet, or main (when none is linked, none passes, or it has merged).

Reads its inputs from the environment (set by .github/workflows/docs-gate.yml):
  PR_BODY, PR_LABELS (JSON list), PR_AUTHOR, PR_URL, BASE_SHA, HEAD_SHA,
  WATCHED_PATHS, IGNORED_PATHS (newline-separated globs; ** matches any depth),
  GH_TOKEN (optional; raises the GitHub API rate limit)
and the repository checkout given as the first argument.
"""

import functools
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request

DOCS_REPO = "BenjaminBriggs/Bunting-Documentation"
DOCS_PR_RE = re.compile(r"github\.com/BenjaminBriggs/Bunting-Documentation/pull/(\d+)", re.IGNORECASE)
PLACEHOLDER_REASONS = {"", "-", "n/a", "na", "none", "tbd", "todo", "..."}
NO_DOCS_RE = re.compile(r"^\s*[-*]\s*\[[xX]\]\s*No docs needed\b:?(.*)$", re.MULTILINE)
EXEMPT_AUTHORS = {"dependabot[bot]", "renovate[bot]", "github-actions[bot]"}
GUIDE = "https://benjaminbriggs.github.io/Bunting-Documentation/latest/contributing/writing-docs/"


def glob_to_regex(glob):
    out, i = "", 0
    while i < len(glob):
        if glob.startswith("**/", i):
            out += "(?:.*/)?"
            i += 3
        elif glob.startswith("**", i):
            out += ".*"
            i += 2
        elif glob[i] == "*":
            out += "[^/]*"
            i += 1
        elif glob[i] == "?":
            out += "[^/]"
            i += 1
        else:
            out += re.escape(glob[i])
            i += 1
    return re.compile(f"^{out}$")


def patterns(value):
    return [glob_to_regex(line.strip()) for line in (value or "").splitlines() if line.strip() and not line.strip().startswith("#")]


def matches(path, regexes):
    return any(r.match(path) for r in regexes)


def strip_comments(text):
    return re.sub(r"<!--.*?-->", "", text or "", flags=re.DOTALL)


def changed_files(repo, base, head):
    out = subprocess.run(
        # --no-renames: a file moved out of a watched path still counts.
        ["git", "-C", repo, "diff", "--name-only", "--no-renames", f"{base}...{head}"],
        check=True, capture_output=True, text=True,
    ).stdout
    return [line for line in out.splitlines() if line]


def fetch_docs_pr(number):
    """Return the docs pull request as a dict, or None if it doesn't exist."""
    request = urllib.request.Request(
        f"https://api.github.com/repos/{DOCS_REPO}/pulls/{number}",
        headers={"Accept": "application/vnd.github+json", "User-Agent": "bunting-docs-gate"},
    )
    token = os.environ.get("GH_TOKEN")
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise


def links_back(docs_body, pr_url):
    """Whether the docs pull request's description links this pull request
    by its full URL, the only form Docs CI reads (ci.yml, "Find companion
    code pull requests")."""
    if not pr_url:
        return True
    m = re.match(r"https://github\.com/([^/]+/[^/]+)/pull/(\d+)", pr_url)
    if not m:
        return False
    # N not followed by another digit, so pull/12 doesn't count as pull/1.
    pattern = rf"github\.com/{re.escape(m.group(1))}/pull/{m.group(2)}(?!\d)"
    # Docs CI ignores links inside HTML comments, so they don't count here either.
    return re.search(pattern, strip_comments(docs_body), re.IGNORECASE) is not None


def docs_pr_problem(number, pr, pr_url):
    """Why a linked docs pull request can't cover this change, or None."""
    if pr is None:
        return f"{DOCS_REPO}#{number} doesn't exist. Link the docs pull request for this change."
    if pr.get("state") == "closed" and not pr.get("merged_at"):
        return f"{DOCS_REPO}#{number} was closed without merging. Link an open or merged docs pull request."
    if not links_back(pr.get("body"), pr_url):
        return (
            f"{DOCS_REPO}#{number} doesn't link back to this pull request. Add the full URL {pr_url} to its description "
            "(Docs CI checks the docs against the code pull requests it links), then re-run this check."
        )
    return None


def first_live_link(body, pr_url, fetch_pr):
    """(number, pull request, problems) for the first docs pull request linked
    outside HTML comments that passes docs_pr_problem, or (None, None,
    problems). Links are fetched in order and only until one passes; a link
    GitHub can't be asked about counts as a problem for that link only."""
    problems = []
    for number in dict.fromkeys(DOCS_PR_RE.findall(strip_comments(body))):
        try:
            pr = fetch_pr(number)
        except (urllib.error.URLError, OSError) as error:
            problems.append(f"Couldn't read {DOCS_REPO}#{number} from GitHub ({error}). Re-run this check.")
            continue
        problem = docs_pr_problem(number, pr, pr_url)
        if problem is None:
            return number, pr, problems
        problems.append(problem)
    return None, None, problems


def decide(body, labels, author, files, watched, ignored, pr_url="", fetch_pr=fetch_docs_pr):
    """Return (passed, message). Any one of these passes: the
    no-docs-needed label; a linked docs pull request that exists, isn't
    closed unmerged and links back (when several are linked, any one will
    do); or a ticked "No docs needed" with a reason."""
    if author in EXEMPT_AUTHORS:
        return True, f"Pull request by {author}: exempt from the docs gate."
    user_facing = [f for f in files if matches(f, watched) and not matches(f, ignored)]
    if not user_facing:
        return True, "No user-facing paths changed; no docs needed."
    listed = "\n".join(f"- `{f}`" for f in user_facing[:20])
    if len(user_facing) > 20:
        listed += f"\n- ...and {len(user_facing) - 20} more"
    visible = strip_comments(body)

    if "no-docs-needed" in labels:
        return True, f"Labeled `no-docs-needed`. User-facing files changed:\n\n{listed}"
    number, pr, problems = first_live_link(body, pr_url, fetch_pr)
    if number is not None:
        state = "merged" if pr.get("merged_at") else pr.get("state")
        return True, f"Docs: {DOCS_REPO}#{number} ({state}) covers these changes:\n\n{listed}"
    tick = NO_DOCS_RE.search(visible)
    if tick:
        reason = tick.group(1).strip()
        if reason.lower().strip(" .") in PLACEHOLDER_REASONS:
            return False, f"\"No docs needed\" is ticked but gives no reason. Say why after the colon, e.g. \"No docs needed: internal refactor, no behavior change\".\n\n{listed}"
        return True, f"\"No docs needed\": {reason}\n\nUser-facing files changed:\n\n{listed}"
    if problems:
        return False, "\n".join(problems) + f"\n\n{listed}"
    return False, (
        "This pull request changes user-facing code but doesn't say how the docs were updated.\n\n"
        f"{listed}\n\n"
        "Do one of:\n"
        f"- open a pull request in {DOCS_REPO}, link it in this description, and link this pull request from it, or\n"
        "- tick **No docs needed** in the description and say why, or\n"
        "- ask a maintainer to add the `no-docs-needed` label.\n\n"
        f"What needs documenting, and where: {GUIDE}"
    )


def companion_ref(body, pr_url="", fetch_pr=fetch_docs_pr):
    """Where the fact check reads the docs from: the first linked docs pull
    request that passes (the one decide names), unless it has merged, in
    which case main has it and anything merged since; otherwise main."""
    number, pr, _ = first_live_link(body, pr_url, fetch_pr)
    if number is None or pr.get("merged_at"):
        return "main"
    return f"refs/pull/{number}/head"


def fetch_once(fetch_pr):
    """fetch_pr with every result remembered, failures included, so decide
    and companion_ref see the same answer for each docs pull request."""
    @functools.lru_cache(maxsize=None)
    def attempt(number):
        try:
            return True, fetch_pr(number)
        except (urllib.error.URLError, OSError) as error:
            return False, error

    def fetch(number):
        ok, value = attempt(number)
        if not ok:
            raise value
        return value
    return fetch


def summary(text):
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(text + "\n")
    print(text)


def main(argv):
    repo = argv[1] if len(argv) > 1 else "."
    output = os.environ.get("GITHUB_OUTPUT")
    body, pr_url = os.environ.get("PR_BODY", ""), os.environ.get("PR_URL", "")
    fetch = fetch_once(fetch_docs_pr)
    files = changed_files(repo, os.environ["BASE_SHA"], os.environ["HEAD_SHA"])
    passed, message = decide(
        body,
        json.loads(os.environ.get("PR_LABELS") or "[]"),
        os.environ.get("PR_AUTHOR", ""),
        files,
        patterns(os.environ.get("WATCHED_PATHS")),
        patterns(os.environ.get("IGNORED_PATHS")),
        pr_url,
        fetch,
    )
    if output:
        with open(output, "a", encoding="utf-8") as fh:
            fh.write(f"docs_ref={companion_ref(body, pr_url, fetch)}\n")
    summary(("## Docs gate: passed\n\n" if passed else "## Docs gate: failed\n\n") + message)
    if not passed:
        print("::error title=Docs gate::" + message.splitlines()[0])
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
