# Design Decisions

An ADR-style digest of Bunting's key architectural choices: what was decided, why, and what it costs. For how the pieces fit together, see the [architecture overview](index.md).

## DD-001: Offline-first architecture

**Decision.** All flag evaluation happens locally on-device. Network failures must never block a flag read. A fallback cascade (disk cache → bundled seed → in-code defaults) guarantees the SDK always has a value to return.

**Why.** Mobile apps operate in environments with intermittent or no connectivity. Making flag reads contingent on network availability would introduce a new category of production incidents and require every call site to handle async failure. Offline-first removes that class of risk entirely.

**Costs.**

- Config changes do not propagate instantly. Apps see new flags only after a successful fetch, which is rate-limited (default: 6-hour minimum interval). This is intentional: it decouples publishing from rollout and prevents thundering-herd traffic spikes on config endpoints.
- The bundled seed can become stale. Developers must keep it reasonably up to date using the fetch tooling ([Swift](../developers/swift/codegen.md), [Android](../developers/android/codegen.md)).

## DD-002: Static signed distribution

**Decision.** Publishing produces an immutable, versioned `config.json` artifact (versions look like `YYYY-MM-DD.N`), uploaded to S3-compatible object storage and served via CDN. There is no real-time API, no flag-evaluation endpoint, and no server-side state queried at flag-read time.

**Why.** Static artifacts can be cached aggressively at CDN edges worldwide, with zero per-request origin load regardless of install count. Immutability and explicit versioning make every published state auditable and rollback trivial (re-publish a prior artifact). A server-side evaluation API would add latency, origin scaling requirements, and a network dependency on every flag read, all of which the static model avoids.

**Costs.**

- No sub-second flag updates. If a flag must be disabled immediately, a new publish is required and propagation still depends on each client's next refresh window.
- Operators are responsible for fronting S3 with a CDN. The admin uploads directly to S3; CDN configuration is out of scope for v1.

**Alternatives considered.** A real-time evaluation API (rejected: adds a server dependency and latency on the hot path); WebSocket push (rejected: complexity without meaningful benefit given the acceptable staleness window).

## DD-003: Security through offline signature verification

**Decision.** Every published config is signed using detached JWS (RS256, RFC 7797 `b64: false`). The publisher writes `config.json` and `config.json.sig`; a CDN may optionally inject the signature as an `x-bunting-signature` header to save one request. Public keys (identified by `kid`) are embedded in the app at build time. The SDK verifies signatures offline; any config that fails verification is rejected and the SDK falls back to the last-known-good cache. Multiple public keys are supported so keys can rotate without an app update.

**Why.** Config artifacts are static files on a public CDN, so they have no transport-layer access control. Cryptographic signing is the only way to ensure an artifact came from the legitimate admin and has not been tampered with in transit or at rest. Offline verification using embedded keys avoids a runtime key-fetch that could itself be attacked or fail. Using RS256 with a `kid` header makes key rotation auditable.

**Costs.**

- Long-lived RSA keys (1+ year validity recommended) mean a compromised private key has a long blast radius. Mitigation is rotation: add the new public key alongside the old one, ship an app update, then retire the old key after sufficient adoption.
- Private signing keys must be encrypted at rest in the admin backend (AWS KMS or local AES-256-GCM). This adds operational complexity for self-hosters.
- Signing is over the exact UTF-8 bytes of `config.json` with no normalization. The admin must write and sign the same byte sequence it uploads; any re-serialization after signing invalidates the signature.

Full details in the [Security Model](security-model.md).

## DD-004: No server-side flag evaluation

**Decision.** The SDK evaluates flags entirely on-device using the local cached artifact. There is no evaluation endpoint the SDK calls at flag-read time.

**Why.** Server-side evaluation adds per-request latency, requires a highly available evaluation service that scales with app traffic, and reintroduces a network dependency at flag-read time, which conflicts with the offline-first requirement. On-device evaluation using a static artifact has zero marginal cost per evaluation and works without any network.

**Costs.**

- Every device receives the full config artifact, including flag definitions for all environments. The artifact is not personalized, and flag rules must not encode secrets (by design: Bunting's security model is tamper detection, not confidentiality).
- The evaluation engine is maintained in multiple implementations (Swift and Kotlin SDKs, plus the TypeScript admin preview). Cross-SDK conformance vectors generated by the admin (bundle version `2026-10-17.2`) pin the shared contract.

## DD-005: Type safety via build-time codegen

**Decision.** Flag access is strongly typed through build-time codegen plugins that generate accessors from the bundled seed JSON. Flag keys follow `namespace/snake_case` in the artifact; generated accessors become camelCase properties under nested namespaces (e.g., `store/use_new_paywall_design` → `store.useNewPaywallDesign`).

**Why.** String-based flag access compiles silently with any key, including typos. A mistyped key silently returns the default value at runtime, a hard-to-detect bug. Generated accessors catch key errors at compile time and make the full flag set discoverable via autocomplete.

**Costs.**

- The generated accessors are only as current as the bundled seed JSON. A flag added in the admin is not accessible via the typed API until the seed is refreshed and the project rebuilt.
- The string-based API remains available for dynamic or programmatic flag access where codegen is not practical.
- Codegen never fails the build: if the seed JSON is missing or malformed, the plugin emits an empty fallback so string-based access still compiles; typed accessor paths appear only once a valid seed is present.

## DD-006: Platform-native SDKs

**Decision.** Bunting ships native client SDKs rather than a single cross-platform abstraction: Swift for Apple platforms (iOS 18+, macOS 15+, watchOS 11+, tvOS 18+, visionOS 2+) and Kotlin for Android (minSdk 26).

**Why.** Cross-platform layers force lowest-common-denominator design. A native SDK can use platform primitives directly: on Apple, Keychain for persistent device identity, `SecKeyVerifySignature` for offline JWS verification, `@Observable` for zero-boilerplate SwiftUI reactivity, and SPM for distribution.

**Costs.**

- Web and other clients cannot use the SDKs; the shared contract (artifact format, bucketing, verification) must be kept in parity across SDK implementations.
- The admin is platform-agnostic (a Next.js web app), so the flag authoring workflow is shared. Only the client SDKs are platform-specific.

## DD-007: Deterministic SHA-256 bucketing

**Decision.** Rollout and A/B test bucketing uses `SHA-256("<salt>:<localId>")`. The first 8 bytes of the digest are interpreted as a big-endian unsigned 64-bit integer; bucket = `(value % 100) + 1`, yielding 1–100. The salt is immutable once a test or rollout is published.

**Why.** Deterministic bucketing means the same device always lands in the same bucket for a given salt, which is required for a consistent user experience across sessions and restarts. SHA-256 distributes evenly across buckets, and the 64-bit range ensures good distribution with negligible collision risk.

**Cross-implementation parity.** The admin and the SDKs implement the same 8-byte/64-bit form, so admin bucket previews match on-device assignment. An earlier admin implementation read only the first 4 bytes and disagreed with the SDK for the same `(salt, localId)` pair; that has been fixed.

**Salt immutability.** Changing a salt after publishing reassigns all users to new buckets, breaking experiment integrity. The admin treats salt as immutable once a test or rollout is active. See [Bucketing & Evaluation](bucketing-and-evaluation.md).

## DD-008: Multi-tenancy via user-defined app identifiers

**Decision.** App identifiers are user-defined strings, independent of bundle IDs. A single admin instance can manage multiple apps, each with its own flags, signing keys, and fetch policy. All apps publish to one instance-wide S3 bucket, namespaced by app identifier (`<app_identifier>/config.json`).

**Why.** Most operators run one admin instance managing several apps (e.g., a consumer app, a macOS app, internal tools). Forcing one admin instance per app would multiply operational overhead with no benefit. The identifier cannot be changed after the app is created, and updating or deleting an app is admin-only. User-defined identifiers also decouple the config artifact from bundle IDs, so one config can be shared across multiple bundle IDs (e.g., debug and release builds).

**Costs.**

- Storage is instance-wide, not per-app: publishing to different buckets or providers per app is not supported.
- App identifier collisions across admin instances are the operator's responsibility. There is no global namespace.

## DD-009: Repository separation with shared documentation

**Decision.** The admin ([Bunting-Admin](https://github.com/BenjaminBriggs/Bunting-Admin)) and the SDKs ([Bunting-Swift](https://github.com/BenjaminBriggs/Bunting-Swift), [Bunting-Android](https://github.com/BenjaminBriggs/Bunting-Android)) are maintained as independent repositories, with cross-cutting documentation (architecture, concepts, artifact spec, security model) maintained at the project level rather than inside any one repo.

**Why.** The admin and SDKs have independent release cycles, different tech stacks, and can have separate owners. Separate repos make versioning, CI, and contribution scopes clear. But the config artifact format, security model, and bucketing algorithm are shared contracts; documenting them at the project level prevents duplication and contradiction between repos.

**Costs.**

- Contributors must be aware of multiple repos to understand the full system.
- Changes to the shared contract (artifact schema, bucketing algorithm, bootstrap format) require coordinated updates across repos and the shared docs simultaneously.

## DD-010: Cache re-verification and honest signature status

**Decision.** When loading from the on-disk cache, the SDK re-verifies the stored JWS over the exact cached bytes. A missing or failing signature deletes both cache files and falls through to the bundled seed. `signatureVerified` is `true` only when the active config was cryptographically verified in the current process: on a fresh fetch or a successful cache re-verification. The bundled seed always reports `signatureVerified: false`; a separate config-source property distinguishes fetched, cached, and seed configurations.

**Why.** A cached config verified at last fetch could be tampered with on disk between processes; re-verifying on load closes that window. Keeping `signatureVerified: false` for the bundled seed accurately reflects that the SDK performed no cryptographic check in this process. The seed's integrity is established at fetch time by the CLI (which verifies before writing the file) and subsequently covered by the app's code signature, a different trust chain the SDK cannot introspect at runtime.

**Consequences.** The SDK's signature-verification event fires on both fetch and cache-load verification. A corrupted or tampered cache resets silently to the seed with an event notification. Callers must not treat `signatureVerified == false` as an error condition; the seed case is expected and non-actionable.

## Related pages

- [Concepts overview](index.md): how the components fit together
- [Security Model](security-model.md): signing, verification, and rotation in depth
- [Bucketing & Evaluation](bucketing-and-evaluation.md): the algorithms these decisions pin
- [Config artifact reference](../reference/config-artifact.md): the schema the contract freezes
