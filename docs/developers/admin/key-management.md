# Signing Keys & Security Operations

This page is the operator's guide to the RS256 keys that sign every published `config.json`: how they are generated, how they are protected at rest, and how to rotate them safely. For *why* the signing model works this way (detached JWS, offline verification, the fallback chain), see the [Security Model](../../concepts/security-model.md). Signing keys are entirely separate from admin login; that is covered in [Authentication & Access Control](authentication.md).

## Key lifecycle at a glance

1. **Generate**: creating an app mints an RSA-2048 key pair for it, two in fact: an `ACTIVE` key and a `STANDBY` key. The private halves are encrypted before they ever touch the database.
2. **Distribute**: the public keys (PEM, SPKI format) go into the app bundle via the bootstrap file you download from the admin (`BuntingConfig.plist` on Apple platforms, `bunting_config.json` on Android), under `public_keys` as `kid`/PEM pairs. Every download includes the standby key.
3. **Sign**: every publish signs the exact bytes of `config.json` with the `ACTIVE` key as a detached JWS (RS256), with the key's `kid` in the protected header.
4. **Verify**: SDK clients verify offline against the embedded public keys; they never fetch keys at runtime.
5. **Rotate**: activate the standby key, mint a new standby, and ship builds that carry the new set. See [Planned rotation](#planned-rotation).

Each key's `kid` (key ID) is a random 32-character lowercase hex string generated with the key, for example `3f9a0c4e1b7d2a685e0f4c9b1a2d3e4f`. It is unique on the instance, never changes, and is what the SDK matches against the `kid` in a signature's header.

## Generate keys

Keys are generated inside the admin with Node's `crypto.generateKeyPair` (RSA-2048, RS256). Two artifacts result:

- **Public key**: a PEM in SPKI format (the standard `-----BEGIN PUBLIC KEY-----` header, not `-----BEGIN RSA PUBLIC KEY-----`). Stored unencrypted; this is the value distributed to SDK clients in bootstrap files.
- **Private key**: a PKCS#8 PEM, encrypted immediately before being written to the database. It is never stored as plaintext, never exposed to SDK clients, and never included in any published artifact.

Only ADMIN users can generate, rotate, export, import, or delete signing keys; see [Roles](authentication.md#roles). The mutating key endpoints return `403` for anyone else.

## Protect private keys at rest

Private keys are encrypted before they are stored, with one of two schemes chosen by environment variable (see [Signing-key protection](configuration.md#signing-key-protection)). There is no plaintext mode: if neither is set, the production server does not serve requests at all (see [Boot sequence](production-deployment.md#boot-sequence)).

**Choose once.** Each stored key can be decrypted only by the scheme and secret it was written with, and the admin has no tool to re-encrypt stored keys. Changing `SIGNING_KEY_SECRET`, or switching between the local scheme and KMS, makes every existing key unreadable, so publishing fails for every existing app. If both variables are set, KMS is used, so adding `SIGNING_KEY_KMS_KEY_ID` to an instance whose keys use `SIGNING_KEY_SECRET` has the same effect.

### AWS KMS

```bash
SIGNING_KEY_KMS_KEY_ID=arn:aws:kms:us-east-1:123456789012:key/<key-id>
AWS_REGION=us-east-1   # optional: defaults to S3_REGION, then us-east-1
```

Use a symmetric encryption key. The private key PEM (about 1.7 KB) is under KMS's 4 KB limit, so it is encrypted directly, without a data key. The KMS client takes credentials from the AWS default chain (task role, instance profile or the standard `AWS_*` variables), never from `S3_ACCESS_KEY_ID`, and needs:

```json
{
  "Effect": "Allow",
  "Action": ["kms:Encrypt", "kms:Decrypt"],
  "Resource": "arn:aws:kms:us-east-1:123456789012:key/<key-id>"
}
```

KMS adds audit logging and IAM-scoped access to the key. The database alone is then useless to an attacker without KMS access.

### Local AES-256-GCM

```bash
SIGNING_KEY_SECRET=<output of: openssl rand -hex 32>
```

Each key is encrypted with AES-256-GCM under a key derived from the secret with scrypt and a random 16-byte salt. Anyone with both the database (or a backup) and the secret can sign configs your apps trust, so keep the secret out of the database host's backups and in a secrets manager. Without it, a restored backup cannot sign.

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

Rows created before encryption was added hold a plaintext PEM. They are still read as they are; nothing re-encrypts them.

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
- **New standby key** (in the **Signing keys** card under **Settings**) always creates a `STANDBY` key.
- Every publish and every bootstrap download first makes sure the app has an `ACTIVE` key and at least one `STANDBY` key, minting a standby when none is left (or promoting the oldest standby if there is no active key). So every bootstrap file you download already trusts the next key, and retiring the last standby key gets you a fresh one on the next publish or download.

The SDK trusts exactly the public keys that were in the bootstrap file when the app was built. A config signed by any other key is rejected, and the app keeps its last cached config. That is why bootstrap files list every non-retired key: a binary built today trusts the current `ACTIVE` key and every `STANDBY` key, so activating one of those standbys later doesn't break it.

## Planned rotation

Keys are designed to be long-lived (a year or more). Rotation is always: make sure the key you are about to sign with is already in the builds you care about, then switch to it.

1. In the **Signing keys** card under **Settings**, confirm the app has a `STANDBY` key. Apps created by this version of the admin have one from the start, and every build made from a bootstrap file downloaded since then trusts it.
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

An admin can export a key (**Export** on the key in the **Signing keys** card) as a passphrase-encrypted JSON file. Use it for an offline backup, or to move an app to another admin instance without breaking shipped builds.

- The passphrase must be at least 12 characters. The private key (PKCS#8 DER) is encrypted with AES-256-GCM under a key derived from the passphrase with scrypt (N=2^17, r=8, p=1, random 16-byte salt). Every field except the ciphertext and tag is authenticated, so editing the file makes import fail. The file format is shown in [`POST /api/keys/export`](../../reference/admin-api.md#post-apikeysexport).
- **Import** adds the key to the target app as a `STANDBY` key with its original `kid`. It accepts scrypt costs from N=2^14 to N=2^18 (r=8, p=1), checks that the key is RSA of at least 2048 bits with a 32-character hex `kid`, then encrypts it with this instance's at-rest scheme.
- Key IDs are unique per instance, so a key can't be imported while a key with the same `kid` or the same key material exists anywhere on the instance. To move a key between apps on one instance, export it, retire and delete it in the source app, then import it.
- Anyone with the file and the passphrase can sign configs your apps will trust. Store the file and the passphrase separately, ideally in a secrets manager. Neither the passphrase nor key material is ever logged; export and import are recorded in the activity log by key ID only.

## Respond to a suspected compromise

**Private signing key.** Signature verification is the integrity boundary of the whole system, so a private-key holder can produce artifacts that any build embedding the matching public key will accept. There is no real-time revocation: devices trust whatever public keys are in their bootstrap, so removing trust in a compromised key means shipping new binaries.

1. **Retire** the compromised key if it is `STANDBY`. If it is `ACTIVE`, first **activate** a standby key that was not exposed, then retire the compromised one. Retiring removes it from new bootstrap files, and it can never sign again from this instance.
2. **Publish** immediately so the live config is signed with the uncompromised key. Every build shipped since that standby key was minted verifies the new signatures straight away.
3. Mint a **new standby key**, download fresh bootstrap files, and **ship new binaries** that no longer trust the compromised key. Builds already in the field keep trusting it until they update, so an attacker holding the private key can serve them a forged config in the meantime.
4. Investigate how the key leaked (database access, `SIGNING_KEY_SECRET` or KMS permissions, export files) before relying on the remaining keys.

If no uncompromised standby key exists, you have to activate a key that shipped builds don't trust. Those builds then stop receiving updates (they keep their last cached config) until users install a new binary.

**Replay** is also possible: signatures have no expiry and `config_version` is not checked for monotonicity, so an attacker controlling the CDN or object storage can replay any previously-signed artifact. Cache TTLs don't limit it, and retiring a key in the admin doesn't protect builds already shipped, because they keep trusting the keys compiled into them. See [what the signing model does not protect](../../concepts/security-model.md#what-the-signing-model-does-not-protect).

**At-rest encryption secret (`SIGNING_KEY_SECRET`).** The secret alone cannot sign anything: an attacker also needs the encrypted keys from the database or a backup. If only the secret leaked, lock down database and backup access. If both leaked, treat every private key as compromised and follow the steps above. The admin has no built-in way to change the secret on an existing instance (see [Protect keys at rest](#protect-private-keys-at-rest)), so the new keys are encrypted under the same secret: protect the database accordingly.

## Deleting an app

Signing keys never cascade with their app. Deleting an app is admin-only and requires you to type the app's identifier to confirm. The admin refuses while the app still has signing keys unless you also explicitly confirm deleting them; the dialog lists the keys, with export buttons, and an acknowledgment checkbox first.

The app's last `config.json` stays in storage, so shipped binaries keep using it, but they will never receive another update. If those binaries are still live, deleting the app and its keys breaks verification for them permanently: even if you recreate an app with the same identifier, its configs are signed with new keys those builds don't trust. Export the keys first if you might ever restore the app. To restore it, recreate the app (which publishes an empty config signed with a new key that those builds reject), import the exported keys (they arrive as `STANDBY`), activate one that the shipped builds trust, and publish.

## Routine security operations

- **Back up the secret with the database.** A backup restores signing only together with the `SIGNING_KEY_SECRET` (or KMS key) that was in use when it was taken.
- **Treat `SIGNING_KEY_SECRET` as permanent.** See [Protect keys at rest](#protect-private-keys-at-rest).
- **Export keys you might need again** before retiring or deleting them, and before deleting an app.
- **Review the activity log** (`GET /api/activity?entityType=signing_key`) for unexpected activations, exports and imports.

`config.json` is public: anyone who knows the URL can read it. Never put secrets or personal data in flag values. The remaining operator duties are listed in [Production Deployment](production-deployment.md#what-operators-provide).

## Next steps

- [Security Model](../../concepts/security-model.md): signing, verification, and the fallback chain in depth
- [Authentication & Access Control](authentication.md): who can generate keys and publish
- [Publish Your Changes](../../dashboard/publishing.md): how signing fits into the publish workflow
