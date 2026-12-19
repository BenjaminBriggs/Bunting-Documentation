# Design Decisions

An ADR-style digest of Bunting's key architectural choices: what was decided, why, and what it costs. For how the pieces fit together, see the [architecture overview](architecture.md).

## DD-001: Offline-first architecture

**Decision.** All flag evaluation happens locally on the device. Network failures must never block a flag read. A fallback chain (verified download, then disk cache, then bundled seed, then call-site defaults) guarantees the SDK always has a value to return.

**Why.** Mobile apps operate in environments with intermittent or no connectivity. Making flag reads contingent on network availability would introduce a new category of production incidents and require every call site to handle async failure. Offline-first removes that class of risk entirely.

**Costs.**

- Config changes don't propagate instantly. Apps see new values only after a successful fetch, which is rate-limited (default: a 6-hour minimum interval). This is intentional: it decouples publishing from delivery and prevents traffic spikes on the config endpoint.
- The bundled seed can become stale. Developers keep it reasonably up to date with the fetch tooling ([Swift](../developers/swift/codegen.md), [Android](../developers/android/codegen.md)).

## DD-002: Static signed distribution

**Decision.** Publishing produces a signed `config.json` with a version of the form `YYYY-MM-DD.N`, uploaded to S3-compatible object storage and served over public HTTPS, usually through a CDN. The live `config.json` is overwritten on each publish, and each version is also archived as its own immutable object. There is no real-time API, no flag-evaluation endpoint, and no server-side state queried at flag-read time.

**Why.** Static artifacts can be cached aggressively at CDN edges worldwide, with no per-request origin load regardless of install count. Explicit versions, a changelog per publish and a stored diff make every published state auditable. A server-side evaluation API would add latency, origin scaling requirements, and a network dependency on every flag read, all of which the static model avoids.

**Costs.**

- No sub-second flag updates. Disabling a flag needs a new publish, and propagation still depends on each client's next allowed fetch.
- The admin uploads directly to S3 and configures no CDN. Apps only need `config.json` and `config.json.sig` on public HTTPS; a CDN in front of the bucket is recommended and is the operator's to set up (see [CDN and signature delivery](../developers/admin/production-deployment.md#cdn-and-signature-delivery)).
- There is no rollback. The per-version archive exists for decoding [config fingerprints](../reference/config-fingerprint.md), not for re-publishing; to revert, you change the dashboard back and publish a new version.

**Alternatives considered.** A real-time evaluation API (rejected: adds a server dependency and latency on the hot path); WebSocket push (rejected: complexity without meaningful benefit given the acceptable staleness window).

## DD-003: Security through offline signature verification

**Decision.** Every published config is signed with a detached JWS (RS256, RFC 7797 `b64: false`). The publisher writes `config.json` and `config.json.sig`; a CDN may inject the signature as an `x-bunting-signature` header to save one request. Public keys, identified by `kid`, are embedded in the app at build time. The SDK verifies signatures offline; a config that fails verification is discarded and the SDK keeps its last-known-good config. Builds trust several public keys at once, so the signing key can change without stranding them.

**Why.** Config artifacts are static files on a public CDN, with no transport-layer access control. Cryptographic signing is the only way to ensure an artifact came from the legitimate admin and wasn't tampered with in transit or at rest. Offline verification against embedded keys avoids a runtime key fetch that could itself be attacked or fail. A `kid` in the header makes it explicit which key signed each artifact.

**Costs.**

- Changing which keys a build trusts takes an app update. To make the common case painless, every app has a standby key from creation, and every bootstrap file includes it, so switching the active key to that standby needs no app update. Removing trust in a key (after a compromise, say) still needs new builds.
- Long-lived keys (a year or more) mean a leaked private key has a long blast radius in builds that trust it.
- Signatures don't expire and the SDK doesn't check version order, so an attacker who controls the CDN can replay older signed configs. This is a known limitation of offline verification.
- Private signing keys must be encrypted at rest in the admin (AWS KMS or a local secret), which adds operational work for self-hosters.
- Signing covers the exact bytes of `config.json` with no normalization. The admin serializes once and signs and uploads those same bytes; any re-serialization after signing would invalidate the signature.

Details are in the [Security Model](security-model.md) and [Signing Keys & Security Operations](../developers/admin/key-management.md).

## DD-004: No server-side flag evaluation

**Decision.** The SDK evaluates flags entirely on the device using the local artifact. There is no evaluation endpoint the SDK calls at flag-read time.

**Why.** Server-side evaluation adds per-request latency, requires a highly available evaluation service that scales with app traffic, and reintroduces a network dependency at flag-read time, which conflicts with the offline-first requirement. On-device evaluation against a static artifact has no marginal cost per evaluation and works without any network.

**Costs.**

- Every device receives the full artifact, including every environment's rules. The artifact isn't personalized, and flag rules must not encode secrets (Bunting's security model is tamper detection, not confidentiality).
- The evaluation engine is implemented twice, in the Swift and Kotlin SDKs. The admin keeps TypeScript reference implementations of bucketing and evaluation, used only to generate the cross-SDK conformance vectors that pin the shared contract (the bundle each release is certified against is on [Compatibility](../reference/compatibility.md)); the dashboard doesn't evaluate flags.

**Browsers are the exception.** A browser never receives the artifact. A server you run evaluates it for each visitor and sends the browser only the values of flags marked available to web, in a [browser document](../reference/browser-document.md). A browser is untrusted, and anything a page downloads can be read with no effort, so handing it the artifact would show every visitor every flag's rules, targeting and test setup. Your server evaluates the same static artifact itself, so Bunting still runs no evaluation service and the admin stays out of the read path.

## DD-005: Type safety via build-time codegen

**Decision.** Flag access is strongly typed through build-time codegen plugins that generate accessors from the bundled seed config. Flag keys are `namespace/snake_case` in the artifact; generated accessors become camelCase properties under nested namespaces (for example, `store/use_new_paywall_design` becomes `store.useNewPaywallDesign`).

**Why.** String-based flag access compiles with any key, including typos, and a mistyped key silently returns the default value at runtime: a hard-to-detect bug. Generated accessors catch key errors at compile time and make the full flag set discoverable through autocomplete.

**Costs.**

- The generated accessors are only as current as the bundled seed. A flag added in the admin isn't available through the typed API until the seed is refreshed and the project rebuilt.
- The string-based API remains available for dynamic access where codegen isn't practical.
- Codegen is lenient: a missing or unreadable seed produces a fallback file with no typed accessors, so string-based access still compiles, and a flag codegen can't type is skipped with a warning. The exceptions fail the build, because silently dropping a flag would be worse: two flags that map to the same generated identifier, or, in the Swift SDK, a flag name that collides with a member of `Bunting` or `BuntingPaths`.

## DD-006: Platform-native SDKs

**Decision.** Bunting ships native client SDKs rather than one cross-platform abstraction: Swift for Apple platforms (iOS 18+, macOS 15+, watchOS 11+, tvOS 18+, visionOS 2+) and Kotlin for Android (minSdk 26).

**Why.** Cross-platform layers force lowest-common-denominator design. A native SDK uses platform primitives directly: on Apple platforms, the Keychain for device identity, `SecKeyVerifySignature` for JWS verification, `@Observable` for SwiftUI reactivity, and Swift Package Manager plugins for codegen; on Android, a pure-JVM core with an Android binding, Jetpack Compose debug screens, and a Gradle codegen plugin.

**Costs.**

- Other clients (web, cross-platform frameworks) have no SDK. The shared contract (artifact format, bucketing, verification) must be kept in parity across two implementations, which the conformance vectors enforce.
- The admin is platform-agnostic (a Next.js web app), so the flag authoring workflow is shared. Only the client SDKs are platform-specific.

## DD-007: Deterministic SHA-256 bucketing

**Decision.** Rollout and A/B test assignment hashes a per-test or per-rollout salt together with the device's local identifier using SHA-256 and maps the result to a bucket from 1 to 100. The exact algorithm is in the [config artifact reference](../reference/config-artifact.md#bucketing). The admin generates each salt randomly when a test or rollout is created, and nothing can change it afterwards.

**Why.** Deterministic bucketing means the same device always lands in the same bucket for a given salt, which a consistent experience across sessions and restarts requires, and it needs no server. SHA-256 distributes evenly, and using a 64-bit slice of the digest keeps the modulo bias negligible.

**Cross-implementation parity.** Both SDKs and the admin's reference implementation use the same 64-bit form, and the conformance vectors pin it. An earlier admin implementation read only the first 4 bytes and disagreed with the SDKs; that has been fixed.

**Salt immutability.** Changing a salt reassigns every user, breaking experiment integrity. The admin generates the salt at creation and no API accepts a new one. See [Bucketing & Evaluation](bucketing-and-evaluation.md).

## DD-008: Multi-tenancy via user-defined app identifiers

**Decision.** App identifiers are user-defined strings, independent of bundle IDs and package names. A single admin instance manages multiple apps, each with its own flags, tests, rollouts, signing keys and fetch policy. All apps publish to one instance-wide S3 bucket, namespaced by app identifier (`<app_identifier>/config.json`).

**Why.** Most operators run one admin instance for several apps (a consumer app, its Android counterpart, internal tools). One instance per app would multiply operational overhead with no benefit. User-defined identifiers also decouple the artifact from bundle IDs, so one config can serve several builds or platforms (for example, debug and release builds, or the iOS and Android versions of one product). The identifier can't be changed after the app is created, because shipped apps fetch from a path derived from it; updating or deleting an app is admin-only.

**Costs.**

- Storage is instance-wide, not per app: publishing to different buckets or providers per app isn't supported.
- App identifier collisions across admin instances are the operator's responsibility. There is no global namespace.

## DD-009: Separate code repositories with a single documentation site

**Decision.** The admin ([Bunting-Admin](https://github.com/BenjaminBriggs/Bunting-Admin)), the Swift SDK ([Bunting-Swift](https://github.com/BenjaminBriggs/Bunting-Swift)) and the Android SDK ([Bunting-Android](https://github.com/BenjaminBriggs/Bunting-Android)) are independent repositories. Product documentation, including the cross-cutting architecture, concepts, artifact spec and security model, lives in one place: this site, built from [Bunting-Documentation](https://github.com/BenjaminBriggs/Bunting-Documentation). Code repositories keep only a short README, contributor notes, a changelog and generated API reference.

**Why.** The admin and SDKs have independent release cycles and different tech stacks, and can have separate owners. Separate repos keep versioning, CI and contribution scope clear. But the config artifact format, security model and bucketing algorithm are shared contracts; giving each fact exactly one home prevents duplication and contradiction between repos. The executable form of the contract lives with the admin, as the [conformance bundle](../contributing/codebase-overview.md#how-the-repositories-connect) that both SDKs vendor.

**Costs.**

- Contributors must be aware of several repos to understand the full system. The [codebase overview](../contributing/codebase-overview.md) maps them.
- Changes to the shared contract (artifact schema, bucketing, bootstrap format) need coordinated updates across the code repos and this site; see [Changing the Wire Contract](../contributing/changing-the-contract.md).

## DD-010: Cache re-verification and honest signature status

**Decision.** When loading from the on-disk cache, the SDK re-verifies the stored JWS over the exact cached bytes. A missing or failing signature deletes the cache and falls through to the bundled seed. `signatureVerified` is `true` only when the active config was verified in the current process: after a fresh fetch or a successful cache re-verification. The bundled seed always reports `signatureVerified: false`; a separate config-source property distinguishes fetched, cached and seed configs. Both SDKs behave this way.

**Why.** A cached config verified at its last fetch could be tampered with on disk between processes; re-verifying on load closes that window. Reporting `false` for the bundled seed accurately reflects that the SDK performed no cryptographic check in this process. The seed's integrity is established when it's fetched (the tooling verifies before writing the file) and afterwards by the app's code signature, a different trust chain the SDK can't inspect at runtime.

**Consequences.** A corrupted or tampered cache resets to the seed. The signature-verification event reports every downloaded config; for a cache load, only the Swift SDK reports it, and only when the cached signature fails to verify (see [Swift](../developers/swift/advanced.md) and [Android](../developers/android/advanced.md) events). Callers must not treat `signatureVerified == false` as an error; the seed case is expected.

## DD-011: Tolerant decoding with a strict header

**Decision.** The v1 wire contract is tolerant: one bad flag, variant, condition, test or rollout never rejects the whole artifact. A flag that can't be decoded is skipped (its reads return the call-site default), a malformed variant or condition never matches, and unknown keys are ignored everywhere. Values are decoded by the flag's declared type, never by their JSON shape. Only the header is strict: invalid JSON, a `schema_version` other than 1 or another [header error](../reference/config-artifact.md#header-and-schema-version) rejects the artifact. The admin's reference decoder defines these rules, and the admin refuses to publish anything an SDK would have to skip.

**Why.** Apps in the field run old SDK versions for years. Tolerance lets the format grow by adding fields without breaking them, and keeps one mistake from taking out every flag. Refusing at publish time means the tolerance is a safety net for older SDKs and hand-built artifacts, not a way for the admin to ship broken data.

**Costs.**

- A breaking change needs a new `schema_version`, which older SDKs reject outright.
- Silent skipping can hide a problem from a developer reading flags; the debug screens and the publish-time check are how it surfaces.

The rules are in [Decoding rules (v1 contract)](../reference/config-artifact.md#decoding-rules-v1-contract).

## DD-012: Archive before delete

**Decision.** A flag that has been published can't be deleted directly. It must be archived, which keeps it in the artifact marked `deprecated: true`, and published at least once in that state. Only then can it be deleted. A flag that was never published can be deleted straight away, and unarchiving is always allowed.

**Why.** Shipped builds contain generated accessors for every flag in their seed. Removing a flag from the artifact without warning would silently drop those builds back to their compiled defaults. The deprecated stage gives developers a signal (generated accessors for archived flags carry a deprecation annotation) and an app release cycle before the flag disappears.

**Costs.** Retiring a flag takes at least two publishes.

## Related pages

- [Architecture](architecture.md): how the components fit together
- [Security Model](security-model.md): signing, verification and the threat model
- [Bucketing & Evaluation](bucketing-and-evaluation.md): the algorithms these decisions pin
- [Config artifact reference](../reference/config-artifact.md): the schema the contract freezes
