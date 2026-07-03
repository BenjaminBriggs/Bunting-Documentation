# Concepts

Bunting is a self-hosted feature flag and rollout system with no server-side evaluation. All flag decisions happen on-device, using a signed JSON artifact that the admin publishes to a CDN or object storage. There is no evaluation API in the request path: once a client holds a verified config, every flag read is a local, synchronous lookup.

This page explains how the whole system fits together. The other pages in this section go deeper on the domain model, the evaluation algorithm, the security model, and the reasoning behind the design.

## The pipeline: author → sign → publish → fetch → verify → evaluate

Bunting's life cycle is a one-way pipeline from the admin to the device:

1. **Author**: flags, variants, tests, and rollouts are created and edited in the web admin.
2. **Generate and validate**: on publish, the admin assembles database state into a `ConfigArtifact` JSON document and checks it for blocking errors (missing environment defaults, type mismatches) before anything is signed.
3. **Version**: each publish gets a `YYYY-MM-DD.N` version, with `N` resetting daily.
4. **Sign**: the admin signs the exact UTF-8 bytes of `config.json` with a detached JWS (RS256, `b64: false`). See [Security Model](security-model.md).
5. **Publish**: `config.json` and `config.json.sig` are uploaded to S3-compatible object storage, served through a CDN.
6. **Fetch**: the SDK downloads the artifact opportunistically: rate-limited, with ETag / `If-None-Match` conditional requests and a hard TTL.
7. **Verify**: the SDK verifies the signature offline, using public keys embedded in the app at build time. A tampered or unsigned artifact is rejected.
8. **Evaluate**: a stateless evaluator resolves each flag locally: override → first matching variant → environment default.

```text
┌─────────────────────────────────────────────────┐
│  Admin (browser + Next.js backend)              │
│                                                 │
│  1. Author  ─── flags / rules / tests           │
│  2. Generate ── DB rows → ConfigArtifact JSON   │
│  3. Validate ── blocking errors + warnings      │
│  4. Version ─── YYYY-MM-DD.N (resets daily)     │
│  5. Sign ────── detached JWS (RS256, b64:false) │
│  6. Publish ─── config.json → S3 / object store │
│                 config.json.sig → S3            │
└───────────────────────┬─────────────────────────┘
                        │  HTTPS (CDN / S3)
                        ▼
┌─────────────────────────────────────────────────┐
│  CDN / Object storage                           │
│  config.json + config.json.sig + ETag           │
│  (CDN may inject x-bunting-signature header)    │
└───────────────────────┬─────────────────────────┘
                        │  conditional GET
                        ▼
┌─────────────────────────────────────────────────┐
│  Client SDK (on-device, Swift or Kotlin)        │
│                                                 │
│  7. Fetch ─── rate-limited, ETag /              │
│               If-None-Match, hard TTL           │
│  8. Verify ── check x-bunting-signature header; │
│               if absent, fetch config.json.sig; │
│               RS256 verified offline against    │
│               public keys embedded in the app   │
│  9. Cache ─── atomic write of config +          │
│               signature; re-verified on the     │
│               next launch                       │
│ 10. Evaluate  first-match-wins variants,        │
│               memoized hot path                 │
└─────────────────────────────────────────────────┘
```

Publishing is an explicit human action that produces a new immutable version; there is no real-time update path. Clients pick up new config on their next successful fetch. See [Publishing](../dashboard/publishing.md) for the workflow.

## Component responsibilities

### The admin

The admin is a Next.js web application backed by PostgreSQL. It owns authoring, validation, signing, and publishing:

- **Config generation** assembles the artifact from database state: flags, variants, tests, rollouts.
- **Validation** blocks a publish that would produce a broken artifact.
- **Signing** produces a detached compact JWS over the exact bytes of `config.json`; private signing keys never leave the admin backend.
- **Publishing** uploads the artifact and its signature to one instance-wide S3 bucket, namespaced by app identifier.
- **Preview bucketing** reproduces the SDK's bucketing algorithm byte-for-byte, so what the admin previews matches what devices will do.
- **Audit trail**: every publish records version, changelog, publisher, and diff.

A single admin instance can manage multiple apps. App identifiers are user-defined strings, independent of bundle IDs, so one config can serve multiple builds of the same product.

### The CDN / object storage layer

The distribution layer is deliberately dumb: it serves two static files (`config.json` and `config.json.sig`) with ETags. Because artifacts are immutable and signed, they can be cached aggressively at the edge with no origin load and no trust placed in the transport. A CDN can optionally inject the signature as an `x-bunting-signature` response header to save clients one request.

### The SDKs

The Swift SDK ([BenjaminBriggs/Bunting-Swift](https://github.com/BenjaminBriggs/Bunting-Swift)) targets iOS 18+, macOS 15+, watchOS 11+, tvOS 18+, and visionOS 2+; the Android SDK ([BenjaminBriggs/Bunting-Android](https://github.com/BenjaminBriggs/Bunting-Android)) targets minSdk 26. Both are responsible for:

- **Fetching** the artifact with rate limiting, ETag caching, and a hard TTL.
- **Verifying** the detached JWS offline against public keys embedded in the app bundle at build time.
- **Caching** the verified config atomically to disk, and re-verifying the cached bytes on the next launch.
- **Evaluating** flags locally: developer override first, then variants in ascending order (first match wins), then the environment default.
- **Identity**: a locally stored device UUID used for deterministic bucketing; it is never transmitted anywhere.
- **Codegen**: build-time plugins generate strongly-typed accessors from a bundled seed config (`store/use_new_paywall_design` → `store.useNewPaywallDesign`).

## The fallback cascade

If a fetch or verification step fails, the SDK falls back in order:

1. **Disk cache**: the last successfully verified config written to disk.
2. **Bundled seed**: a seed config shipped inside the app at build time (optional).
3. **Codegen defaults**: static default values compiled into the generated accessors.

The app always evaluates flags against something; a network failure or a tampered artifact never blocks a flag read.

## Why the system is shaped this way

- **Offline-first**: every fetch is opportunistic and flag reads never block on I/O, which removes a whole category of production incidents in poor-connectivity environments.
- **Static signed distribution**: an immutable versioned file means global CDN caching, a full audit trail per publish, no real-time update path for an attacker to exploit, and rollback by re-publishing an older artifact.
- **No server-side evaluation**: no per-request latency, no evaluation service to scale, and zero marginal cost per client.
- **Offline verification**: public keys ship in the app, so authenticity does not depend on trusting the CDN or reaching a key server.

The full rationale, including trade-offs, is in [Design Decisions](design-decisions.md).

## In this section

- [Flags, Variants & Environments](flags-and-variants.md): the domain model, covering flag types, the environment-first structure, and the three variant kinds.
- [Bucketing & Evaluation](bucketing-and-evaluation.md): deterministic bucketing, evaluation precedence, and the config fallback chain.
- [Security Model](security-model.md): artifact signing, offline verification, key rotation, and the threat model.
- [Design Decisions](design-decisions.md): what was decided, why, and what it costs.

For the byte-level artifact schema, see the [config artifact reference](../reference/config-artifact.md).
