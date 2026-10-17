# Security Model

Bunting distributes feature flag configuration as a static JSON file served from a CDN. Because the artifact passes through infrastructure the SDK cannot trust (CDN edges, object storage, operator-controlled servers), authenticity must be verified independently of the transport. The SDK does this with a detached cryptographic signature computed over the exact artifact bytes before distribution.

!!! note "Artifact signing is not admin login"
    This page covers how published artifacts are signed and verified. Who can sign in to the admin and publish is a separate system (NextAuth, with ADMIN and DEVELOPER roles); see [Authentication](../developers/admin/authentication.md).

Three properties drive every decision below:

- **Offline verification**: the SDK must be able to verify a signature without a network request to a key server. Public keys are embedded in the app at build time.
- **Fallback-not-fail**: a verification failure or network outage must never block flag evaluation. The SDK falls back through progressively older data rather than blocking the app.
- **Zero-downtime key rotation**: rotating signing keys must not require all in-field builds to update before the new key is used. The SDK supports multiple embedded public keys simultaneously.

## Artifact signing

### What is signed

The admin signs the exact UTF-8 bytes of `config.json` as written: no whitespace normalization, no canonicalization. The SDK can therefore re-verify by hashing the same bytes it fetched, without any transformation.

### Algorithm

Signatures use **RS256** (RSASSA-PKCS1-v1_5 with SHA-256) with detached content (RFC 7797 `b64: false`). The compact form is `header..signature`; the payload field is empty. The signing input is:

```text
BASE64URL(protected header) || "." || <raw UTF-8 bytes of config.json>
```

The JWS protected header must include:

```json
{
  "alg": "RS256",
  "kid": "<key-identifier>",
  "b64": false,
  "crit": ["b64"]
}
```

`b64: false` marks the payload as unencoded (RFC 7797); `crit` flags it as a must-understand extension. The `kid` value is a stable string (e.g., `"v1"`, `"2026-01"`) that identifies which public key should be used for verification; it is set when the signing key is generated in the admin.

### Signature delivery

The default transport is **`config.json.sig`**: a sibling object at the same path as `config.json`, containing the compact JWS string. The SDK always falls back to fetching it, so this path works unmodified against raw S3 or MinIO with no CDN in front.

An operator's CDN can optionally inject the same compact JWS as an **`x-bunting-signature` HTTP header** on the `config.json` response. Nothing in the default publish pipeline produces this header; when present it saves the SDK a second HTTP request. The SDK checks for it first and falls back to fetching `config.json.sig` when it's absent.

## Verification on device

### Embedded public keys

The SDK never fetches public keys at runtime. On Apple platforms, keys are embedded in `BuntingConfig.plist` in the app bundle as `kid`/PEM pairs; on Android they ship in the `bunting_config.json` bootstrap asset. Each PEM is an RSA-2048 public key in SPKI format (the standard `-----BEGIN PUBLIC KEY-----` header).

### Verify, then decode, then cache

1. Obtain the compact JWS: check the `x-bunting-signature` response header first; if absent, fetch `config.json.sig` from the same path.
2. Parse the protected header and reject the JWS outright if `alg` is not `RS256`, `b64` is not `false`, or `crit` is not exactly `["b64"]`. This strict check rejects any JWS that doesn't match the exact detached-signature shape the admin produces, even if the signature itself would otherwise verify.
3. Read the `kid` from the protected header and find the matching public key in the embedded set.
4. Construct the signing input from the fetched bytes and verify the RS256 signature over it.
5. If valid, write the config and the compact JWS to the last-known-good cache, then decode and use it. Decoding is tolerant: one bad flag or variant is skipped rather than rejecting the whole config (see the [decoding rules](../reference/config-artifact.md#decoding-rules-v1-contract)).
6. If invalid (signature mismatch, unknown `kid`, malformed JWS, or a header that fails the strict check), discard the fetched artifact and proceed to the fallback chain.

The SDK never applies a fetched configuration that fails verification. Failures are surfaced through the SDK's events delegate/listener for logging and monitoring.

**Cache re-verification.** When loading from the persisted cache on a subsequent launch, the SDK reads the cached signature and re-verifies it over the cached bytes using the same steps. A missing or failing signature deletes both cache files; the SDK falls through to the bundled seed. This closes the window in which a cached config could be tampered with on disk between processes.

**Bundled seed.** The seed JSON embedded in the app is not re-verified at runtime. Its integrity is established at seed-download time (the fetch tooling verifies the JWS before writing the file) and it is subsequently protected by the app's code signature. The SDK reports `signatureVerified` as `false` when the bundled seed is the active configuration, because no cryptographic check happened in the current process.

## Key rotation

Because public keys are embedded in shipped app bundles, rotation requires coordination between the admin publish cycle and app releases.

### Why long-lived keys

Keys are designed to last one year or more. This minimizes the rotation window during which in-field apps carrying only the old key would reject configs signed with a new key. It is not a weakness: the threat model is tampering with CDN-served artifacts, not key compromise through sustained access to the signing infrastructure.

### Key states

Each app's signing keys are in one of three states:

| State | Signs publishes | In downloaded bootstrap files |
|---|---|---|
| `ACTIVE` | Yes (exactly one per app) | Yes, listed first |
| `STANDBY` | No | Yes |
| `RETIRED` | No | No |

Every app is created with an `ACTIVE` and a `STANDBY` key, and the admin mints a fresh standby whenever an app has none, so every bootstrap file you download already trusts the next key. A retired key can never become active again, and only retired keys can be deleted.

### Planned rotation

1. Activate the standby key in the admin. It signs from the next publish; the old key becomes standby and stays trusted, so builds already in the field keep verifying.
2. The admin mints a new standby key. Download a fresh bootstrap file and ship it in your next app release as usual.
3. Retire the old key once no supported build still depends on it alone.

### Compromised key

Retire the compromised key, activate the standby key, and publish. Every build shipped since the standby key was minted verifies the new signatures straight away. Then ship builds with a fresh bootstrap file. Builds in the field that still trust the compromised key cannot be revoked remotely, so they stay exposed to a forged config until they update.

!!! warning
    Never retire a key that in-field builds rely on as their only trusted key. Those builds will reject every config signed with another key and keep using their cached or bundled config until they update.

### Backing up and moving keys

Admins can export a signing key as a passphrase-encrypted file and import it into an app as a standby key. Use this for an offline backup, or to move an app to another admin instance without breaking shipped builds. Deleting an app requires typing its identifier and explicitly confirming deletion of its signing keys, because builds that trust only those keys can never verify a config again.

There is no maximum number of keys. Apps can carry several simultaneously with no performance impact, since key lookup is a linear scan of a small array, done once per fetch. The operator workflow, including the step-by-step runbooks, is in [Key management](../developers/admin/key-management.md).

## Fallback chain

The SDK evaluates flags using the best available configuration it has verified, in order of preference:

1. **Freshly fetched and verified config**: fetched from CDN, signature checked.
2. **Last-known-good cache**: the most recent successfully verified config on disk. Used when the network request fails or the fetched artifact fails verification.
3. **Bundled seed JSON**: provided at build time (optional). Used when no verified cache exists.
4. **In-code defaults**: compile-time defaults baked into generated accessors. Always available, even with no network and no files on disk.

Verification failure triggers fallback, not a crash or an error state. This is intentional: a tampered or corrupt artifact is not a reason to break the feature flag system; it is a reason to not trust that particular artifact. See [Bucketing & Evaluation](bucketing-and-evaluation.md) for how the chain feeds evaluation.

## Transport security

**HTTPS.** Config fetches should go over HTTPS; use an `https://` endpoint URL in the bootstrap. The SDK does not itself reject non-HTTPS endpoints; on Apple platforms, App Transport Security blocks plaintext HTTP by default unless the app carries an explicit exception. Signature verification is the integrity boundary either way.

**No certificate pinning.** TLS pinning is not implemented. JWS signature verification is the integrity boundary: even if a CDN or network path were compromised, a tampered artifact would fail verification and the SDK would fall back to its last cached config rather than serving the attacker's data.

## Admin-side key protection

Private signing keys are RSA-2048, generated inside the admin app. They are **never** stored as plaintext and never exposed to SDK clients or included in any published artifact. Keys are encrypted at rest using one of two schemes, selected via environment variable:

- **AWS KMS** (recommended for production): `SIGNING_KEY_KMS_KEY_ID`. KMS handles audit logging and IAM-scoped access control.
- **Local AES-256-GCM** (self-hosted / development): `SIGNING_KEY_SECRET` (64 hex chars). The encryption key is derived per-write using scrypt with a random salt; rotating the secret requires re-encrypting all stored private keys before the old value is removed.

If neither variable is set, the admin refuses to generate or use signing keys. The public key PEM is stored unencrypted; it is the value you copy into the app's bootstrap. See [Key management](../developers/admin/key-management.md) for the operator runbook.

## Device identity and privacy

Each device gets a persistent UUID (stored in the iCloud Keychain on Apple platforms, with after-first-unlock accessibility). The UUID is:

- Used locally for deterministic bucketing in A/B tests and rollouts (combined with the test's salt via SHA-256).
- Scoped to your app's team via the keychain access group (or shared across your apps with a shared access group).
- **Never transmitted** to the admin, the CDN, or any external system.

Bucketing is entirely on-device, so the server never learns which user is in which test group. See [Bucketing & Evaluation](bucketing-and-evaluation.md).

## What the signing model does not protect

- **Confidentiality.** `config.json` is a public artifact served from a CDN. Do not put secrets, PII, or sensitive business logic in flag configurations.
- **Access control on the admin.** Who can publish configurations is governed by the admin's authentication and role system, not by artifact signing. See [Authentication](../developers/admin/authentication.md).
- **Real-time revocation.** There is no mechanism to invalidate a config already verified and cached on a device. The fallback chain means a device may use a cached config for up to the hard TTL (default: 7 days) before it is forced to re-fetch.
- **Replay.** Signatures have no expiry, and `config_version` is not checked for monotonicity. An attacker who controls the CDN or object storage layer can replay any previously signed artifact indefinitely; the SDK verifies it successfully and accepts it, even after a newer config has been published. This is a standard limitation of offline signature verification: there is no online authority for the SDK to ask "is this still current?" Short cache TTLs and key rotation bound the window of exposure but do not eliminate it.
