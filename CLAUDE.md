# CLAUDE.md

This repository is the Bunting documentation site (MkDocs Material, versioned with mike, published to GitHub Pages). It is the single source of truth for Bunting's product documentation; the code repositories (Bunting-Admin, Bunting-Swift, Bunting-Android, usually checked out as siblings `../bunting-admin`, `../bunting-sdk-swift`, `../bunting-sdk-android`) keep only front-door READMEs, contributor docs, changelogs and API reference, and link here.

**Read `docs/contributing/writing-docs.md` before changing anything.** It has the ownership table (which page owns which fact), the workflow, versions, and the style rules.

## Rules

- **The code is the truth.** Verify every claim against the code before writing it. When the docs and code disagree, document what the code does; if that is a bug, describe it in a `!!! warning "Known issue"` admonition and tell the user.
- **One home per fact.** Link to the page that owns a fact instead of restating it.
- **Every page is in the `nav`** in `mkdocs.yml` (the strict build fails otherwise).
- **Style:** Title Case H1s and nav titles, sentence-case H2 to H4 headings, one H1 per page, American English, no em dashes, relative `.md` links inside the site, `https://github.com/BenjaminBriggs/<Repo>/blob/main/<path>` for code.
- **Versions** in snippets must match `docs/reference/compatibility.md` (CI checks them).

## Commands

```bash
.venv/bin/mkdocs build --strict
python3 scripts/lint_docs.py
python3 scripts/check_facts.py --docs . --admin ../bunting-admin --swift ../bunting-sdk-swift --android ../bunting-sdk-android
python3 -m unittest discover -s scripts
```

All four must pass before committing. When a check finds a claim that was false, add it to `STALE_PHRASES` in `scripts/docs_rules.py`.
