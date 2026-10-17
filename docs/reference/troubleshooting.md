# Troubleshooting

Common failures organized by symptom area: admin (local and production), publishing and signing, SDK-side signature verification, the Swift package plugins, and the Android Gradle tasks.

## Admin: local development

### Database connection errors

```bash
docker compose down
docker compose up -d
pnpm dlx prisma db push
```

- Ensure Docker is running and ports 5432/9000/9001 are free.
- Delete any local `.env` overrides that point to unreachable databases.

### MinIO issues

- Visit `http://localhost:9001` and confirm the required buckets exist.
- Restart the containers if credentials were changed.

### Development keys missing

```bash
rm -rf keys/
node scripts/generate-dev-keys.js
```

The keys directory is ignored by git; regenerate it whenever you clone the project afresh. See [Local development](../developers/admin/local-development.md) for the full setup.

## Admin: production deployment

### Auth / OIDC misconfiguration

**App refuses to boot in production** with `No auth provider configured for production`: set at least one of `OIDC_ISSUER`+`OIDC_CLIENT_ID`+`OIDC_CLIENT_SECRET`, a named OAuth provider, or `AUTH_MODE=proxy`.

**Sign-in callback error / redirect loop:** `NEXTAUTH_URL` does not match the actual public URL (including scheme and port). Update it and redeploy.

**OIDC discovery fails:** `OIDC_ISSUER` must be reachable at `<issuer>/.well-known/openid-configuration` from the server (not just the browser). Check firewall rules and that the issuer URL has no trailing `/`.

**Proxy mode: identity header not arriving:**

- Confirm the header name in `AUTH_PROXY_EMAIL_HEADER` matches exactly what your proxy sends (lowercased).
- If using `AUTH_PROXY_JWKS_URL`, verify `AUTH_PROXY_JWT_HEADER` and `AUTH_PROXY_JWT_AUDIENCE` are also set; the app throws at boot if they are missing.
- Ensure the app is network-isolated so the header cannot be forged by a direct request to port 3000.

See [Authentication](../developers/admin/authentication.md) for configuration detail.

### Database migration failures

```bash
pnpm dlx prisma migrate status   # check status
make db-migrate                  # apply pending migrations
```

Common causes:

- Running `db:push` instead of `migrate deploy` in production: `db:push` is for development only and does not track migration history.
- Schema drift: the database was manually altered. Check `prisma migrate status` for detected drift and reconcile manually.
- `P1001 Can't reach database server`: `DATABASE_URL` points to an unreachable host, or the database is not yet healthy. Add `?connect_timeout=10` to the connection string and retry.

### S3 / CDN connectivity

```bash
# Check the admin can reach the bucket
AWS_REGION=us-east-1 aws s3 ls s3://bunting-configs/

# Check the CDN URL resolves the artifact
curl -I https://cdn.example.com/<app-identifier>/config.json
```

Symptoms of misconfiguration:

- `S3_BUCKET is not configured`: the `S3_BUCKET` env var is unset.
- `NoSuchBucket` from the S3 SDK: the bucket does not exist in the configured region.
- Publish succeeds but SDK fetches return 403: the bucket policy does not allow public read, or the CDN does not have access to the bucket.
- CDN returns stale config: the CDN is caching `config.json` longer than `Cache-Control: max-age=300`. Invalidate the CDN path after each publish or configure TTL correctly.

See [Production deployment](../developers/admin/production-deployment.md).

## Publishing and signing failures

**`No active signing key found for app`:** the app has no active signing key. Generate one in **Settings → SDK Integration** for the app. See [Key management](../developers/admin/key-management.md).

**`Signing-key protection is not configured`:** neither `SIGNING_KEY_KMS_KEY_ID` nor `SIGNING_KEY_SECRET` is set, so the admin cannot decrypt the stored private key to sign a config.

**`S3_BUCKET is not configured`:** the `S3_BUCKET` environment variable is missing.

**Publish succeeds but the config version is not incrementing:** the `YYYY-MM-DD.N` counter is derived from existing audit-log rows for the same app and date; if the database was wiped and re-migrated, the counter resets. Allocation is serialized by a per-app Postgres advisory lock, so two concurrent publishes cannot mint the same `N`.

For the normal publish workflow see [Publishing](../dashboard/publishing.md).

## SDK signature verification failures

Both SDKs verify every config fetch against a detached JWS (RS256) signature. The Swift SDK prefers the `x-bunting-signature` response header; if the header is absent it automatically falls back to fetching the companion `config.json.sig` object as a sibling of `config.json`. A missing header is expected and is not itself a failure.

**`.sig` fetch fails (404/403):** if the header is absent *and* `config.json.sig` is not reachable at the same path prefix as `config.json`, verification fails outright. Confirm the `.sig` object was uploaded alongside `config.json` and that your CDN/bucket policy serves it with the same public access as the config itself. Fetch both URLs with `curl -I` and check for `200`.

**`.sig` reachable (or header present) but verification still fails:** the bytes served differ from the bytes that were signed. Common causes:

- The CDN is gzip/br compressing the body but serving the header for the uncompressed bytes, or vice versa. Ensure the CDN does not re-encode the body after signing.
- A CDN cache layer is serving a stale `config.json` with the `.sig` from a newer publish. Invalidation must be atomic across both files.
- The signing key used at publish time is not among the public keys embedded in the app's bootstrap. Add the new public key to the bootstrap and ship an app update *before* activating the new signing key; see [Security model](../concepts/security-model.md).

**Admin-side check:** in the **Releases** section, re-publish to regenerate the signature from the current config bytes.

## Swift plugin issues

For plugin usage see [Codegen](../developers/swift/codegen.md); the canonical plugin reference is [`docs/plugins.md` in the Swift SDK repo](https://github.com/BenjaminBriggs/Bunting-Swift/blob/main/docs/plugins.md).

### "BuntingConfig.plist not found"

The fetch-config plugin needs the bootstrap plist. Ensure it is in one of these locations:

- Project root
- `Resources/` directory
- `Example/BuntingExample/` directory

### "BuntingConfig.json not found" or invalid config

Your build still succeeds, because a missing or unusable seed never fails the build. When the seed config is missing or invalid it generates a minimal fallback file (empty `BuntingPaths`, no flag-specific accessors), and the build log shows:

```text
⚠️  Generated fallback accessors (no config available)
```

To enable strongly-typed accessors:

- **Fetch from backend (recommended):** in Xcode, right-click the project → **Bunting** → **Fetch Config**, or run `swift package plugin fetch-config`.
- **Create manually:** download the config from your Bunting admin and save it as `BuntingConfig.json` in the project root or app target directory.

While in fallback mode, use string-based flag access (for example `Bunting.shared.bool("my/flag", default: false)`) and avoid the `@BuntingFlag` property wrapper, since non-existent typed paths cause compile errors.

### A flag has no typed accessor, or the build fails on a name clash

A flag the SDK would skip (unknown type, or a development default that is missing or doesn't match the declared type) gets no accessor and a build `warning:` naming it. Two keys that map to the same Swift identifier (for example `promo/end_date` and `promo/end/date`) fail the build with an `error:` naming both keys; rename one flag. Android codegen behaves the same way (warning for skipped flags, build failure for two keys mapping to the same accessor).

### Generated code not updating

1. Clean build: **Product → Clean Build Folder** (⇧⌘K).
2. Rebuild the project.

### Signature verification failed (fetch-config)

Check that:

- The public keys in `BuntingConfig.plist` match your backend's signing keys.
- The backend either injects the compact JWS in the `x-bunting-signature` response header or serves a sibling `.sig` file at the same path.
- The configuration endpoint is accessible.

The underlying `bunting-cli` exit codes: `1` usage/plist/file-system error, `2` network error, `3` signature missing or failed, `4` config JSON decode failed.

## Android Gradle task failures

The `io.github.benjaminbriggs.bunting.codegen` plugin registers a `fetchBuntingConfig` task (the equivalent of the Swift fetch-config plugin). It reads the module's bootstrap (`assets/bunting_config.json`), downloads `config.json` from the endpoint, verifies the detached RS256 JWS offline, and only then overwrites the seed (`assets/BuntingConfig.json`).

- **On any fetch or verification failure the task fails without touching the existing seed**, so your last verified seed stays intact. Check that the bootstrap document exists in `assets/`, that the endpoint is reachable, and that its public keys match the admin's signing keys (the same causes as [SDK signature verification failures](#sdk-signature-verification-failures) apply).
- Run the task from Android Studio's **Gradle tool window → (module) → Tasks → bunting → fetchBuntingConfig**, or `./gradlew :app:fetchBuntingConfig`.
- Like the Swift plugin, codegen never fails the build over seed content: a missing or invalid seed generates a fallback file and string-based access keeps working. The one exception is two flags whose keys map to the same accessor. See [Android codegen](../developers/android/codegen.md).
- When working on the SDK itself, open the repository root (`bunting-sdk-android/`) in Android Studio, not `example/`: the example is a module of the multi-module build and has no Gradle build of its own.

Still stuck? Open a GitHub discussion or file an issue on the relevant repo ([Bunting-Admin](https://github.com/BenjaminBriggs/Bunting-Admin), [Bunting-Swift](https://github.com/BenjaminBriggs/Bunting-Swift), or [Bunting-Android](https://github.com/BenjaminBriggs/Bunting-Android)) with logs and the command you ran.
