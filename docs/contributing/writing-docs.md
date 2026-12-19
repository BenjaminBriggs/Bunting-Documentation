# Writing Docs

This site is the single source of truth for Bunting's product documentation. This page explains where each kind of documentation lives, which page to update when you change the code, how docs changes travel with code changes, and the checks that keep the two in step.

## Where documentation lives

Every fact has one home. Other places link to it instead of restating it, because a restated fact drifts the first time only one copy is updated.

| Content | Home |
|---|---|
| Concepts, dashboard guides, SDK guides, operating the admin, configuration, the Admin API, the wire contract, compatibility, troubleshooting | This site ([Bunting-Documentation](https://github.com/BenjaminBriggs/Bunting-Documentation)) |
| What a repository is, how to install it, links to this site | That repository's `README.md` |
| Building, testing and releasing a repository | That repository's `CONTRIBUTING.md` and `docs/` |
| What changed in each version of a component | That repository's `CHANGELOG.md` |
| What changed in each product release, and admin upgrade steps | [Release Notes](../reference/release-notes.md) and [Upgrading](../developers/admin/upgrading.md) on this site |
| Symbol-level API reference | DocC in Bunting-Swift (`Sources/Bunting/Bunting.docc`), KDoc in the Android sources |
| Instructions for coding agents | `CLAUDE.md` in each repository |

Code repositories link to this site with absolute URLs under `/latest/`, for example `https://benjaminbriggs.github.io/Bunting-Documentation/latest/reference/config-artifact/#bucketing`. They never use relative links that leave the repository.

## Which page to update

When a change is visible to someone using or running Bunting, update the page that owns it in the same piece of work.

| When you change | Update |
|---|---|
| An environment variable the admin reads | [Configuration Reference](../developers/admin/configuration.md) |
| An admin API route, its request, response or errors | [Admin API](../reference/admin-api.md) |
| What the dashboard shows or does | The matching page under [Using the Dashboard](../dashboard/index.md) |
| Sign-in, roles or the access list | [Authentication & Access Control](../developers/admin/authentication.md) |
| Signing keys or their protection | [Signing Keys & Security Operations](../developers/admin/key-management.md) |
| The image, deploy bundle, migrations or boot checks | [Production Deployment](../developers/admin/production-deployment.md), plus a version note in [Upgrading](../developers/admin/upgrading.md) when operators must act |
| The config artifact, decoding, evaluation or bucketing | [Config Artifact](../reference/config-artifact.md), following [Changing the Wire Contract](changing-the-contract.md) |
| The config fingerprint | [Config Fingerprint](../reference/config-fingerprint.md) |
| The browser document a server sends browsers | [Browser Document](../reference/browser-document.md), following [Changing the Wire Contract](changing-the-contract.md) |
| The Swift SDK's public API or plugins | [Swift SDK](../developers/swift/installation.md) pages and the [Swift Quickstart](../getting-started/swift-quickstart.md) |
| The Android SDK's public API or Gradle plugin | [Android SDK](../developers/android/installation.md) pages and the [Android Quickstart](../getting-started/android-quickstart.md) |
| A version, minimum platform or conformance bundle | [Compatibility](../reference/compatibility.md) |
| An error message or failure mode | [Troubleshooting](../reference/troubleshooting.md) |
| How the repositories are laid out | [Codebase Overview](codebase-overview.md) |

## The docs workflow

1. **Open a companion docs pull request.** When a code pull request changes user-facing behavior, open a pull request in Bunting-Documentation as well. Put the docs pull request's URL in the code pull request's description (the template has a **Docs** section), and the code pull request's URL in the docs pull request's description.
2. **Let the checks compare them.**
    - In the code repository, the **Docs gate** check fails when user-facing paths change without one of: a linked docs pull request that exists, isn't closed unmerged, and links back to the code pull request by its full URL; a ticked **No docs needed** with a reason; or the `no-docs-needed` label, which only maintainers can apply. It then fact-checks the docs against the code in the pull request, reading them from the first linked docs pull request that passes, or from `main` if there is none or it has merged. Only problems the pull request introduces fail the check; problems that already fail on the base branch are listed but don't block it. The checking scripts always come from this repository's `main`, so a docs pull request can't change the rules it is checked by. If you add the link back after the check ran, re-run the check; without write access to the code repository, edit the code pull request's description instead (any edit runs the check again).
    - In this repository, **Docs CI** builds the site, lints it, and fact-checks it against the linked code pull requests (or each repository's `main`).
3. **Merge the code first, then the docs straight away.** Merging the docs pull request publishes it to `/dev/` (see [Versions](#versions)). Until the docs merge, the nightly drift check reports the gap; other pull requests in the code repository aren't blocked by it.
4. **The nightly drift check catches the rest.** Every night the site is built and fact-checked against every repository's `main`, its external links are checked, and any docs pull request still open two days after its code pull request merged, or closed without merging, is listed. Any failure opens an issue labeled `docs-drift`, and the issue closes itself once a run is clean again.

Tick **No docs needed** (and say why) only when nobody using or running Bunting could notice the change: refactors, tests, CI, internal tooling, or performance work that changes no behavior. A new default, log line operators rely on, or error message does need docs.

## Versions

The site is versioned, so readers see the docs for the release they run:

| Path | Contents |
|---|---|
| `/latest/` | The newest product release. Links from code repositories use this. |
| `/X.Y/` | Each product release (for example `/1.0/`). |
| `/dev/` | `main`: changes merged since the last release. Until the first release, `/latest/` shows `dev`. |

Pushing to `main` deploys `/dev/`. A release's docs are published as one step of [Releasing Bunting](releasing.md):

1. Make sure [Compatibility](../reference/compatibility.md) has the release's row and [Release Notes](../reference/release-notes.md) has its entry.
2. After every component of the release is tagged, tag this repository `vX.Y` (for example `v1.0`) and push the tag. The deploy publishes `/X.Y/` and makes it `/latest/`.
3. To fix an older release's docs, branch from its tag, fix, and push a tag `vX.Y.Z`. That republishes `/X.Y/` without moving `/latest/`.

Code repositories link to `/latest/`. The checks accept a `/latest/` link when the page and anchor exist in the newest release or in the docs being checked (`main`, or the linked docs pull request), so a code pull request can link a page that its docs pull request adds; the link goes live at the next release. Don't link `/dev/` from a code repository.

Paths without a version (links from before the site was versioned) redirect to the same page under `/latest/`.

## Automated checks

Run them locally before you push:

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/mkdocs build --strict              # broken links and anchors, pages missing from the nav
python3 scripts/lint_docs.py                 # house style
python3 scripts/check_facts.py --docs . \
  --admin ../bunting-admin --swift ../bunting-sdk-swift --android ../bunting-sdk-android
python3 -m unittest discover -s scripts      # the checks' own tests
```

| Check | What fails it | Fix |
|---|---|---|
| Strict build | A broken link or anchor, or a page that isn't in `mkdocs.yml`'s `nav` | Fix the link, or add the page to the nav |
| `lint_docs.py` | An em dash, a British spelling, a stub page, a `TODO` or `TBD` marker, a page without exactly one H1 at the top, a heading in the wrong case (see [Style](#style)), or a phrase listed in `scripts/docs_rules.py` | Reword. Add a proper noun the heading rule doesn't know to `PROPER_NOUNS` in `scripts/docs_rules.py` |
| `check_facts.py` `admin-env` | A variable the admin or its deploy bundle reads that [Configuration Reference](../developers/admin/configuration.md) doesn't list, or a listed variable nothing reads; a literal fallback (`env.X ?? 'value'`, either value of `env.X ?? (cond ? 'a' : 'b')`, or `${X:-value}` in the bundle's compose file) that the Default column doesn't show; or a variable the bundle requires (`${X:?...}`) that isn't marked Required | Add, remove or correct its row. Variables read by a library go in `EXTERNAL_ENV` in `scripts/docs_rules.py` |
| `check_facts.py` `admin-authz` | A route handler that calls `requireAdmin` (directly or through a helper in its file) whose [Admin API](../reference/admin-api.md) section doesn't start with **Admin only**, or that the admin-only table under [Authorization](../reference/admin-api.md#authorization) doesn't list; or the reverse | Mark or unmark the section, and update the table |
| `check_facts.py` `admin-public` | An `/api` prefix the middleware serves without sign-in that the first sentence of [Authentication](../reference/admin-api.md#authentication) doesn't name, or the reverse | Update the sentence |
| `check_facts.py` `admin-api` | A route handler without a `### METHOD /api/path` heading in [Admin API](../reference/admin-api.md), or a heading without a handler | Add or remove the heading |
| `check_facts.py` `admin-version` | The admin's `package.json` version isn't in the [Compatibility](../reference/compatibility.md) release matrix | Add the release row, or fix the version |
| `check_facts.py` `bundle` | A repository's conformance bundle isn't in the [Compatibility](../reference/compatibility.md) release matrix; nightly, the repositories disagree | Update the matrix, or finish vendoring the bundle |
| `check_facts.py` `android`, `swift` | Coordinates, plugin id or versions that differ from the build files or the release matrix | Update the snippet or the matrix |
| `check_facts.py` `platforms` | A list of minimum Apple platforms, or a `minSdk`, that differs from `Package.swift` or the Android build; or [Compatibility](../reference/compatibility.md) not listing them | Update the text, or the build file if the docs are right |
| `check_facts.py` `defaults` | A line about a default listed in `CODE_DEFAULTS` in `scripts/docs_rules.py` (minimum fetch interval, hard TTL, publish rate limit) that states a different value, in any unit the rule knows (for example `21600`, "6 hours"); code sources that disagree with each other; or no page stating it | Update the value. When you reword the sentence, keep the keywords `CODE_DEFAULTS` looks for. Better: link to the page that owns the default |
| `check_facts.py` `symbols` | A Swift or Kotlin snippet calling a method, or reading a property, that isn't public on `Bunting` or `BuntingClient` (also `Bunting.shared.<property>` and `Bunting.instance.<property>` in inline code, the Swift status-properties table, and the list of `BuntingState` fields); creating an SDK type (or calling a Compose screen) that isn't public, or with argument labels or parameter names no public initializer has; a `Bunting...` type that doesn't exist; an events delegate or listener method the SDK doesn't define; or a `buntingCodegen { }` property (or Property table row) the Gradle extension doesn't have | Fix the snippet, or document the renamed API |
| `check_facts.py` `strings` | A mention of a string defined in code, listed in `CODE_STRINGS` in `scripts/docs_rules.py` (the signature header, the bootstrap and seed file names, the `fetch-config` verb, the `fetchBuntingConfig` task, the codegen package, the log subsystem), that differs from the code; a quoted `Cache-Control` value the admin never sets; or a security headers table on [Production Deployment](../developers/admin/production-deployment.md#security-headers) that differs from `next.config.js` | Fix the text |
| `check_facts.py` `messages` | A log or error message quoted in backticks (three or more words, starting with a capital), or an `"error"` in an Admin API response, that isn't in the code | Quote the message exactly. If another program prints it, add it to `EXTERNAL_MESSAGES` in `scripts/docs_rules.py` with its source |
| `check_facts.py` `bootstrap` | A key in an installation page's bootstrap table that the SDK doesn't decode, or the reverse | Update the table |
| `check_facts.py` `github-links` | A `github.com/BenjaminBriggs/<Repo>/blob/main/...` link to a file that doesn't exist | Point it at the file's new path, or drop it |
| `check_facts.py` `links`, `text` | In a code repository: a relative link that leaves it or points at nothing, a site link without a version, to `/dev/`, or to a missing page or anchor, a placeholder URL, or a phrase listed in `scripts/docs_rules.py` (also checked in source comments). `/X.Y/` links must resolve on that release's tag; `/latest/` links on the newest release or on the docs being checked | Fix the link or text |
| Drift: external links | A link to another site that no longer resolves (nightly only) | Update or remove the link |
| Drift: `pending_docs.py` | A docs pull request still open two days after the code pull request that links it merged, or closed without merging (nightly only) | Merge the docs pull request. To replace one, link the new docs pull request from the code pull request's description too |
| `check_release.py` (deploying a `vX.Y` tag) | A component version in the release's [Compatibility](../reference/compatibility.md) matrix row that isn't tagged in its repository, or isn't downloadable yet (the admin image on GHCR, the Android libraries on Maven Central, the codegen plugin on the Gradle Plugin Portal) | Finish releasing the component, then re-run the deploy |

When you find a documented claim that was false, add it to `STALE_PHRASES` in `scripts/docs_rules.py` with the reason, so it can't come back.

## Style

- **Write for the reader's task.** Lead with what to do, then why. Use "you", present tense, and short, specific sentences.
- **Document what the code does today**, verified in the code. If behavior is a known bug, describe it and the workaround in a `!!! warning "Known issue"` admonition rather than describing the intended behavior.
- **Headings.** Each page has exactly one H1, at the top. H1s and nav titles are in Title Case, with `&` rather than "and" ("Signing Keys & Security Operations"). H2 to H4 headings are in sentence case ("Rotate a signing key"): capitalize only the first word, the first word after a colon, and proper nouns. Code in headings keeps its own case. Changing a heading's case doesn't change its anchor.
- **American English** ("behavior", "color", "initialize").
- **No em dashes.** Use commas, colons, parentheses or full stops.
- **Code** goes in fenced blocks with a language tag. Show Swift and Kotlin code side by side in content tabs (`=== "Swift"`, `=== "Kotlin"`). Steps that differ by repository rather than language use `=== "Android"`.
- **Admonitions** (`!!! note`, `!!! warning`, `!!! tip`) for asides the reader must not miss; don't stack them.
- **Links** within the site are relative links to the `.md` file, with an anchor where useful. Links to code use `https://github.com/BenjaminBriggs/<Repo>/blob/main/<path>`. Never placeholder URLs.
- **Versions in snippets** match the [Compatibility](../reference/compatibility.md) matrix; CI checks them.

## Reviewing a docs pull request

- Each changed claim is checked against the code (the linked code pull request, or `main`).
- Facts are linked, not restated, when another page owns them.
- New pages are in the nav, and the [Which page to update](#which-page-to-update) table still covers the change.
- Version changes update [Compatibility](../reference/compatibility.md) and [Release Notes](../reference/release-notes.md).
