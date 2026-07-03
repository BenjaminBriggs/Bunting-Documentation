# Signing Keys & Security Operations

This page is the operator's guide to the RS256 keys that sign every published `config.json`: how they are generated, how they are protected at rest, and how to rotate them safely. For *why* the signing model works this way (detached JWS, offline verification, the fallback chain), see the [Security model](../../concepts/security-model.md). Signing keys are entirely separate from admin login; that is covered in [Authentication & access control](authentication.md).

## Key lifecycle at a glance

1. **Generate**: an ADMIN creates an RSA-2048 key pair in the admin UI. The private key is encrypted before it ever touches the database.
2. **Distribute**: the public key (PEM, SPKI format) is embedded in the app bundle via the bootstrap plist (`BuntingConfig.plist`), under the `public_keys` array as a `kid`/PEM pair.
3. **Sign**: every publish signs the exact bytes of `config.json` with the active key as a detached JWS (RS256), with the key's `kid` in the protected header.
4. **Verify**: SDK clients verify offline against the embedded public keys; they never fetch keys at runtime.
5. **Rotate**: a new key is introduced alongside the old one; app updates carry both public keys during the transition.

The `kid` is a stable string (e.g. `"v1"`, `"2026-01"`) that identifies which public key verifies a given signature. It is set when the key is generated.

## Generate keys

Keys are generated inside the app using Node's `crypto.generateKeyPair` (RSA-2048, RS256). Two artifacts result:

- **Public key**: a PEM in SPKI format (the standard `-----BEGIN PUBLIC KEY-----` header, not `-----BEGIN RSA PUBLIC KEY-----`). Stored unencrypted; this is the value distributed to SDK clients via the bootstrap plist.
- **Private key**: a PKCS#8 PEM, encrypted immediately before being written to the database. It is never stored as plaintext, never exposed to SDK clients, and never included in any published artifact.

Only ADMIN users can generate and rotate signing keys; see [Roles](authentication.md#roles).

## Protect private keys at rest

Private keys are encrypted at rest using one of two schemes, selected by environment variable. If neither is set, the app refuses to generate or sign keys; there is no plaintext-at-rest mode.

### AWS KMS (recommended for production)

```bash
SIGNING_KEY_KMS_KEY_ID=arn:aws:kms:us-east-1:123456789:key/key-id
```

The app's IAM role must allow `kms:Encrypt` and `kms:Decrypt` on the key. The RSA-2048 PKCS#8 PEM is under KMS's 4 KB plaintext limit, so it is encrypted directly; no data-key envelope is needed. KMS handles audit logging and IAM-scoped access control for free.

### Local AES-256-GCM (self-hosted / development)

```bash
SIGNING_KEY_SECRET=<64 hex chars from `openssl rand -hex 32`>
```

The encryption key is derived per-write using scrypt with a random 16-byte salt. Treat this secret with the same care as a database password.

!!! warning
    Rotating `SIGNING_KEY_SECRET` invalidates all existing encrypted rows; re-encrypt them before removing the old value. Do not use this scheme in production without an external secret manager.

### Storage format

Private keys live in the `signing_keys` table (`private_key` column) as a JSON envelope:

```json
{
	"scheme": "local",
	"v": 1,
	"salt": "...",
	"iv": "...",
	"tag": "...",
	"ciphertext": "..."
}
```

or, for KMS:

```json
{ "scheme": "kms", "v": 1, "keyId": "arn:...", "ciphertext": "..." }
```

Legacy plaintext PEM rows (created before encryption was added) are accepted transparently and re-encrypted on the next write.

## Rotate keys with zero downtime

Because public keys are embedded in shipped app bundles, rotation requires coordinating the admin publish cycle with app releases. Keys are designed to be long-lived (a year or more), which minimizes the window during which in-field builds carrying only the old key would reject configs signed with a new one. The SDK supports multiple embedded public keys simultaneously; there is no maximum, and key lookup is a linear scan of a small array done once per fetch.

**Safe rotation steps:**

1. Generate a new signing key in the admin UI. It is created inactive (`isActive = false`); the old key continues signing.
2. Add the new key's `kid` and public key PEM to `BuntingConfig.plist` alongside the existing entry, and ship this app update.
3. Once the update has reached an acceptable percentage of your user base, activate the new key in the admin UI. New publishes are signed with the new key, and the `kid` in new signatures matches the new entry.
4. Builds carrying both keys verify against whichever `kid` appears in the signature; builds that only carry the old key continue to work until the old key is deactivated.
5. Deactivate the old key only after you are confident old builds are no longer in use. The old public key in shipped binaries does nothing once no signatures reference its `kid`.

**Do not:**

- **Deactivate the old key before shipping the plist update.** In-field apps carrying only the old public key will fail verification of any config signed with the new key, falling back to cached or seed data until they update.
- **Delete private keys from the database**: the app may need to re-sign historical configs.

## Respond to a suspected compromise

What a compromise means depends on which secret leaked:

**Private signing key.** Signature verification is the integrity boundary of the whole system, so a private-key holder can produce artifacts that any build embedding the matching public key will accept. Two documented limitations shape the response:

- **There is no real-time revocation.** Deactivating a key in the admin only stops *your* publishes from using it; devices trust whatever public keys are in their bundled plist, so removing trust in a compromised key requires shipping an app update whose plist omits it.
- **Replay is possible.** Signatures have no expiry and `config_version` is not checked for monotonicity, so an attacker controlling the CDN or object storage can replay any previously-signed artifact indefinitely. Short cache TTLs and key rotation bound the exposure window but do not eliminate it.

The remedy is therefore the rotation procedure above, run urgently: generate a new key, ship a plist update carrying the new key, and activate it. Note the documented trade-off: deactivating the compromised key before the update reaches your user base makes old-key-only builds fail verification and fall back to cached or seed data until they update. That fallback is safe by design ("fallback-not-fail"), but it means those builds stop receiving new configs.

**At-rest encryption secret (`SIGNING_KEY_SECRET`).** Rotate it, re-encrypting all stored private keys before removing the old value. If the secret leaked alongside database access, treat the private keys themselves as compromised and rotate them too.

!!! warning "TODO"
    The source material documents the zero-downtime rotation procedure and the revocation/replay limitations, but no dedicated incident-response runbook for a confirmed compromise (e.g. whether to accept the fallback cost and deactivate the compromised key immediately, or how to purge attacker-published artifacts from the CDN).

## Routine security operations

Beyond key handling, operators are responsible for:

| Concern | Operator responsibility |
| --- | --- |
| Secret rotation | Rotate `NEXTAUTH_SECRET` and `SIGNING_KEY_SECRET` on a schedule; re-encrypt signing keys after rotating `SIGNING_KEY_SECRET` |
| Audit-log retention | The `audit_logs` (publish ledger), `activity_logs` (entity change trail), and `publications` tables grow unbounded; set a retention policy or scheduled pruning |
| Database backups | Use your Postgres provider's snapshot / PITR capability |
| TLS | Terminate at the reverse proxy; never expose port 3000 directly |

See [Production deployment](production-deployment.md) for the full operator checklist, and note that `config.json` is a public artifact served from a CDN, so do not put secrets, PII, or sensitive business logic in flag configurations.

## Next steps

- [Security model](../../concepts/security-model.md): signing, verification, and the fallback chain in depth
- [Authentication & access control](authentication.md): who can generate keys and publish
- [Publishing changes](../../dashboard/publishing.md): how signing fits into the publish workflow
