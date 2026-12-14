# Bunting Documentation

The documentation site for [Bunting](https://benjaminbriggs.github.io/Bunting-Documentation/), a self-hosted feature flag and rollout system for Apple and Android apps. It is the single source of truth for Bunting's product documentation: concepts, the dashboard, both SDKs, operating the admin, configuration, the Admin API and the wire contract.

Published at <https://benjaminbriggs.github.io/Bunting-Documentation/> with GitHub Pages.

## Contributing

Read [Writing Docs](docs/contributing/writing-docs.md) first: where documentation lives, which page to update for a code change, the docs workflow, versions, and style.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/mkdocs serve                       # http://127.0.0.1:8000
.venv/bin/mkdocs build --strict              # what CI runs
python3 scripts/lint_docs.py                 # house style
python3 scripts/check_facts.py --docs . \
  --admin ../bunting-admin --swift ../bunting-sdk-swift --android ../bunting-sdk-android
```

## Automation

| Workflow | When | What it does |
|---|---|---|
| `ci.yml` | Pull requests and pushes to `main` | Strict build, style lint, and a fact check against the code pull requests linked in the description (or each repository's `main`). A pull request fails only on problems it adds; problems `main` already has are listed as known |
| `drift.yml` | Nightly | Builds the site, fact-checks it against every repository's `main`, checks its external links, and lists docs pull requests still open two days after their code pull request merged, or closed without merging (`scripts/pending_docs.py`); opens or refreshes a `docs-drift` issue on any failure and closes it after a clean run |
| `deploy.yml` | Pushes to `main`, tags `vX.Y` | Deploys `/dev/` from `main`, or `/X.Y/` (and `/latest/`) from a release tag, with [mike](https://github.com/jimporter/mike) on the `gh-pages` branch. A release tag deploys only once every component version in the release's matrix row is tagged and published (`scripts/check_release.py`) |
| `docs-gate.yml` | Called by the code repositories' pull requests | Requires a linked docs pull request that links back (or a reasoned "No docs needed", or the `no-docs-needed` label) for user-facing changes, and fact-checks the docs against the pull request's code |

Dependabot keeps the pinned toolchain in `requirements.txt` and the workflow actions current.

The checks live in `scripts/`; their rules (stale claims, placeholders, spellings, proper nouns, defaults to compare with the code) are in `scripts/docs_rules.py`.

## Repository settings

The automation relies on these settings, which live outside the files:

| Repository | Setting |
|---|---|
| Bunting-Documentation | **Visibility**: public. The code repositories' gates call its reusable workflow and check out its scripts without a token. |
| Bunting-Documentation | **Pages** source: GitHub Actions. |
| Bunting-Documentation | **Environments → `github-pages`**: deployments allowed from `main` and from tags matching `v*`, so release tags can publish. |
| Bunting-Documentation | **Branch protection on `main`**: require pull requests and the **Build and check** status check (Docs CI). |
| Bunting-Admin, Bunting-Swift, Bunting-Android | **Branch protection on `main`**: require pull requests and the **docs / Docs gate** status check (the caller's job `docs`, then the reusable workflow's job), so a direct push can't skip it. |
| Bunting-Admin, Bunting-Swift, Bunting-Android | **Actions → General → Actions permissions** allows reusable workflows from `BenjaminBriggs/Bunting-Documentation` (the default, "Allow all actions and reusable workflows", does). |
| Bunting-Admin, Bunting-Swift, Bunting-Android | A `no-docs-needed` label, which only maintainers apply. |
| Bunting-Admin, Bunting-Swift, Bunting-Android | **Private vulnerability reporting** enabled (Settings → Code security), which each `SECURITY.md` relies on. |

## Related repositories

- [Bunting-Admin](https://github.com/BenjaminBriggs/Bunting-Admin): the web admin for authoring, signing and publishing flag configs
- [Bunting-Swift](https://github.com/BenjaminBriggs/Bunting-Swift): the Swift SDK for Apple platforms
- [Bunting-Android](https://github.com/BenjaminBriggs/Bunting-Android): the Kotlin SDK for Android
