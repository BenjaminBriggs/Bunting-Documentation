# Security Model

Bunting distributes feature flag configuration as a static JSON file served from object storage, normally behind a CDN. That path passes through infrastructure the SDK can't trust (CDN edges, object storage, the network), so the SDK verifies authenticity independently of the transport: every artifact carries a detached signature over its exact bytes, checked on the device against public keys built into the app.

This page is the threat model: what Bunting protects, where the trust boundaries are, what signing guarantees, and what it doesn't. The operator procedures (generating, protecting, rotating and recovering keys) are in [Signing Keys & Security Operations](../developers/admin/key-management.md). The byte-level signature format is in the [config artifact reference](../reference/config-artifact.md#location-and-signature).

!!! note "Artifact signing is not admin login"
    This page covers how published artifacts are signed and verified. Who can sign in to the admin and publish is a separate system, with ADMIN and DEVELOPER roles; see [Authentication & Access Control](../developers/admin/authentication.md).

Three properties drive every decision below:

- **Offline verification**: the SDK verifies a signature without asking any server. Public keys are embedded in the app at build time.
- **Fallback, not failure**: a verification failure or network outage never blocks flag evaluation. The SDK falls back to older verified data instead.
- **Rotation without breaking shipped builds**: the SDK trusts several public keys at once, so the admin can switch signing keys without stranding apps already in the field.

## What's being protected

| Asset | Why it matters | Where it lives |
|---|---|---|
| Private signing keys | Whoever holds one can produce configs that apps trust | Admin database, encrypted at rest |
| Config integrity | A forged config could switch features on or off, or feed apps arbitrary flag values | In transit and on CDN, object storage and device disk |
| Publish authority | Only authorized people should decide what apps receive | The admin's authentication and roles |
| Device identity | Used for bucketing; shouldn't become a tracking identifier | On the device only |

## Trust boundaries

```text
 TRUSTED                        UNTRUSTED                       TRUSTED (once built)
 ┌──────────────────────┐       ┌──────────────────────┐       ┌──────────────────────────┐
 │ Admin + PostgreSQL   │       │ Object storage (S3)  │       │ App binary (code-signed) │
 │ - private keys       │ sign  │ CDN edges            │ fetch │ - embedded public keys   │
 │   (encrypted)        │──────►│ Network path         │──────►│ - bundled seed config    │
 │ - publish authority  │       │ (anyone here can     │       │ SDK verifies every       │
 │   (ADMIN role)       │       │  alter bytes)        │       │ fetched or cached config │
 └──────────────────────┘       └──────────────────────┘       └──────────────────────────┘
```

- **The admin is trusted.** It holds the private keys and decides what gets signed. Anyone who controls the admin server, its database together with the key-encryption secret, or an ADMIN account can publish configs every app will accept.
- **Storage, CDN and network are untrusted for integrity.** Bunting assumes anyone on that path can change, replace or withhold bytes. Signing is what makes this safe; HTTPS is recommended but isn't the integrity boundary.
- **The app binary is trusted.** The public keys in the bootstrap file and the optional bundled seed are protected by the platform's code signing, not by Bunting.
- **The device's disk is re-checked.** The SDK re-verifies its cached config every time it loads it.

## Threats and mitigations

| Threat | What happens |
|---|---|
| Artifact modified on the CDN, in storage or in transit | Signature check fails. The SDK discards the download and keeps its current config. |
| Signature swapped, or signed by an unknown key | No embedded key matches the `kid`, or the signature doesn't verify. Discarded. |
| Algorithm or header tricks (`alg: none`, HMAC with a public key, an encoded payload) | The SDK accepts only the exact header shape the admin produces (see below). Anything else is rejected before any key is used. |
| Cached config edited on the device's disk between launches | Re-verified on load; a failing cache is deleted and the SDK falls back to the seed. |
| Malformed or hostile JSON inside a validly signed config | The decoder is tolerant: one bad flag, test or rollout is skipped rather than crashing or rejecting the whole config ([decoding rules](../reference/config-artifact.md#decoding-rules-v1-contract)). |
| CDN withholds updates, or serves errors | The SDK keeps its last verified config indefinitely. Updates stop, but nothing breaks. |
| Unauthorized person publishes | Publishing requires an authenticated ADMIN in the admin. Not a signing concern; see [Authentication & Access Control](../developers/admin/authentication.md). |
| Private signing key leaked | Not mitigated by signing. Recovery means switching to an uncompromised key and shipping new builds; see [Respond to a suspected compromise](../developers/admin/key-management.md#respond-to-a-suspected-compromise). |
| An older signed config served again (replay) | **Not prevented.** See [What the signing model does not protect](#what-the-signing-model-does-not-protect). |

## Signature delivery

The admin publishes the signature as a sibling object, `config.json.sig`, next to `config.json`. That works against plain object storage with nothing in front. A CDN can also copy the signature into an `x-bunting-signature` header on the `config.json` response, which saves the SDK a second request; it's an optimization, not a security feature. Either way the SDK verifies the same compact JWS over the same bytes. The object layout and headers are specified in the [config artifact reference](../reference/config-artifact.md#location-and-signature).

## Verification on device

### Embedded public keys

The SDK never fetches public keys at runtime. The app's bootstrap file carries them as `kid`/PEM pairs: `BuntingConfig.plist` in the bundle on Apple platforms, the `bunting_config.json` asset on Android. Each is an RSA public key of at least 2048 bits in SPKI format. A bootstrap file downloaded from the admin lists every key that isn't retired, including a standby key, so builds already trust the next signing key before it's used.

### Verify, then decode, then cache

1. **Get the signature.** The SDK uses the `x-bunting-signature` header on the `config.json` response if a CDN supplies one, and otherwise fetches the sibling `config.json.sig`. No signature means the fetch fails verification.
2. **Check the header shape strictly.** The JWS protected header must have `alg` `RS256`, `b64` `false`, and `crit` exactly `["b64"]`. Anything else is rejected outright, even if the signature itself would verify.
3. **Find the key.** The `kid` in the header must match one of the embedded public keys.
4. **Verify** the RS256 signature over the exact bytes received, never over a re-serialization.
5. **If valid**, decode the config, write the signature and the config to the on-disk cache, and use it.
6. **If not**, discard the download. The active config and the cache are left untouched.

The SDK never applies a fetched config that fails verification. Failures are reported through the SDK's events delegate (Swift) or listener (Android), so apps can log and monitor them.

**Cache re-verification.** When the SDK loads its cache at launch, it re-verifies the cached signature over the cached bytes using the same checks. A missing or failing signature deletes the cache, and the SDK falls back to the bundled seed.

**Bundled seed.** The optional seed config embedded in the app isn't verified at runtime. Its integrity comes from build time (the fetch tooling verifies the signature before writing the seed file) and from the app's code signature afterwards. While the seed is active, the SDK reports `signatureVerified` as `false`, because no check happened in the current process.

The same shared verifier implements these checks in each SDK and in its command-line tool: [`BuntingVerify`](https://github.com/BenjaminBriggs/Bunting-Swift/tree/main/Sources/BuntingVerify) on Apple platforms and [`bunting-verify`](https://github.com/BenjaminBriggs/Bunting-Android/tree/main/bunting-verify) on Android.

## Fallback chain

The SDK evaluates flags using the best configuration it has, in this order:

1. **The freshly fetched and verified config.**
2. **The last-known-good cache**: the most recent verified config on disk, re-verified at launch. Used when a fetch fails or a download fails verification.
3. **The bundled seed** (optional), shipped in the app at build time. Used when there's no valid cache.
4. **Call-site defaults**: the default passed to each flag read, or baked into the generated accessors. Always available.

A verification failure triggers fallback, not a crash or an error state. A tampered or corrupt artifact isn't a reason to break the app; it's a reason not to trust that artifact. See [Bucketing & Evaluation](bucketing-and-evaluation.md#where-the-config-comes-from) for how the chain feeds evaluation.

## Key rotation

Each app has its own signing keys. Exactly one is **active** and signs every publish; **standby** keys are trusted by apps but don't sign; **retired** keys are dropped from new bootstrap files and can never sign again. Every app gets an active and a standby key when it's created.

Keys are designed to last a year or more. Because the trusted keys are compiled into each build, changing which key an app trusts always takes an app update; that's the price of offline verification. The standby key makes the common case painless: switching the active key to a standby that shipped builds already trust keeps every build verifying.

The step-by-step procedures for [planned rotation](../developers/admin/key-management.md#planned-rotation), [export and import](../developers/admin/key-management.md#export-and-import-keys) and [compromise response](../developers/admin/key-management.md#respond-to-a-suspected-compromise) are in the key-management guide.

### Admin-side key protection

Private keys are generated inside the admin and are never stored as plaintext, sent to SDK clients, or included in any artifact. They're encrypted at rest with AWS KMS or with a local secret, and the admin refuses to generate or use keys if neither is configured. Only ADMIN users can manage keys. See [Protect private keys at rest](../developers/admin/key-management.md#protect-private-keys-at-rest).

## Transport security

**HTTPS.** Use an `https://` endpoint URL in the bootstrap. The SDKs don't reject plain HTTP themselves, but the platforms block it by default (App Transport Security on Apple platforms, cleartext restrictions on Android 9 and later) unless the app adds an exception. Either way, signature verification is the integrity boundary.

**No certificate pinning.** TLS pinning isn't implemented. It isn't needed for integrity: a tampered artifact fails verification wherever it was changed.

## Device identity and privacy

Each install has a random identifier used only for bucketing in tests and rollouts:

- **Apple platforms**: a UUID stored as a Keychain item on the device, readable after first unlock. It isn't synchronized through iCloud. An app can pass a shared Keychain access group so apps from the same team share one identifier.
- **Android**: a UUID stored in a file in the app's private data directory. Whether it survives a reinstall depends on the app's Android backup settings.

The identifier never leaves the device: config fetches are plain requests that carry no identifier or targeting context, and the [config fingerprint](../reference/config-fingerprint.md) records which path each flag took, not the identifier or the device's context. Because bucketing happens entirely on the device, the server never learns which user is in which test group. See [Bucketing & Evaluation](bucketing-and-evaluation.md).

## What the signing model does not protect

- **Confidentiality.** `config.json` is a public file. Anyone who knows the URL can read every flag, test and rollout in every environment. Don't put secrets, personal data or sensitive business logic in flag values or descriptions.
- **The admin itself.** Signing proves a config came from your admin; it says nothing about whether the person who published it should have. That's the job of [authentication and roles](../developers/admin/authentication.md).
- **Replay of older configs.** Signatures don't expire, and the SDK doesn't check that `config_version` only moves forward. Anyone who controls the CDN or bucket can serve any config ever signed by a key the app trusts, including one from before a kill switch was flipped, and the SDK accepts it. The hard TTL doesn't help: it forces a full download, which the attacker controls. Retiring the signing key in the admin doesn't help builds already shipped either, because they keep trusting the keys compiled into them. A build stops accepting a replayed config only when it no longer trusts the key that signed it, which takes an app update.
- **Revocation.** There's no way to invalidate a config already cached on a device, or a public key already compiled into a build. A device keeps its cached config until a newer verified one arrives, however long that takes.
- **Cross-app substitution when keys are shared.** The SDK doesn't compare the artifact's `app_identifier` with its own. Keys are per app, and an instance refuses to import key material it currently holds, so this matters only if one key ends up trusted by two apps: apps on different Bunting instances, or a key exported, deleted and imported into another app on the same instance. Then each app accepts the other's configs.
- **A compromised device.** Someone with control of the device or the app process (a jailbroken or rooted device, a debugger, a modified binary) can change any flag value. Bunting protects configs in transit and at rest, not the app's runtime.

These limitations are also listed in the [config artifact reference](../reference/config-artifact.md#known-limitations).
