# Codebase Overview

Bunting is four repositories: three code repositories and this documentation site. This page maps each one, points at the files you're most likely to need, and explains how they connect. For how the running system fits together, see [Architecture](../concepts/architecture.md).

| Repository | What it is | Stack |
|---|---|---|
| [Bunting-Admin](https://github.com/BenjaminBriggs/Bunting-Admin) | Web dashboard and API: authoring, signing, publishing, bootstrap files. Owns the conformance bundle. | Next.js 16, React 19, TypeScript, Prisma 7, PostgreSQL, MUI 7, Auth.js v5, `jose`, AWS SDK |
| [Bunting-Swift](https://github.com/BenjaminBriggs/Bunting-Swift) | SDK for Apple platforms, with SwiftUI debug views, an SPM codegen plugin and a CLI | Swift 6, Swift Package Manager |
| [Bunting-Android](https://github.com/BenjaminBriggs/Bunting-Android) | SDK for Android: pure-JVM core, Android binding, Compose debug screens, Gradle codegen plugin, CLI | Kotlin, Gradle |
| [Bunting-Documentation](https://github.com/BenjaminBriggs/Bunting-Documentation) | This site: every product doc, including the wire spec | MkDocs Material |

## Where documentation lives

This site is the single source of truth for product documentation: guides, concepts, the wire spec and the security model. The code repositories keep only what belongs next to the code:

- a short `README.md` that links here;
- contributor notes (`CONTRIBUTING.md` and similar) and a `CHANGELOG.md`;
- `CLAUDE.md`, guidance for AI coding assistants;
- generated API reference (the Swift SDK's DocC catalog).

When a change in a code repository changes behavior, update the page here that describes it. See [Writing Docs](writing-docs.md).

## Bunting-Admin

```text
Bunting-Admin/
├── src/
│   ├── app/
│   │   ├── dashboard/        Dashboard pages: flags, tests, rollouts, releases,
│   │   │                     publish, settings, users
│   │   ├── setup/app/        Guided "add an application" flow
│   │   ├── auth/             Sign-in and error pages
│   │   └── api/              API routes (see the Admin API reference)
│   ├── components/
│   │   ├── features/         flags, tests, rollouts, test-rollouts, conditions, rules
│   │   ├── settings/         Signing keys, user management, delete app
│   │   └── auth, forms, layout, providers, ui
│   ├── lib/                  Server and shared logic (below)
│   ├── types/                Core, API, database, rules and validation types
│   ├── theme/                MUI theme and design tokens
│   └── middleware.ts         Authentication gate for every request (edge runtime)
├── prisma/                   schema.prisma and migrations
├── conformance/              Cross-SDK conformance bundle (authoritative copy)
├── scripts/                  generate-vectors.ts, seed.ts, smoke.sh, maintenance scripts
├── tests/                    Jest: unit/, integration/, ui/, helpers/, msw/
├── e2e/                      Playwright end-to-end tests
├── deploy/                   Production Docker Compose, Caddyfile, backup scripts
├── dex/, pgadmin/            Local OIDC provider and database UI for development
├── Dockerfile, docker-entrypoint.sh, docker-compose.yml, render.yaml, Makefile
└── .github/workflows/        admin-tests, build, image, release, docs-gate
```

Key modules in [`src/lib/`](https://github.com/BenjaminBriggs/Bunting-Admin/tree/main/src/lib):

| Module | Role |
|---|---|
| [`config-generator.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/config-generator.ts) | Database state to config artifact; defines what the admin publishes |
| [`artifact-decoder.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/artifact-decoder.ts) | Reference decoder; defines the v1 wire contract |
| [`config-validation.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/config-validation.ts) | Publish-time blocking checks |
| [`config-comparison.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/config-comparison.ts) | Diff between the dashboard state and the live config (pending changes) |
| [`jws-signer.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/jws-signer.ts), [`signing-keys.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/signing-keys.ts), [`key-protection.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/key-protection.ts), [`key-export.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/key-export.ts) | Signing, key lifecycle, encryption at rest, export and import |
| [`versioning.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/versioning.ts) | `YYYY-MM-DD.N` allocation |
| [`storage.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/storage.ts) | S3 client, bucket and object keys |
| [`bootstrap.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/bootstrap.ts) | The bootstrap document behind `BuntingConfig.plist` and `bunting_config.json` |
| [`fingerprint.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/fingerprint.ts) | Config fingerprint encode and decode |
| [`bucketing.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/bucketing.ts), [`flag-evaluation.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/flag-evaluation.ts) | Reference bucketing and evaluation; used by tests and the vector generator only |
| [`flag-lifecycle.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/flag-lifecycle.ts), [`test-rollout-lifecycle.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/test-rollout-lifecycle.ts) | Archive and delete rules; complete and abandon |
| [`authz.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/authz.ts), [`auth.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/auth.ts), [`access-control.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/access-control.ts) | Authentication, roles and the access list |
| [`activity-log.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/activity-log.ts), [`logger.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/logger.ts) | Change trail and structured logging |

The database models are in [`prisma/schema.prisma`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/prisma/schema.prisma): `App`, `Flag`, `TestRollout` (both tests and rollouts), `AuditLog` (publish history), `ActivityLog`, `SigningKey`, `User` and `AccessList`. `Rule` and `Publication` are legacy models the app no longer uses, and `App.publicKeys` and `App.storageConfig` are vestigial columns.

The publish endpoint is [`src/app/api/config/publish/route.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/app/api/config/publish/route.ts); the bootstrap downloads are under [`src/app/api/bootstrap/`](https://github.com/BenjaminBriggs/Bunting-Admin/tree/main/src/app/api/bootstrap). Every route is listed in the [Admin API reference](../reference/admin-api.md). To run the admin locally, see [Local Development](../developers/admin/local-development.md).

## Bunting-Swift

```text
Bunting-Swift/
├── Package.swift             Swift 6 tools; iOS 18, macOS 15, watchOS 11, tvOS 18, visionOS 2
├── Sources/
│   ├── Bunting/              The SDK
│   │   ├── Bunting.swift     Public API (@Observable, Bunting.shared, configure)
│   │   ├── Evaluation/       FlagEvaluator, ConditionEvaluator, Bucketing,
│   │   │                     EvaluationContext, MemoizationCache, ConfigFingerprint
│   │   ├── Models/           Artifact models and the tolerant decoder (ArtifactDecoding)
│   │   ├── Storage/          ConfigStore (fetch, verify, cache), BootstrapConfig, OverridesStore
│   │   ├── Identity/         Keychain-backed device identifier
│   │   ├── SwiftUI/          BuntingInfoView, BuntingDebugView and supporting views
│   │   ├── Generated/        Support types the generated accessors build on
│   │   └── Bunting.docc/     DocC API reference
│   ├── BuntingVerify/        Detached-JWS RS256 verifier, shared by the SDK and the CLI
│   ├── bunting-cli/          Fetch, verify and decode a config from a BuntingConfig.plist
│   └── bunting-codegen/      Typed-accessor generator
├── Plugins/
│   ├── FetchConfigPlugin/    Command plugin `fetch-config`: runs bunting-cli to write the seed
│   └── BuntingCodegenPlugin/ Build plugin: runs bunting-codegen on BuntingConfig.json
├── Tests/BuntingTests/       Unit, codegen, CLI and conformance tests
│   └── Conformance/          Vendored conformance bundle
├── Example/, ExampleLocal/   Demo apps (ExampleLocal targets a local admin stack)
├── scripts/local-bootstrap.sh  Builds ExampleLocal's plist from a local admin
└── .github/workflows/        swift (build, test, simulator builds per platform), docs-gate
```

The conformance runner is [`Tests/BuntingTests/ConformanceRunnerTests.swift`](https://github.com/BenjaminBriggs/Bunting-Swift/blob/main/Tests/BuntingTests/ConformanceRunnerTests.swift). Run everything with `swift test`. Integration guides start at [Swift installation](../developers/swift/installation.md).

## Bunting-Android

```text
Bunting-Android/
├── settings.gradle.kts       Modules below, plus the included build bunting-codegen-gradle
├── bunting-verify/           Detached-JWS RS256 verifier (counterpart of BuntingVerify)
├── bunting/                  Pure-JVM core, package com.bunting
│   ├── src/main/kotlin/com/bunting/
│   │   ├── Bunting.kt, BuntingClient.kt   Public API
│   │   ├── evaluation/       FlagEvaluator, ConditionEvaluator, Bucketing, ConfigFingerprint, ...
│   │   ├── model/            Artifact models and ArtifactDecoder
│   │   ├── storage/          ConfigStore, BootstrapConfig, OverridesStore, HTTP
│   │   └── identity/         File-backed device identifier
│   └── src/test/             Unit tests and the conformance runner
│       └── resources/conformance/  Vendored conformance bundle
├── bunting-android/          Android binding: Bunting.configure(context, ...), asset
│                             loading, device context, foreground refresh
├── bunting-debug/            Jetpack Compose info and debug screens
├── bunting-cli/              Fetch, verify and decode a config from a bunting_config.json
├── bunting-codegen-gradle/   Gradle plugin io.github.benjaminbriggs.bunting.codegen
│                             (typed accessors, fetchBuntingConfig task)
├── example/, example-local/  Compose demo apps
├── scripts/local-bootstrap.sh
├── docs/releasing.md         Release procedure
└── .github/workflows/        ci, publish-plugin, release, docs-gate
```

The conformance runner is [`bunting/src/test/kotlin/com/bunting/conformance/ConformanceRunnerTest.kt`](https://github.com/BenjaminBriggs/Bunting-Android/blob/main/bunting/src/test/kotlin/com/bunting/conformance/ConformanceRunnerTest.kt). Run everything with `./gradlew build`. Libraries publish to Maven Central under `io.github.benjaminbriggs`, and the codegen plugin to the Gradle Plugin Portal. Integration guides start at [Android installation](../developers/android/installation.md).

## Bunting-Documentation

```text
Bunting-Documentation/
├── mkdocs.yml                Site configuration and navigation
├── requirements.txt          MkDocs Material and plugins
├── docs/
│   ├── index.md
│   ├── getting-started/      Deploy the admin, Swift and Android quickstarts
│   ├── dashboard/            Guides for people using the dashboard
│   ├── developers/           admin/, swift/, android/ integration and operations guides
│   ├── concepts/             Architecture, domain model, bucketing, security, decisions
│   ├── reference/            Wire spec, fingerprint spec, admin API, compatibility, ...
│   ├── contributing/         This section
│   ├── assets/, stylesheets/
├── scripts/                  Fact check, style lint, docs gate, release check, and their tests
└── .github/workflows/        ci (pull requests), deploy (versions with mike), drift (nightly), docs-gate (called by the code repositories)
```

Build locally with `mkdocs build --strict`; CI and the deploy fail on any warning. [Writing Docs](writing-docs.md) explains the checks and workflows. The site is published at <https://benjaminbriggs.github.io/Bunting-Documentation/>.

## How the repositories connect

### The wire contract

The [config artifact reference](../reference/config-artifact.md) on this site is the human-readable contract. The executable contract is in the admin: [`artifact-decoder.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/artifact-decoder.ts) defines decoding, and [`config-generator.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/config-generator.ts) defines what gets published.

### Conformance vectors

The admin generates the conformance bundle from its reference implementations with `pnpm run generate-vectors` ([`scripts/generate-vectors.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/scripts/generate-vectors.ts)). The bundle has a `manifest.json` carrying its version, seven vector sets that every SDK runs (`bootstrap`, `bucketing`, `decoding`, `empty_fields`, `evaluation`, `fingerprint`, `signature`), two [server sets](changing-the-contract.md#server-sets) that only SDKs evaluating for browsers run (`absent_fields`, `browser_document`), the JSON Schema for the [browser document](../reference/browser-document.md), and test keys.

| Copy | Location | Runner |
|---|---|---|
| Authoritative | [`Bunting-Admin/conformance/`](https://github.com/BenjaminBriggs/Bunting-Admin/tree/main/conformance) | [`tests/unit/conformance-bundle.test.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/tests/unit/conformance-bundle.test.ts) |
| Swift | [`Bunting-Swift/Tests/BuntingTests/Conformance/`](https://github.com/BenjaminBriggs/Bunting-Swift/tree/main/Tests/BuntingTests/Conformance) | `ConformanceRunnerTests.swift` |
| Android | [`Bunting-Android/bunting/src/test/resources/conformance/`](https://github.com/BenjaminBriggs/Bunting-Android/tree/main/bunting/src/test/resources/conformance) | `ConformanceRunnerTest.kt` |

The SDK copies are vendored byte for byte; an SDK is certified against a bundle when its suite passes with that copy. Changing the contract means regenerating the bundle, re-vendoring it into both SDKs and updating the spec here; see [Changing the Wire Contract](changing-the-contract.md). Which bundle each release is certified against is on the [Compatibility](../reference/compatibility.md) page.

### Bootstrap and seed files

The admin produces each app's **bootstrap file** and each SDK consumes it:

| | Apple | Android |
|---|---|---|
| Bootstrap file | `BuntingConfig.plist`, in the app bundle | `bunting_config.json`, in `src/main/assets/` |
| Produced by | `/api/bootstrap/plist` | `/api/bootstrap/json` |
| Loaded by | [`Storage/BootstrapConfig.swift`](https://github.com/BenjaminBriggs/Bunting-Swift/blob/main/Sources/Bunting/Storage/BootstrapConfig.swift) | [`AssetBootstrapLoader.kt`](https://github.com/BenjaminBriggs/Bunting-Android/blob/main/bunting-android/src/main/kotlin/com/bunting/android/AssetBootstrapLoader.kt) |
| Seed file | `BuntingConfig.json`, in the app bundle | `BuntingConfig.json`, in `src/main/assets/` |
| Seed written by | `fetch-config` plugin via `bunting-cli` | `fetchBuntingConfig` Gradle task |

Both formats carry the same fields, except that only the JSON has `app_identifier`. They are built separately: [`bootstrap.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/bootstrap.ts) builds the JSON, and the plist route ([`bootstrap/plist/route.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/app/api/bootstrap/plist/route.ts)) renders the plist itself, so a change to one needs the same change in the other. The conformance `bootstrap` set pins how SDKs load them. The seed is a verified copy of the published `config.json`, used before the first download and as the input to codegen.

### Releases

Each repository versions and releases independently. The admin ships as a container image (`ghcr.io/benjaminbriggs/bunting-admin`), the Swift SDK as a Swift package, and the Android SDK through Maven Central and the Gradle Plugin Portal. [Release Notes](../reference/release-notes.md) and [Compatibility](../reference/compatibility.md) track which versions go together.
