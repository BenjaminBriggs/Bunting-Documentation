# Changing the Wire Contract

The wire contract is everything the admin and the SDKs must agree on byte for byte: the [config artifact](../reference/config-artifact.md) format and its decoding rules, condition and variant evaluation, bucketing, the [config fingerprint](../reference/config-fingerprint.md), the detached signature, the shared bootstrap rules, and the [browser document](../reference/browser-document.md) a server sends browsers. It is pinned by the conformance bundle the admin generates, and every SDK fails its tests if it disagrees with that bundle.

Any change to the contract, however small, follows the steps on this page, in this order. Skipping one leaves an SDK certified against a bundle that no longer describes what the admin publishes.

## Additive or breaking

Decide first which kind of change you are making, because it decides whether `schema_version` changes.

**Additive changes** keep `schema_version` at its current value. They are changes that an SDK without them already handles under the [tolerant decoding rules](../reference/config-artifact.md#tolerance):

- a new optional key anywhere (older SDKs ignore it);
- a new flag type (older SDKs skip the flag);
- a new variant type (older SDKs keep a placeholder that never matches);
- a new condition type or operator (older SDKs treat the condition as never matching).

Additive does not mean invisible. Apps on older SDKs lose the new entries, so record the effect on the [Compatibility](../reference/compatibility.md#compatibility-rules) page.

**Breaking changes** bump `schema_version`. They are changes that an existing SDK would misread rather than skip: changing the meaning or encoding of an existing field, changing a header field, or removing something decoders require. Every current decoder accepts exactly one `schema_version` and rejects any other, keeping its cached config, so an admin that publishes a new `schema_version` stops updating every app on an older SDK. Ship SDKs that accept the new version first.

**Changes to existing semantics**, such as how an operator compares values or how a bucket is computed, don't change the format, so older SDKs keep reading new artifacts. But devices on different SDK versions then resolve the same artifact differently, and bucketing changes move users between groups. Treat these as contract changes: they need a new bundle, a note on the compatibility page and a deliberate decision about `schema_version`.

**Fingerprint layout changes** (bit widths, packing, CRC) bump the fingerprint `fmt`, which is independent of `schema_version`. A change to which paths a variant contributes is an artifact contract change too, because encoder and decoder both enumerate paths from the artifact.

**Browser document changes** follow the same split, with the document's `format` in place of `schema_version`; see [Browser Document](../reference/browser-document.md#compatibility).

## Server sets

The bundle's `manifest.json` lists two kinds of vector set:

- **`sets`** are for every SDK. The Swift and Android runners each check that `sets` lists exactly the sets they run. One of them, `empty_fields`, pins the rule that an [empty context value counts as missing](../reference/config-artifact.md#conditions).
- **`server_sets`** are only for SDKs that evaluate on a server and send the results to browsers: `absent_fields` pins the [missing context value rule](../reference/config-artifact.md#conditions), and `browser_document` pins the [browser document](../reference/browser-document.md). Mobile runners read only `sets` and ignore this key.

So adding or changing a server set needs no change to the mobile runners. It still changes the bundle, so it still takes every step below: a new bundle version, a regenerated bundle, a vendored copy in each SDK and new runner version pins, because each SDK fails its tests when its vendored copy differs from the version it pins. What a runner must do with each server set is in the bundle's [README](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/conformance/README.md).

## 1. Update the spec

Change [Config Artifact](../reference/config-artifact.md) (and [Config Fingerprint](../reference/config-fingerprint.md) if the fingerprint is affected, or [Browser Document](../reference/browser-document.md) if what a server sends browsers is) in [Bunting-Documentation](https://github.com/BenjaminBriggs/Bunting-Documentation) first. Writing the rule down before the code makes the review of every later PR a check against the page.

## 2. Change the reference implementation and generator

In [Bunting-Admin](https://github.com/BenjaminBriggs/Bunting-Admin):

- [`src/lib/artifact-decoder.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/artifact-decoder.ts): the reference decoder, which defines decoding and gates publishing.
- [`src/lib/config-generator.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/config-generator.ts): what the admin emits.
- [`src/lib/config-validation.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/config-validation.ts): extra publish-time checks.
- [`src/lib/flag-evaluation.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/flag-evaluation.ts), [`src/lib/bucketing.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/bucketing.ts) and [`src/lib/fingerprint.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/fingerprint.ts): the reference implementations that compute expected values.
- [`src/lib/browser-document.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/browser-document.ts): the reference browser document producer and consumer, and the document's JSON Schema.
- [`scripts/generate-vectors.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/scripts/generate-vectors.ts): add fixtures and cases that exercise the change. Expected values must come from calling the reference functions, never from hand-written answers.

If you add a new vector set, also add it to the set list in `tests/unit/conformance-bundle.test.ts`; a new server set goes in that file's server set list.

## 3. Bump the bundle version

Set `BUNDLE_VERSION` at the top of `scripts/generate-vectors.ts` to a new `YYYY-MM-DD.N` version: the date of the change, with `N` counting bundles cut that day. The generator writes this version into every file of the bundle, so bump it before regenerating.

## 4. Regenerate the bundle

From the `bunting-admin` repository root:

```bash
pnpm run generate-vectors
pnpm test
```

Commit the regenerated `conformance/` directory with the code change. The output is byte-stable, and CI regenerates the bundle and fails if the committed copy differs.

## 5. Vendor the bundle into each SDK

Each SDK keeps a copy of the bundle in its test resources. Run these from each SDK's repository root, with the admin checked out next to it as `bunting-admin`, at the commit to vendor (normally an up-to-date `main`). They copy the admin's committed bundle, not its working tree:

=== "Swift"

    ```bash
    git -C ../bunting-admin archive -o "${TMPDIR:-/tmp}/conformance.tar" HEAD conformance && rm -rf Tests/BuntingTests/Conformance && mkdir Tests/BuntingTests/Conformance && tar -xf "${TMPDIR:-/tmp}/conformance.tar" --strip-components=1 -C Tests/BuntingTests/Conformance
    ```

=== "Android"

    ```bash
    git -C ../bunting-admin archive -o "${TMPDIR:-/tmp}/conformance.tar" HEAD conformance && rm -rf bunting/src/test/resources/conformance && mkdir bunting/src/test/resources/conformance && tar -xf "${TMPDIR:-/tmp}/conformance.tar" --strip-components=1 -C bunting/src/test/resources/conformance
    ```

Both commands replace the vendored copy, so files the admin removed from the bundle go too. Never edit vectors by hand to make a test pass.

## 6. Update the runner version pins

Each runner asserts that the vendored bundle's version matches a pinned constant, so a stale copy fails loudly:

| SDK | Pin |
|---|---|
| Swift | `ConformanceRunnerTests.bundleVersion` in [`Tests/BuntingTests/ConformanceRunnerTests.swift`](https://github.com/BenjaminBriggs/Bunting-Swift/blob/main/Tests/BuntingTests/ConformanceRunnerTests.swift) |
| Android | `BuildInfo.CONFORMANCE_BUNDLE_VERSION` in [`bunting/src/main/kotlin/com/bunting/BuildInfo.kt`](https://github.com/BenjaminBriggs/Bunting-Android/blob/main/bunting/src/main/kotlin/com/bunting/BuildInfo.kt), and the matching assertion in [`bunting/src/test/kotlin/com/bunting/BuildSmokeTest.kt`](https://github.com/BenjaminBriggs/Bunting-Android/blob/main/bunting/src/test/kotlin/com/bunting/BuildSmokeTest.kt) |

A new vector set in `sets` also needs a runner in each SDK; both runners check that the manifest's `sets` lists exactly the sets they run. A new [server set](#server-sets) doesn't.

Then implement the change in each SDK and run its gate:

=== "Swift"

    ```bash
    swift test
    ```

=== "Android"

    ```bash
    ./gradlew build
    # or just the conformance gate:
    ./gradlew :bunting:test --tests 'com.bunting.conformance.*'
    ```

## 7. Update the compatibility page

Update the [Compatibility](../reference/compatibility.md) page: the bundle version in the release matrix, `schema_version` or `fmt` if they changed, and the compatibility rules if older SDKs now behave differently with new artifacts. CI checks the matrix's bundle version against `conformance/manifest.json`.

## 8. Open companion PRs

A contract change is one change across up to four repositories: [Bunting-Admin](https://github.com/BenjaminBriggs/Bunting-Admin), [Bunting-Swift](https://github.com/BenjaminBriggs/Bunting-Swift), [Bunting-Android](https://github.com/BenjaminBriggs/Bunting-Android) and [Bunting-Documentation](https://github.com/BenjaminBriggs/Bunting-Documentation). Open a PR in each, link them to one another, and in each repository:

- add a CHANGELOG entry naming the new bundle version;
- search for the old bundle version (`git grep -n '<old version>'`) and update any remaining mention, such as the vendored copy's manifest or a test that pins it.

Land the admin PR first so the SDK PRs can vendor the bundle from its `main` branch.
