# Releasing Bunting

A product release (for example 1.0) is a set of component versions that are certified against the same conformance bundle: one admin version, one Swift SDK version and one Android SDK version. This page is the order of operations across the four repositories. Each repository's own release steps are in its contributor guide, linked below.

## Before you start

- Every component's `main` passes CI, and each SDK passes the conformance bundle you are releasing against.
- Decide the product release number (`X.Y`) and each component's version. Components that haven't changed keep their previous version and appear again in the new row.

## 1. Prepare the release in pull requests

Open one pull request per component that changes version, and one docs pull request that covers them all. The docs pull request lists every code pull request in its description, and each code pull request links the docs pull request, so the **Docs gate** passes on each.

| Repository | In the pull request |
|---|---|
| Bunting-Admin | Set `version` in `package.json`; move the `CHANGELOG.md` entries from **Unreleased** under the new version |
| Bunting-Swift | Move the `CHANGELOG.md` entries from **Unreleased** under the new version; update the `from:` version in `README.md` |
| Bunting-Android | Set `VERSION_NAME` in `gradle.properties`; update every version in `README.md` to match; move the `CHANGELOG.md` entries from **Unreleased** under the new version |
| Bunting-Documentation | Add the release's row to the [Compatibility](../reference/compatibility.md) matrix; add its entry to [Release Notes](../reference/release-notes.md) and remove any "Release candidate" note; add operator steps to [Upgrading](../developers/admin/upgrading.md#version-notes) if the admin needs any; update version numbers in install snippets |

The fact check fails if a component's version isn't in the matrix, or if a snippet names a version that isn't, so the docs pull request has to be ready before the code pull requests can pass.

## 2. Merge

Merge the code pull requests, then the docs pull request straight away. Merging the docs publishes them to `/dev/`; `/latest/` doesn't change until step 4.

## 3. Tag each component

Tag the merge commit in each repository whose version changed. Each repository's guide has the details:

| Repository | Tag | What the tag does | Guide |
|---|---|---|---|
| Bunting-Admin | `vX.Y.Z` | The `Release` workflow checks the tag against `package.json`, runs the production smoke, and publishes the image to GHCR and a GitHub release with the deploy bundle | [CONTRIBUTING.md](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/CONTRIBUTING.md#releasing) |
| Bunting-Swift | `X.Y.Z` | Swift Package Manager resolves versions from tags, so the tag is the release | [CONTRIBUTING.md](https://github.com/BenjaminBriggs/Bunting-Swift/blob/main/CONTRIBUTING.md#releasing) |
| Bunting-Android | `vX.Y.Z` | `release.yml` uploads the libraries to the Central Portal and creates the GitHub release with `bunting-cli`. You then publish the Central deployment and the codegen plugin by hand | [docs/releasing.md](https://github.com/BenjaminBriggs/Bunting-Android/blob/main/docs/releasing.md) |

Wait until every artifact is live (the image on GHCR, the libraries on Maven Central, the plugin on the Gradle Plugin Portal) before the next step, so that nobody follows the new docs to a version they can't download.

## 4. Publish the docs for the release

Tag Bunting-Documentation's `main` with `vX.Y` (for example `v1.0`) and push the tag. The deploy publishes `/X.Y/` and points `/latest/` at it. See [Versions](writing-docs.md#versions).

Before it publishes, the deploy checks that every version in the release's matrix row is tagged in its repository and downloadable: the admin image on GHCR, the Android libraries on Maven Central and the codegen plugin on the Gradle Plugin Portal. If anything is missing, the deploy fails and lists it; once it's published, re-run the failed workflow.

## 5. Check the release

- `/latest/` shows the new version in the version selector, and its install snippets name the new versions.
- A new app can follow the [Swift Quickstart](../getting-started/swift-quickstart.md) and [Android Quickstart](../getting-started/android-quickstart.md) with the published artifacts.
- The next nightly drift check passes.

## Patch releases

A fix to one component (for example Android SDK 1.0.1) follows the same steps for that component alone: its pull request; a docs pull request that adds the version to the release's row in the matrix (the cell becomes `1.0.0, 1.0.1`) and to the release notes; its tag. Then republish that release's docs by tagging `vX.Y.Z` (for example `v1.0.1`): tag `main` if it has no docs for unreleased changes, otherwise branch from the `vX.Y` tag, cherry-pick the docs changes, and tag the branch. See [Versions](writing-docs.md#versions).
