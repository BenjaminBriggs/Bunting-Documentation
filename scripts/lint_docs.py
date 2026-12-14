#!/usr/bin/env python3
"""House-style lint for the documentation site (docs/**/*.md).

Checks every page for:
  - em dashes (the site uses commas, colons, parentheses or full stops),
  - exactly one H1, at the top of the page,
  - heading case: H1s (and nav titles in mkdocs.yml) in Title Case, H2 to H4
    in sentence case,
  - stub markers and unresolved TODO/TBD,
  - British spellings (the site is in American English),
  - stale claims and placeholders listed in docs_rules.py.

Spelling, stale-phrase and TODO checks skip fenced code blocks and inline code;
the em-dash check covers everything. Exit status is 1 when anything is found.

Usage: python3 scripts/lint_docs.py [DOCS_DIR]
"""

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import docs_rules as rules  # noqa: E402

FENCE_RE = re.compile(r"^\s*(```|~~~)")
INLINE_CODE_RE = re.compile(r"`[^`]*`")
URL_RE = re.compile(r"\]\([^)]*\)|<https?://[^>]*>|https?://\S+")


def prose_lines(text):
    """Yield (line_number, line, is_code) for a Markdown document."""
    in_fence = False
    for number, line in enumerate(text.splitlines(), start=1):
        if FENCE_RE.match(line):
            in_fence = not in_fence
            yield number, line, True
            continue
        yield number, line, in_fence


def strip_code_and_urls(line):
    return URL_RE.sub("", INLINE_CODE_RE.sub("", line))


WORD_RE = re.compile(r"[A-Za-z][\w'@.&-]*")
QUOTED_RE = re.compile(r"\"[^\"]*\"|“[^”]*”|\([^)]*\.[^)]*\)")


def heading_words(text):
    """Words of a heading, minus code, quotes and parenthesized file names,
    each with whether it starts a clause (first word, or after a colon)."""
    text = QUOTED_RE.sub(" ", strip_code_and_urls(text))
    out, starts = [], True
    for chunk in re.split(r"(:\s)", text):
        if chunk.startswith(":"):
            starts = True
            continue
        for word in WORD_RE.findall(chunk):
            out.append((word.rstrip(".&-"), starts))
            starts = False
    return out


def is_name(word):
    """Acronyms, CamelCase names, file names and versions keep their case."""
    return (
        any(c.isdigit() for c in word)
        or any(c in word for c in "._@/")
        or (len(word) > 1 and any(c.isupper() for c in word[1:]))
        or len(word) == 1
    )


def title_case_problem(text):
    words = heading_words(text)
    for index, (word, starts) in enumerate(words):
        last = index == len(words) - 1
        if not word or is_name(word) or word[0].isupper():
            continue
        if word.lower() in rules.TITLE_SMALL_WORDS and not starts and not last:
            continue
        return f'"{word}" should be capitalized (H1s and nav titles are in Title Case)'
    return None


def sentence_case_problem(text):
    phrase = strip_code_and_urls(text)
    allowed = {w for noun in rules.PROPER_NOUNS if noun in phrase for w in noun.split()}
    for word, starts in heading_words(text):
        if starts or not word or not word[0].isupper() or is_name(word) or word in allowed:
            continue
        return (
            f'"{word}" should be lowercase (H2 to H4 headings are in sentence case; '
            "add proper nouns to docs_rules.PROPER_NOUNS)"
        )
    return None


def lint_nav(mkdocs_yml):
    """Nav titles in mkdocs.yml are in Title Case."""
    problems = []
    in_nav = False
    for number, line in enumerate(mkdocs_yml.read_text(encoding="utf-8").splitlines(), start=1):
        if re.match(r"^nav:", line):
            in_nav = True
            continue
        if in_nav and re.match(r"^\S", line):
            break
        m = re.match(r"^\s*-\s+([^:]+):", line) if in_nav else None
        if m:
            problem = title_case_problem(m.group(1))
            if problem:
                problems.append((mkdocs_yml.name, number, f"nav title {problem}"))
    return problems


def lint_file(path, rel):
    problems = []
    text = path.read_text(encoding="utf-8")

    h1s = []
    first_content = None
    for number, line, is_code in prose_lines(text):
        if "—" in line:
            problems.append((rel, number, "em dash: use a comma, colon, parentheses or a full stop"))
        if is_code:
            continue
        if first_content is None and line.strip():
            first_content = (number, line)
        if re.match(r"^# \S", line):
            h1s.append(number)
        heading = re.match(r"^(#{1,4})\s+(.+?)\s*#*\s*$", line)
        if heading:
            check = title_case_problem if len(heading.group(1)) == 1 else sentence_case_problem
            problem = check(heading.group(2))
            if problem:
                problems.append((rel, number, problem))
        prose = strip_code_and_urls(line)
        for pattern, reason in rules.UNFINISHED:
            if re.search(pattern, prose, re.IGNORECASE if pattern.islower() else 0):
                problems.append((rel, number, reason))
        for pattern, suggestion in rules.BRITISH_SPELLINGS:
            match = re.search(pattern, prose, re.IGNORECASE)
            if match:
                problems.append((rel, number, f'British spelling "{match.group(0)}": use "{suggestion}"'))
        for pattern, reason in rules.STALE_PHRASES:
            if re.search(pattern, prose, re.IGNORECASE):
                problems.append((rel, number, f"stale claim: {reason}"))
        for pattern in rules.PLACEHOLDERS:
            if re.search(pattern, line, re.IGNORECASE):
                problems.append((rel, number, f"placeholder text matching {pattern}"))

    if len(h1s) != 1:
        problems.append((rel, h1s[1] if len(h1s) > 1 else 1, f"expected exactly one H1, found {len(h1s)}"))
    elif first_content and not first_content[1].startswith("# "):
        problems.append((rel, first_content[0], "the H1 must be the first line of content"))
    return problems


def main(argv):
    docs_dir = Path(argv[1] if len(argv) > 1 else "docs")
    problems = []
    for path in sorted(docs_dir.rglob("*.md")):
        problems.extend(lint_file(path, path.relative_to(docs_dir.parent)))
    mkdocs_yml = docs_dir.parent / "mkdocs.yml"
    if mkdocs_yml.exists():
        problems.extend(lint_nav(mkdocs_yml))
    for rel, number, message in problems:
        print(f"{rel}:{number}: {message}")
    if problems:
        print(f"\n{len(problems)} problem(s). Style rules: docs/contributing/writing-docs.md")
        return 1
    print(f"lint_docs: {sum(1 for _ in docs_dir.rglob('*.md'))} pages clean")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
