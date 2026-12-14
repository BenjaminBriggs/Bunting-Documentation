# Troubleshooting

Common failures, grouped by where you see them: the admin starting up, signing in, creating apps and publishing, apps receiving configs, flag values at runtime, and the SDK build tools.

Most admin errors return a short generic message (for example "Failed to publish configuration"); the cause is in the admin's JSON logs on stdout (`docker compose logs app` with the deploy bundle). Check them first. See [Logging](../developers/admin/production-deployment.md#logging).

## Admin: Starting up

### Every page and API call returns 500

The production boot check failed: a required setting is missing or invalid. The process stays up but answers every request, including `/api/health`, with `500 Internal Server Error`, so health checks fail too (with the deploy bundle, Caddy never starts; on Render, the deploy never goes live).

Find the line after `Failed to prepare server` in the log. It starts with `An error occurred while loading instrumentation hook:` and names the problem, for example:

| Message | Fix |
|---|---|
| `Missing required environment variables: DATABASE_URL, NEXTAUTH_SECRET` | Set the listed variables. |
| `No auth provider configured for production` | Configure a sign-in provider, or use `AUTH_MODE=proxy`. |
| `Sign-in would fail in production with UntrustedHost` | Set `AUTH_TRUST_HOST=true`, or `AUTH_URL`. |
| `Refusing to boot: insecure dev-auth env present in production` | Remove `DEV_ADMIN_EMAIL`, `DEV_ADMIN_PASSWORD` and `DISABLE_DEV_AUTH`. |
| `Invalid AUTH_MODE` | Use `oidc` or `proxy`. |
| `AUTH_PROXY_JWKS_URL requires AUTH_PROXY_JWT_HEADER and AUTH_PROXY_JWT_AUDIENCE` | Set both, or remove `AUTH_PROXY_JWKS_URL`. |
| `S3_BUCKET is not configured` | Set `S3_BUCKET`. |
| `Signing-key protection is not configured` | Set `SIGNING_KEY_SECRET` or `SIGNING_KEY_KMS_KEY_ID`. |

Every variable is described in the [Configuration Reference](../developers/admin/configuration.md). The check itself is described in [Boot sequence](../developers/admin/production-deployment.md#boot-sequence).

### The container exits right after starting

The log stops after `Applying database migrations (prisma migrate deploy)`: the migration step failed, so the server never started.

- `P1001 Can't reach database server`: `DATABASE_URL` points to a host the container can't reach, or the database isn't ready yet. Check the host name from inside the container's network, and add `?sslmode=require` if your provider requires TLS.
- `P1000 Authentication failed`: wrong user or password in `DATABASE_URL`.
- A migration error after an upgrade: the database differs from what the migrations expect, usually because someone ran `prisma db push` against it or edited it by hand. Run `prisma migrate status` against it from a checkout of the same release to see the drift, and restore from your pre-upgrade backup if needed (see [Upgrading](../developers/admin/upgrading.md#roll-back)).

### `/api/health` returns 503

The server is running but can't reach Postgres. The log shows the database error.

## Admin: Signing in

**Sign-in fails for every provider, with "An error occurred during authentication." or a server error.** If `RESEND_API_KEY` is set, remove it: the email provider requires a database adapter the admin doesn't have, and Auth.js then rejects every request (the server log shows a `MissingAdapter` configuration error). See [Email magic links](../developers/admin/authentication.md#email-magic-links-resend). Otherwise the log names the configuration error.

**"Your email isn't authorized for this instance" after signing in at the provider.** In `oidc` mode, everyone after the first admin must be on the access list, by exact email or by `@domain`. An admin adds them under **Settings → User Management → Grant access**.

**The provider rejects the redirect (`redirect_uri_mismatch` or similar).** Register `<NEXTAUTH_URL>/api/auth/callback/<id>` exactly, with the right scheme, host and port. The `<id>` is `oidc`, `google`, `github` or `azure-ad`. If `NEXTAUTH_URL` is unset, the admin builds the URL from the `X-Forwarded-Host` and `X-Forwarded-Proto` headers your proxy sends, so check those too.

**OIDC discovery fails.** The admin server (not only your browser) must reach `<OIDC_ISSUER>/.well-known/openid-configuration`. Check firewalls and the exact issuer URL your provider documents.

**A provider's button is missing.** Each button appears only when all of its variables are set; Microsoft also needs `MICROSOFT_TENANT_ID`. See [Sign-in providers](../developers/admin/authentication.md#sign-in-providers-oidc-mode).

**Proxy mode returns `401 Authentication required`.** The identity didn't arrive:

- With a plain header, check that `AUTH_PROXY_EMAIL_HEADER` names the header your proxy really sends.
- With a signed JWT, check that the admin can reach `AUTH_PROXY_JWKS_URL`, that `AUTH_PROXY_JWT_HEADER` names the header carrying the token, and that `AUTH_PROXY_JWT_AUDIENCE` equals the token's `aud`. A token that fails verification is treated as no identity.

**A role change didn't take effect.** In `oidc` mode, roles are read from the access list at sign-in: change the access-list entry, then have the user sign out and in again. The role selector on the User Management page has no lasting effect. See [Changing a role](../developers/admin/authentication.md#changing-a-role).

## Creating an app fails

The dashboard shows "Failed to create initial configuration. Please check your storage settings." Creating an app mints its signing keys, signs an empty config and uploads it, so this error covers storage and signing. Nothing is left behind: the app and its keys are rolled back. Look for `Failed to publish initial config` in the log:

- `Failed to ensure signing key exists`: the keys could not be created or stored. With KMS, check that the admin's AWS role has `kms:Encrypt` and `kms:Decrypt` on the key and that `AWS_REGION` matches the key's region (see [AWS KMS](../developers/admin/key-management.md#aws-kms)).
- `AccessDenied`, `InvalidAccessKeyId` or `SignatureDoesNotMatch`: wrong storage credentials, or a role without `s3:PutObject` on the bucket. See [Object storage](../developers/admin/production-deployment.md#object-storage-s3).
- `NoSuchBucket`: the bucket doesn't exist, or `S3_REGION` or `S3_ENDPOINT` points elsewhere.
- A connection error: `S3_ENDPOINT` is wrong or unreachable from the admin.

## Publishing fails

Publishing is admin-only and limited to 20 attempts per minute per client IP.

| Response | Meaning |
|---|---|
| `400` "Configuration is invalid and cannot be published" | Validation found blocking errors; the dashboard lists them. See [Publish Your Changes](../dashboard/publishing.md#validation-errors-and-what-they-mean). |
| `403` | You are not an admin. |
| `429` "Rate limit exceeded" | Wait for the `Retry-After` seconds. |
| `500` "Failed to publish configuration" | Anything else. The log line `Error publishing config` has the cause. |

Common causes of a `500`:

- **Storage:** the same errors as [creating an app](#creating-an-app-fails), including a role that can read the bucket but not write to it.
- **Unreadable signing keys:** a decryption error such as `Unsupported state or unable to authenticate data`, or `Stored key uses the local scheme but no SIGNING_KEY_SECRET is configured`, means `SIGNING_KEY_SECRET` changed or the scheme was switched to KMS after the keys were created. Restore the original setting. See [Protect keys at rest](../developers/admin/key-management.md#protect-private-keys-at-rest).
- **KMS access:** `AccessDeniedException` from KMS; see [AWS KMS](../developers/admin/key-management.md#aws-kms).

!!! warning "A publish that fails during upload leaves the live config unsigned"
    The admin uploads the new signature before the new `config.json`. If the signature was written but `config.json` was not, it deletes the new signature and releases the version number, which leaves the previously published `config.json` with no `.sig` beside it. Apps then keep their cached config (or their bundled seed) until the next successful publish, so fix the cause and publish again promptly.

**The version counter reset.** Versions (`YYYY-MM-DD.N`, by UTC date) are numbered from the publish history in the database. If the database was replaced, numbering restarts from what it contains.

## Apps don't pick up a publish

Work through these in order:

1. **The SDK hasn't checked yet.** An SDK fetches at most once per the app's `fetch_policy.min_interval_seconds` (see [Fetch and cache semantics](config-artifact.md#fetch-and-cache-semantics) for the default). A CDN may also keep serving the previous file for a while: 5 minutes after the publish (`max-age=300`), and because of `stale-while-revalidate` it can answer once more with the old file after that while it fetches the new one. See [Object storage](../developers/admin/production-deployment.md#object-storage-s3) for the headers.
2. **The files aren't publicly readable.** Without credentials, `curl -I <config URL>` and `curl -I <config URL>.sig` must both return `200`. A `403` means the bucket policy or CDN doesn't allow anonymous reads; a `404` on the `.sig` means it isn't served from the same path. See [CDN and signature delivery](../developers/admin/production-deployment.md#cdn-and-signature-delivery).
3. **The app's URL is not where you publish.** The config URL in the app's bootstrap file, like the **Artifact URL** in **Settings**, was fixed from `CDN_BASE_URL` when the app was created, and neither follows later changes to `CDN_BASE_URL` or the storage settings. Publishing always writes `<app identifier>/config.json` to the current bucket, so check that the bootstrap's config URL serves that object.
4. **Signature verification fails.** See below.

## Flag values at runtime

The app runs, but a flag doesn't return the value you expect. How each read resolves is described in What a read returns ([Swift](../developers/swift/reading-flags.md#what-a-read-returns), [Android](../developers/android/reading-flags.md#what-a-read-returns)).

### Every flag returns its default

**Swift.** A read returns the call-site default until both a configuration and the device identity have loaded. Both load in the background right after `configure`, so reads in the first moments of launch get defaults; `Bunting` is `@Observable`, so SwiftUI views update once they arrive. An override you set in code applies at once; overrides saved on an earlier launch apply only once they have loaded, together with the configuration. If the defaults never go away:

- **The Keychain failed.** The identity couldn't be read from or written to the Keychain. Debug builds stop on the assertion `Bunting: Failed to read/write Local ID from Keychain`; release builds keep serving defaults, and `userFingerprint` stays `nil`. If you pass `keychainAccessGroup`, it must be one of the app's Keychain Sharing groups. See [Keychain access group](../developers/swift/installation.md#keychain-access-group) and [Device identity](../developers/swift/advanced.md#device-identity).
- **Bunting was never configured.** If the first `Bunting.shared` access happens without a successful `configure`, and `BuntingConfig.plist` isn't in the app bundle, the SDK logs `Bunting.shared could not load BuntingConfig.plist from the main bundle` and serves defaults without fetching. Check the plist's **Target Membership**, and call `configure` before anything reads `Bunting.shared`; see [Call configure()](../developers/swift/installation.md#call-configure).

**Android.** Reads before `configure` return the default and log `Bunting is not configured; returning the caller-supplied default.` once. Configure in `Application.onCreate`; see [Configure the SDK](../developers/android/installation.md#configure-the-sdk). If flags keep their seed or default values after `configure`, check that the app declares `android.permission.INTERNET`: without it every fetch fails silently ([Install](../developers/android/installation.md#install)).

### A flag doesn't change after a custom attribute changes

Both SDKs memoize each evaluation, and the cache key doesn't include your custom-attribute resolver's answers. After the state behind an attribute changes (for example, the user upgrades to Pro), flags that already resolved keep their cached value.

Call `refresh()` after the change: `await Bunting.shared.refresh()` on Swift, `Bunting.instance.refresh()` on Android. On a configured instance it clears the cache every time, even when the fetch itself is skipped by the rate limit. On Android it doesn't make `Bunting.state` emit unless something in it changed, so UI that re-reads flags only on a new `state` also needs to observe the attribute itself. See Memoization ([Swift](../developers/swift/advanced.md#memoization), [Android](../developers/android/advanced.md#memoization)).

### `refresh()` doesn't download the new config

Both SDKs skip any fetch that starts within `fetch_policy.min_interval_seconds` of the previous attempt (the default is in [Fetch and cache semantics](config-artifact.md#fetch-and-cache-semantics)). `refresh()` then returns without fetching and without an error. After a download, the attempt time is saved with the cache, so relaunching soon after a download doesn't fetch again; the exact cases are in [Fetch and cache semantics](config-artifact.md#fetch-and-cache-semantics).

- Wait out the interval. The CDN may add a few minutes on top; see [Apps don't pick up a publish](#apps-dont-pick-up-a-publish).
- While developing, clear the cache: delete the app on Apple platforms, or clear its storage on Android (**Settings → Apps → your app → Storage → Clear storage**). Clearing storage on Android also resets the device identity and overrides.
- For a shorter interval, lower `min_interval_seconds` in the app's fetch policy and ship the new bootstrap file in your next build.

See Fetching and caching ([Swift](../developers/swift/advanced.md#fetching-and-caching), [Android](../developers/android/advanced.md#fetching-and-caching)).

### A Swift override stops applying after a relaunch

!!! warning "Known issue"
    Swift overrides are saved in `UserDefaults` and restored at launch by inspecting each stored number, so some numeric overrides come back as a different type. An `int` override of `0` or `1` is restored as a `bool`. A whole-number `double` override is restored as a `bool` (`0.0`, `1.0`) or an `int` (`2.0`). A restored override whose type doesn't match the flag is ignored, so the flag returns its normal value, while `BuntingDebugView` still marks it as overridden.

    **Workaround:** set the override again after each launch, in `BuntingDebugView` or with `setOverride`. Tests and launch-time code that need an override should set it in code on every run rather than rely on the saved copy, but read the [next known issue](../developers/swift/debugging.md#local-overrides) first: an override set right after launch can erase the saved ones. Android isn't affected: it stores each override with its type. See [Local overrides](../developers/swift/debugging.md#local-overrides).

### `jsonData` returns `{}` instead of `nil`

!!! warning "Known issue"
    `jsonData` returns the bytes of `{}` (an empty JSON object), not `nil`, when the flag doesn't exist or no configuration has loaded; on Swift, also until the device identity has loaded. It returns `nil` for a flag of another type; for a missing flag that was first read with another accessor, because that read's default is [memoized](../developers/swift/reading-flags.md#what-a-read-returns); and on Android when Bunting isn't configured.

    **Workaround:** decode with a fallback, for example `(try? JSONDecoder().decode(HomeSections.self, from: data)) ?? .defaultSections`, so that `{}` lands on your default when your type has required fields. If `{}` is a valid value for your type, compare the bytes to `{}` before decoding, keeping in mind that a flag published as `{}` looks the same. See the `jsonData` table in Reading Flags ([Swift](../developers/swift/reading-flags.md#what-a-read-returns), [Android](../developers/android/reading-flags.md#what-a-read-returns)).

### Android: `configure` throws at startup

`Bunting.configure(context, environment)` reads `src/main/assets/bunting_config.json` (or the `bootstrapAssetName` you pass) and throws if it can't use it:

| Exception | Cause |
|---|---|
| `FileNotFoundException` | The asset isn't in `src/main/assets/`, or its name doesn't match `bootstrapAssetName`. |
| `IllegalArgumentException`: `endpoint_url must end with config.json` | The endpoint doesn't point at a `config.json`. |
| `SerializationException` (such as `MissingFieldException`) | The file isn't valid JSON, or lacks a required field: `app_identifier`, `endpoint_url`, `public_keys`, or `fetch_policy` with both of its values. |

Download a fresh bootstrap from the admin rather than editing it by hand; see [Add the bootstrap files](../developers/android/installation.md#add-the-bootstrap-files).

### Android: `IllegalStateException: Bunting is not configured`

`Bunting.instance` throws until `configure` has run. Besides direct calls such as `Bunting.instance.refresh()`, `BuntingInfoScreen()` and `BuntingDebugScreen()` default their `client` parameter to `Bunting.instance`, so rendering them before `configure` (for example in a Compose `@Preview`, or when your `Application` subclass isn't registered with `android:name`) crashes. String-keyed reads and generated accessors don't throw; they return defaults.

Configure in `Application.onCreate` and register the class in the manifest. Guard code that can run earlier with `Bunting.isConfigured`. See [The two screens](../developers/android/debugging.md#the-two-screens).

## SDK signature verification failures

Both SDKs verify every downloaded config against its detached JWS (RS256) signature, taken from the `x-bunting-signature` response header if present, otherwise from `<config URL>.sig`. A missing header is normal. When verification fails, the SDK keeps its cached config.

**The key isn't trusted by this build.** The build trusts exactly the keys in the bootstrap file it was built with. If the config was signed by a key created after that file was downloaded (for example a standby key minted later and then activated), this build rejects every new config. Compare the `kid` in the signature header with the build's bootstrap keys, and see [Planned rotation](../developers/admin/key-management.md#planned-rotation).

**The bytes changed in transit.** The signature covers the exact bytes the admin uploaded. Compression with `Content-Encoding` is fine, but any CDN feature that rewrites the body (minification, JSON transformation, injected content) breaks verification. Compare the downloaded file with the one in your bucket.

**The signature and config don't match yet.** `config.json` and `config.json.sig` are cached separately, so right after a publish a client can briefly get a new config with the previous signature, or the reverse. This resolves itself on a later refresh. Purge both paths together if you invalidate your CDN.

### Check a published config from the command line

`bunting-cli` fetches a config, verifies its signature and decodes it exactly as the SDK would, using the app's bootstrap file. It exits `2` for a network error, `3` for a missing or invalid signature and `4` for a config the SDK would reject.

- Swift: run it from a checkout of the Swift SDK with `BuntingConfig.plist`; see [Command-line tools](../developers/swift/codegen.md#command-line-tools).
- Android: download it from the Android SDK's releases and run it with `bunting_config.json`; see [Installation](../developers/android/installation.md).

## Swift plugin issues

Plugin setup is covered in [Typed Accessors & Plugins](../developers/swift/codegen.md).

### `fetch-config` fails with "Operation not permitted"

SwiftPM runs command plugins in a sandbox, and `FetchConfigPlugin` doesn't declare the permissions it needs, so a plain `swift package fetch-config` (or `swift package plugin fetch-config`) can't reach the network. The output ends with `❌ Error: The operation couldn’t be completed. Operation not permitted` and `error: commandFailed(status: 2)`. With network access but no write access, the config downloads and verifies, then fails at `5️⃣  Saving config to:` with status `1`, and nothing is saved.

Grant both permissions on the command line:

```bash
swift package --allow-writing-to-package-directory --allow-network-connections all fetch-config
```

In an Xcode project with no `Package.swift`, run `bunting-cli` from a checkout of the SDK instead; see [Fetch the seed config](../developers/swift/codegen.md#2-fetch-the-seed-config).

### "Could not find BuntingConfig.plist"

The `fetch-config` command plugin looks for the bootstrap plist in the package root, `Resources/`, and `Example/BuntingExample/`. Download it from the admin (**Settings → SDK Integration**) and put it in one of those places.

### "BuntingConfig.json not found" or fallback accessors

A missing or unusable seed never fails the build. The codegen plugin generates a fallback file with no flag-specific accessors and logs one of:

```text
ℹ️  Bunting: BuntingConfig.json not found - generating fallback accessors
```

```text
⚠️  <reason>
   Generated fallback accessors. Add a valid BuntingConfig.json and rebuild to enable strongly-typed flags
```

Run `fetch-config` to download and verify the seed (see [Fetch the seed config](../developers/swift/codegen.md#2-fetch-the-seed-config)), then rebuild. Until then, read flags with the string-keyed API, for example `Bunting.shared.bool("my/flag", default: false)`; typed paths that don't exist yet won't compile.

### A flag has no typed accessor, or the build fails on a name clash

Codegen skips a flag with an unknown type, or whose development default is missing or doesn't match the declared type. That flag gets no accessor, and the build prints a `warning:` naming it. Two keys that map to the same Swift identifier (for example `promo/end_date` and `promo/end/date`) fail the build with an `error:` naming both keys; rename one flag. Android codegen also fails the build on a name clash, but skips more flags: it checks every environment's default and variants, not just development's (see [Differences from the Swift SDK](../developers/android/differences.md#codegen)).

### Generated code not updating

Clean the build folder (**Product → Clean Build Folder**, ⇧⌘K) and rebuild.

### `fetch-config` reports a signature failure

The plist's public keys don't include the key that signed the config, or the `.sig` file isn't reachable. Download a fresh `BuntingConfig.plist` from the admin, and check the [signature failures](#sdk-signature-verification-failures) above.

## Android Gradle task failures

The `io.github.benjaminbriggs.bunting.codegen` plugin's `fetchBuntingConfig` task reads the bootstrap (`src/main/assets/bunting_config.json`), downloads `config.json`, verifies its signature, and only then overwrites the seed (`src/main/assets/BuntingConfig.json`).

- **On any fetch or verification failure the task fails without touching the existing seed.** Check that the bootstrap file exists, that the endpoint is reachable, and that its public keys include the admin's signing key (see [SDK signature verification failures](#sdk-signature-verification-failures)).
- Run it from Android Studio's **Gradle tool window → (module) → Tasks → bunting → fetchBuntingConfig**, or `./gradlew :app:fetchBuntingConfig`.
- Codegen never fails the build over seed content, except when two flag keys map to the same accessor. See [Typed Accessors & Gradle Plugin](../developers/android/codegen.md).
- When working on the SDK itself, open the repository root (`bunting-sdk-android/`) in Android Studio, not `example/`: the example is a module of the multi-module build.

Still stuck? Open an issue on the relevant repository ([Bunting-Admin](https://github.com/BenjaminBriggs/Bunting-Admin), [Bunting-Swift](https://github.com/BenjaminBriggs/Bunting-Swift) or [Bunting-Android](https://github.com/BenjaminBriggs/Bunting-Android)) with the logs and the command you ran.
