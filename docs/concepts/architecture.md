# Architecture

Bunting has three moving parts: a web **admin** where people author flags and publish, a static **distribution layer** (object storage behind a CDN) that serves one signed file per app, and native **SDKs** for Apple platforms and Android that verify that file and evaluate every flag on the device. There is no server in the flag-read path: once an app holds a verified config, every read is a local, synchronous lookup.

This page follows a change from the dashboard to a device, names the components responsible for each step in each repository, and links to the specs that pin the details. For where each repository's code lives, see the [Codebase Overview](../contributing/codebase-overview.md); for why the system is shaped this way, see [Design Decisions](design-decisions.md).

## End to end

```text
┌───────────────────────────────────────────────────────┐
│ Admin (Next.js + PostgreSQL)              Bunting-Admin│
│                                                       │
│  Author ──── flags, variants, tests, rollouts (DB)    │
│  Generate ── DB state → config artifact JSON          │
│  Validate ── refuse anything an SDK would skip        │
│  Version ─── YYYY-MM-DD.N (UTC date, per app)         │
│  Sign ────── detached JWS, RS256, app's active key    │
│  Upload ──── config.json.sig, then config.json,       │
│              then config-<version>.json archive       │
└──────────────────────────┬────────────────────────────┘
                           │ S3 API
                           ▼
┌───────────────────────────────────────────────────────┐
│ Object storage (S3-compatible), usually behind a CDN  │
│  <app_identifier>/config.json          (live)         │
│  <app_identifier>/config.json.sig      (signature)    │
│  <app_identifier>/config-<version>.json  (archive)    │
└──────────────────────────┬────────────────────────────┘
                           │ HTTPS conditional GET
                           ▼
┌───────────────────────────────────────────────────────┐
│ SDK on the device          Bunting-Swift / -Android   │
│                                                       │
│  Fetch ───── rate-limited, ETag / If-None-Match,      │
│              hard TTL forces a full download          │
│  Verify ──── signature against keys built into app    │
│  Decode ──── tolerant v1 decoder                      │
│  Cache ───── signature + config on disk, atomically;  │
│              re-verified at every launch              │
│  Evaluate ── override → first matching variant →      │
│              environment default; memoized            │
└───────────────────────────────────────────────────────┘
```

Publishing is an explicit human action; there is no real-time update path. Apps pick up a new config on their next allowed fetch.

## The admin

The admin ([Bunting-Admin](https://github.com/BenjaminBriggs/Bunting-Admin)) is a Next.js application backed by PostgreSQL (through Prisma). It serves the dashboard and the API the dashboard calls, holds every app's signing keys, and is the only component that writes to the bucket. It's designed to run as a single instance; see [Production Deployment](../developers/admin/production-deployment.md).

### Authoring

Flags, tests and rollouts are rows in PostgreSQL ([`prisma/schema.prisma`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/prisma/schema.prisma)). Each flag stores a default and a list of conditional variants per environment. Tests and rollouts are their own rows that record which flags they drive and the value each flag gets, per environment. Lifecycle rules live in shared modules that both the API and the dashboard use: [`flag-lifecycle.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/flag-lifecycle.ts) (archive, publish, delete) and [`test-rollout-lifecycle.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/test-rollout-lifecycle.ts) (complete and abandon).

Every request is authenticated in [`src/middleware.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/middleware.ts); admin-only actions, including publishing and key management, are authorized per route. See [Authentication & Access Control](../developers/admin/authentication.md).

### Publishing

A publish ([`src/app/api/config/publish/route.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/app/api/config/publish/route.ts)) runs these steps for one app:

1. **Generate.** [`config-generator.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/config-generator.ts) turns database state into the artifact: every flag (archived ones marked `deprecated`), each environment's conditional variants followed by one variant per active test or rollout, and the active tests and rollouts themselves. It expands dashboard shortcuts such as "All Apple platforms" and normalizes dates to UTC.
2. **Validate.** [`config-validation.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/config-validation.ts) checks for missing defaults and invalid values, then runs the artifact through the reference decoder, [`artifact-decoder.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/artifact-decoder.ts). Anything an SDK would skip or reject blocks the publish.
3. **Ensure keys.** The app must have an active signing key and a standby key; the admin mints any that are missing ([`jws-signer.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/jws-signer.ts), [`signing-keys.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/signing-keys.ts)).
4. **Version.** Under a per-app PostgreSQL advisory lock, the admin reserves the next `YYYY-MM-DD.N` for today's UTC date ([`versioning.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/versioning.ts)), so concurrent publishes can't mint the same version.
5. **Serialize once and sign.** The artifact is serialized exactly once, and those bytes are signed with the active key as a detached JWS. Private keys are decrypted only to sign or to [export](../developers/admin/key-management.md#export-and-import-keys) them ([`key-protection.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/key-protection.ts)).
6. **Upload.** `config.json.sig` first, then `config.json`, so a reader that sees the new config can already fetch its signature. If the config upload fails, the new signature is deleted again. Then a best-effort immutable archive, `config-<version>.json`, which the admin reads to decode [config fingerprints](../reference/config-fingerprint.md) for older versions.
7. **Record.** The publish is stored with its publisher, changelog and a diff against the previous config, which the Releases screen shows.

The object keys, cache headers and signature format are specified in the [config artifact reference](../reference/config-artifact.md#location-and-signature).

### Bootstrap files

The admin also produces each app's **bootstrap file**, the document an app ships with to find and trust its config. It holds the `endpoint_url` of the app's `config.json`, the `public_keys` the app should trust (every key that isn't retired, as `kid`/PEM pairs), and the `fetch_policy` (`min_interval_seconds`, default 21600; `hard_ttl_days`, default 7). It comes in two formats, built separately ([`bootstrap.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/bootstrap.ts) for the JSON, which also carries the `app_identifier`, and [the plist route](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/app/api/bootstrap/plist/route.ts)):

| Platform | File | Download |
|---|---|---|
| Apple | `BuntingConfig.plist` in the app bundle | Settings → SDK Integration in the dashboard, or `/api/bootstrap/plist` |
| Android | `bunting_config.json` in the app's assets | `/api/bootstrap/json?appIdentifier=<id>` (no dashboard button yet) |

Because the bootstrap is compiled into each build, changes to its keys or fetch policy reach only builds made with a fresh copy.

### Reference implementations

The admin carries TypeScript reference implementations of bucketing ([`bucketing.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/bucketing.ts)) and evaluation ([`flag-evaluation.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/flag-evaluation.ts)). They're used only by tests and by the conformance generator; the dashboard doesn't preview evaluation. Config fingerprints are decoded with [`fingerprint.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/fingerprint.ts).

## The distribution layer

The distribution layer is deliberately simple: it serves static files with ETags. The admin writes to any S3-compatible bucket, one per admin instance, with each app under its own `<app_identifier>/` prefix. Apps need the files on public HTTPS; operators usually put their own CDN in front, and Bunting doesn't provide one. The signature travels as the sibling `config.json.sig` object, and a CDN can optionally copy it into an `x-bunting-signature` response header to save the SDK a request. See [CDN and signature delivery](../developers/admin/production-deployment.md#cdn-and-signature-delivery).

Nothing in this layer is trusted for integrity. A CDN or bucket that alters, replaces or withholds files can't make an app use a forged config; at worst it stops updates or replays an older signed config. See the [Security Model](security-model.md).

## The SDKs

The two SDKs implement the same contract natively. Both are certified against the same [conformance bundle](#the-shared-contract).

| Responsibility | Swift ([Bunting-Swift](https://github.com/BenjaminBriggs/Bunting-Swift)) | Android ([Bunting-Android](https://github.com/BenjaminBriggs/Bunting-Android)) |
|---|---|---|
| Platforms | iOS 18+, macOS 15+, watchOS 11+, tvOS 18+, visionOS 2+ | Android, minSdk 26 |
| Public API and lifecycle | [`Bunting.swift`](https://github.com/BenjaminBriggs/Bunting-Swift/blob/main/Sources/Bunting/Bunting.swift) (`@Observable`) | [`Bunting.kt`](https://github.com/BenjaminBriggs/Bunting-Android/blob/main/bunting/src/main/kotlin/com/bunting/Bunting.kt), [`BuntingClient.kt`](https://github.com/BenjaminBriggs/Bunting-Android/blob/main/bunting/src/main/kotlin/com/bunting/BuntingClient.kt) in the pure-JVM core; [`BuntingAndroid.kt`](https://github.com/BenjaminBriggs/Bunting-Android/blob/main/bunting-android/src/main/kotlin/com/bunting/android/BuntingAndroid.kt) binds it to Android |
| Fetch, verify, cache | [`Storage/ConfigStore.swift`](https://github.com/BenjaminBriggs/Bunting-Swift/blob/main/Sources/Bunting/Storage/ConfigStore.swift) | [`storage/ConfigStore.kt`](https://github.com/BenjaminBriggs/Bunting-Android/blob/main/bunting/src/main/kotlin/com/bunting/storage/ConfigStore.kt) |
| Signature verification | [`BuntingVerify`](https://github.com/BenjaminBriggs/Bunting-Swift/tree/main/Sources/BuntingVerify) target | [`bunting-verify`](https://github.com/BenjaminBriggs/Bunting-Android/tree/main/bunting-verify) module |
| Decoding | [`Models/ArtifactDecoding.swift`](https://github.com/BenjaminBriggs/Bunting-Swift/blob/main/Sources/Bunting/Models/ArtifactDecoding.swift) | [`model/ArtifactDecoder.kt`](https://github.com/BenjaminBriggs/Bunting-Android/blob/main/bunting/src/main/kotlin/com/bunting/model/ArtifactDecoder.kt) |
| Evaluation and bucketing | [`Evaluation/`](https://github.com/BenjaminBriggs/Bunting-Swift/tree/main/Sources/Bunting/Evaluation) | [`evaluation/`](https://github.com/BenjaminBriggs/Bunting-Android/tree/main/bunting/src/main/kotlin/com/bunting/evaluation) |
| Device identity | Keychain item ([`BuntingIdentity.swift`](https://github.com/BenjaminBriggs/Bunting-Swift/blob/main/Sources/Bunting/Identity/BuntingIdentity.swift)) | File in app storage ([`BuntingIdentity.kt`](https://github.com/BenjaminBriggs/Bunting-Android/blob/main/bunting/src/main/kotlin/com/bunting/identity/BuntingIdentity.kt)) |
| Foreground refresh | iOS, tvOS, visionOS and macOS | On by default ([`ForegroundRefreshObserver.kt`](https://github.com/BenjaminBriggs/Bunting-Android/blob/main/bunting-android/src/main/kotlin/com/bunting/android/ForegroundRefreshObserver.kt)) |
| Debug UI | SwiftUI `BuntingInfoView`, `BuntingDebugView` | Compose screens in [`bunting-debug`](https://github.com/BenjaminBriggs/Bunting-Android/tree/main/bunting-debug) |
| Typed accessors | SPM build plugin `BuntingCodegenPlugin` | Gradle plugin `io.github.benjaminbriggs.bunting.codegen` |
| Seed fetch | SPM command plugin `fetch-config` and `bunting-cli` | Gradle task `fetchBuntingConfig` and `bunting-cli` |

### On the device

When the app calls `configure`, the SDK:

1. **Loads the bootstrap file**, which gives it the config URL, the trusted keys and the fetch policy.
2. **Loads its cache** (`config_v1.json`, `config_v1.json.sig` and `metadata.json`) and re-verifies the cached signature with the current trusted keys. A cache that fails is deleted. With no valid cache it uses the bundled seed (`BuntingConfig.json`), if the app ships one.
3. **Fetches** in the background, unless the last attempt was within the minimum interval. It sends the stored ETag and `Last-Modified` as a conditional request, except once the hard TTL has passed, when it downloads the whole file.
4. **Verifies, decodes and caches** a new config, then makes it active. A download that fails any step is discarded, and the app keeps what it had.
5. **Evaluates** each flag read against the active config: a local developer override first, then the environment's variants in order (first match wins), then the environment default; the call-site default if the flag is missing. Results are memoized, and the memo is cleared when the active config or an override changes.

The fetch and cache rules are specified in [Fetch and cache semantics](../reference/config-artifact.md#fetch-and-cache-semantics); evaluation and bucketing in [Bucketing & Evaluation](bucketing-and-evaluation.md).

### Seeds and codegen

A **seed** is a verified copy of the config bundled with the app. It serves two purposes: it's the config of last resort before the first download, and it's the input for codegen. The seed-fetch tooling downloads the live config, verifies its signature and decodes it before writing the file, so a seed is trusted at build time and protected by code signing afterwards. Codegen then generates typed accessors from it (`store/use_new_paywall_design` becomes `store.useNewPaywallDesign`). See codegen for [Swift](../developers/swift/codegen.md) and [Android](../developers/android/codegen.md).

## The shared contract

Three things must agree byte for byte across the admin and both SDKs: the artifact format, the bucketing algorithm, and signature verification. They're pinned in two forms:

- **The spec**: the [config artifact reference](../reference/config-artifact.md) and the [config fingerprint reference](../reference/config-fingerprint.md) on this site.
- **The conformance bundle**: test vectors generated by the admin ([`conformance/`](https://github.com/BenjaminBriggs/Bunting-Admin/tree/main/conformance), version `2026-10-17.2`), covering bootstrap loading, bucketing, decoding, evaluation, fingerprints and signatures. Each SDK vendors an exact copy and runs it in its test suite, so an SDK can't ship while it disagrees with the admin.

Changing any of it follows [Changing the Wire Contract](../contributing/changing-the-contract.md). The bundle version each release is certified against is on the [Compatibility](../reference/compatibility.md) page.

## What isn't in the system

- **No evaluation server.** Nothing answers "what is this flag for this user?" over the network.
- **No push.** Apps poll, rate-limited by the fetch policy.
- **No analytics.** Bunting assigns users to test groups but doesn't collect outcomes; apps report their group to their own analytics.
- **No user data sent anywhere.** Targeting context and the device identifier stay on the device.
- **No CDN.** The bucket must serve the files over public HTTPS, and a CDN in front of it is recommended; operators provide their own.
- **No horizontal scaling of the admin.** Rate limiting is in memory and migrations run at boot, so the admin assumes a single instance.
