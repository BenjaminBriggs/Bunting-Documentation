# Signing Keys & Security Operations

This page is the operator's guide to the RS256 keys that sign every published `config.json`: how they are generated, how they are protected at rest, and how to rotate them safely. For *why* the signing model works this way (detached JWS, offline verification, the fallback chain), see the [Security model](../../concepts/security-model.md). Signing keys are entirely separate from admin login; that is covered in [Authentication & access control](authentication.md).

## Key lifecycle at a glance

1. **Generate**: creating an app mints an RSA-2048 key pair for it, two in fact: an `ACTIVE` key and a `STANDBY` key. The private halves are encrypted before they ever touch the database.
2. **Distribute**: the public keys (PEM, SPKI format) go into the app bundle via the bootstrap file you download from the admin (`BuntingConfig.plist` on Apple platforms, `bunting_config.json` on Android), under `public_keys` as `kid`/PEM pairs. Every download includes the standby key.
3. **Sign**: every publish signs the exact bytes of `config.json` with the `ACTIVE` key as a detached JWS (RS256), with the key's `kid` in the protected header.
4. **Verify**: SDK clients verify offline against the embedded public keys; they never fetch keys at runtime.
5. **Rotate**: activate the standby key, mint a new standby, and ship builds that carry the new set. See [Planned rotation](#planned-rotation).

The `kid` is a stable string (e.g. `"v1"`, `"2026-01"`) that identifies which public key verifies a given signature. It is set when the key is generated.

## Generate keys

Keys are generated inside the app using Node's `crypto.generateKeyPair` (RSA-2048, RS256). Two artifacts result:

- **Public key**: a PEM in SPKI format (the standard `-----BEGIN PUBLIC KEY-----` header, not `-----BEGIN RSA PUBLIC KEY-----`). Stored unencrypted; this is the value distributed to SDK clients via the bootstrap plist.
- **Private key**: a PKCS#8 PEM, encrypted immediately before being written to the database. It is never stored as plaintext, never exposed to SDK clients, and never included in any published artifact.

Only ADMIN users can generate, rotate, export, import, or delete signing keys; see [Roles](authentication.md#roles). The mutating key endpoints return `403` for anyone else.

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

## Key states

Every key belongs to one app and has exactly one state:

| State | Signs publishes | In downloaded bootstrap files | What you can do |
|---|---|---|---|
| `ACTIVE` | Yes (exactly one per app) | Yes, listed first | Becomes `STANDBY` only when another key is activated |
| `STANDBY` | No | Yes | Activate it (it becomes `ACTIVE`), or retire it |
| `RETIRED` | No, and never again | No | Delete it |

- The `ACTIVE` key can't be retired or deleted. Activate a standby key first.
- **Only retired keys can be deleted.** Deleting destroys the private half, so export it first if you might ever need it.
- Activation is atomic: the previous `ACTIVE` key drops to `STANDBY` in the same transaction, so it stays trusted and stays in new bootstrap files.
- A retired key can never be re-activated.
- **New standby key** (Settings → Signing keys) always creates a `STANDBY` key.
- Every publish and every bootstrap download first makes sure the app has an `ACTIVE` key and at least one `STANDBY` key, minting a standby when none is left. So every bootstrap file you download already trusts the next key.

The SDK trusts exactly the public keys that were in the bootstrap file when the app was built. A config signed by any other key is rejected, and the app keeps its last cached config. That is why bootstrap files list every non-retired key: a binary built today trusts the current `ACTIVE` key and every `STANDBY` key, so activating one of those standbys later doesn't break it.

## Planned rotation

Keys are designed to be long-lived (a year or more). Rotation is always: make sure the key you are about to sign with is already in the builds you care about, then switch to it.

1. In **Settings → Signing keys**, confirm the app has a `STANDBY` key. Apps created by this version of the admin have one from the start, and every build made from a bootstrap file downloaded since then trusts it.
2. **Activate** the standby key. New publishes are signed with it, and the previous active key becomes `STANDBY` (still trusted, still in new bootstrap files).
3. Click **New standby key** to mint the next rotation target.
4. **Publish**, so the live `config.json` is signed with the newly active key. Builds that trust it verify the new config; builds that don't keep their last cached config.
5. Download fresh bootstrap files and **ship new binaries**. They trust the new active key, the previous key, and the new standby key.
6. When the binaries that only trust the previous key have aged out, **retire** it, and optionally export and then delete it.

Step 2 only keeps every build working when the standby key was created before those builds' bootstrap files were downloaded. Keys created later (including imported keys) are only trusted by builds made after they were added.

**Do not:**

- Activate a key your shipped builds don't trust. They will reject every config published afterwards.
- Retire a key while builds that only trust it are still in use, unless it is compromised.
- Delete a key you haven't exported.

## Export and import keys

An admin can export a key (Settings → Signing keys → **Export**) as a passphrase-encrypted JSON file. Use it for an offline backup, or to move an app to another admin instance without breaking shipped builds.

- The passphrase must be at least 12 characters. The private key is encrypted with AES-256-GCM under a key derived from the passphrase with scrypt, and the key's metadata is authenticated, so editing the file makes import fail.
- **Import** adds the key to the target app as a `STANDBY` key with its original `kid`. It checks that the key is RSA of at least 2048 bits, then re-encrypts it with this instance's at-rest scheme.
- Key IDs are unique per instance, so a key can't be imported while a key with the same `kid` or the same key material exists anywhere on the instance. To move a key between apps on one instance, export it, retire and delete it in the source app, then import it.
- Anyone with the file and the passphrase can sign configs your apps will trust. Store the file and the passphrase separately, ideally in a secrets manager. Neither the passphrase nor key material is ever logged; export and import are recorded in the activity log by key ID only.

## Respond to a suspected compromise

**Private signing key.** Signature verification is the integrity boundary of the whole system, so a private-key holder can produce artifacts that any build embedding the matching public key will accept. There is no real-time revocation: devices trust whatever public keys are in their bootstrap, so removing trust in a compromised key means shipping new binaries.

1. **Retire** the compromised key if it is `STANDBY`. If it is `ACTIVE`, first **activate** a standby key that was not exposed, then retire the compromised one. Retiring removes it from new bootstrap files, and it can never sign again from this instance.
2. **Publish** immediately so the live config is signed with the uncompromised key. Every build shipped since that standby key was minted verifies the new signatures straight away.
3. Mint a **new standby key**, download fresh bootstrap files, and **ship new binaries** that no longer trust the compromised key. Builds already in the field keep trusting it until they update, so an attacker holding the private key can serve them a forged config in the meantime.
4. Investigate how the key leaked (database access, `SIGNING_KEY_SECRET` or KMS permissions, export files) before relying on the remaining keys.

If no uncompromised standby key exists, you have to activate a key that shipped builds don't trust. Those builds then stop receiving updates (they keep their last cached config) until users install a new binary.

**Replay** is also possible: signatures have no expiry and `config_version` is not checked for monotonicity, so an attacker controlling the CDN or object storage can replay any previously-signed artifact. Short cache TTLs and key rotation bound the exposure but do not eliminate it.

**At-rest encryption secret (`SIGNING_KEY_SECRET`).** Rotate it, re-encrypting all stored private keys before removing the old value. If the secret leaked alongside database access, treat the private keys themselves as compromised and rotate them too.

## Deleting an app

Signing keys never cascade with their app. Deleting an app is admin-only and requires you to type the app's identifier to confirm. The admin refuses while the app still has signing keys unless you also explicitly confirm deleting them; the dialog lists the keys, with export buttons, and an acknowledgment checkbox first.

The app's last `config.json` stays in storage, so shipped binaries keep using it, but they will never receive another update. If those binaries are still live, deleting the app and its keys breaks verification for them permanently: even if you recreate an app with the same identifier, its configs are signed with new keys those builds don't trust. Export the keys first if you might ever restore the app, and import them into the recreated app before its first publish.

## Routine security operations

Beyond key handling, operators are responsible for:

| Concern | Operator responsibility |
| --- | --- |
| Secret rotation | Rotate `NEXTAUTH_SECRET` and `SIGNING_KEY_SECRET` on a schedule; re-encrypt signing keys after rotating `SIGNING_KEY_SECRET` |
| Audit-log retention | The `audit_logs` (publish ledger), `activity_logs` (entity change trail), and `publications` tables grow unbounded; set a retention policy or scheduled pruning |
| Database backups | Use your Postgres provider's snapshot / PITR capability, or the bundled backups in the deploy bundle; a restored database only signs if you still have the `SIGNING_KEY_SECRET` (or KMS key) in use when the dump was taken |
| TLS | Terminate at the reverse proxy; never expose port 3000 directly |

See [Production deployment](production-deployment.md) for the full operator checklist, and note that `config.json` is a public artifact served from a CDN, so do not put secrets, PII, or sensitive business logic in flag configurations.

## Next steps

- [Security model](../../concepts/security-model.md): signing, verification, and the fallback chain in depth
- [Authentication & access control](authentication.md): who can generate keys and publish
- [Publishing changes](../../dashboard/publishing.md): how signing fits into the publish workflow
