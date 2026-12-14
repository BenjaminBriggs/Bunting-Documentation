# Admin API

This is the complete HTTP API of Bunting Admin: every route the server exposes. The dashboard is built on it, and you can call it yourself to script flag changes or publishing.

Apps never call this API. The SDKs download the published, signed `config.json` from your storage or CDN (see [Config Artifact](config-artifact.md)); the admin can be offline without affecting them.

## Conventions

- All routes live under `/api`. Requests and responses are JSON unless a route says otherwise.
- The API is not versioned. It changes with the admin, so pin the image version your scripts were written against.
- IDs (`id`, `appId`, `flagId`) are database IDs (cuids). An app's `identifier` is the separate, human-chosen name used in storage paths; a few routes take `appIdentifier` instead of `appId`.
- Flag types are lowercase on input (`bool`) and uppercase in responses that return database rows (`BOOL`). Responses that return an artifact (generate, decode) use the artifact's lowercase types.

### Authentication

Every route except `/api/auth/*` and `/api/health` requires a signed-in identity. Without one, the server answers `401` with `{ "error": "Authentication required" }` before the handler runs. This includes the bootstrap and public-key routes, even though they send CORS headers.

- In `oidc` mode, send the Auth.js session cookie that the browser receives at sign-in.
- In `proxy` mode, the request must come through your authenticating proxy, which adds the identity header or signed JWT.

See [Authentication & Access Control](../developers/admin/authentication.md) for both modes.

### Authorization

Routes marked **Admin only** return `403` with `{ "error": "Forbidden: admin role required" }` to an authenticated user without the `ADMIN` role. Everything else is open to any signed-in user, including `DEVELOPER`. The roles are described in [Roles](../developers/admin/authentication.md#roles).

The admin-only routes:

| Route | Admin-only methods |
|---|---|
| `/api/apps/{id}` | `PUT`, `DELETE` |
| `/api/config/publish` | `POST` |
| `/api/keys` | `POST`, `PUT` |
| `/api/keys/{id}` | `PUT`, `DELETE` |
| `/api/keys/export` | `POST` |
| `/api/keys/import` | `POST` |
| `/api/users` | `GET`, `PATCH` |
| `/api/access-list` | `GET`, `POST`, `DELETE` |
| `/api/activity` | `GET` |
| `/api/crypto/test` | `GET`, `POST` |

### Errors

Errors use one envelope:

```json
{ "error": "Human-readable message" }
```

Most request-body validation failures add the Zod issues:

```json
{ "error": "Invalid request data", "details": [ { "path": ["name"], "message": "..." } ] }
```

`/api/users` and `/api/access-list` return `{ "error": "Invalid request data" }` without `details`.

Status codes: `400` invalid input, `401` not signed in, `403` not an admin, `404` not found, `409` the current state forbids the change (most duplicate keys, an immutable field, a lifecycle rule), `422` a malformed fingerprint, `429` rate limited, `500` server error. A request body that isn't valid JSON gets `500` on most routes, not `400`. A `500` never includes the cause; it is in the [server logs](../developers/admin/production-deployment.md#logging).

### Rate limiting

Requests to `/api/config/publish` are limited to 20 per minute per client IP, counted in memory by each server process (see [Single-instance assumptions](../developers/admin/production-deployment.md#single-instance-assumptions)). The client IP is the first address in `X-Forwarded-For`, or `X-Real-IP`. Over the limit, the server answers `429` with `{ "error": "Rate limit exceeded. Try again shortly." }` and a `Retry-After` header in seconds. The limit applies before authentication.

!!! warning "Known issue"
    The limit matches every path that starts with `/api/config/publish`, so calls to [`POST /api/config/published`](#post-apiconfigpublished) count toward it too. The dashboard makes them to compare your draft with the live config, so a busy dashboard can leave fewer than 20 publishes a minute for that IP.

## Apps

### GET /api/apps

List every app, ordered by name.

**Response 200:** an array of `App` objects, each with `_count.flags` and `_count.testRollouts`.

| Field | Type | Notes |
|---|---|---|
| `id` | string | Database ID. |
| `name` | string | Display name. |
| `identifier` | string | Storage prefix (`<identifier>/config.json`). Fixed at creation. |
| `artifactUrl` | string | Public URL apps fetch the config from. Computed from `CDN_BASE_URL` when the app is created, and never recomputed. See [CDN and signature delivery](../developers/admin/production-deployment.md#cdn-and-signature-delivery). |
| `fetchPolicy` | object | `{ "min_interval_seconds": number, "hard_ttl_days": number }`, copied into bootstrap files. |
| `publicKeys` | array | Deprecated and never read. New apps store `[]`. |
| `storageConfig` | object | Deprecated and never read. New apps store `{}`. |
| `createdAt`, `updatedAt` | string | ISO 8601. |

### POST /api/apps

Create an app. The server mints two signing keys (one `ACTIVE`, one `STANDBY`), signs an initial empty config with the active key, and uploads it with its signature to storage, as version `YYYY-MM-DD.1` published by `system`. Any signed-in user.

**Request body:**

| Field | Type | Notes |
|---|---|---|
| `name` | string | Required. |
| `identifier` | string | Required, unique. The server does not check its format; the dashboard derives it from the name as lowercase letters, digits and hyphens. |
| `fetchPolicy` | object | Required. `{ "min_interval_seconds": number, "hard_ttl_days": number }`. |

Any other field (such as `publicKeys`) is ignored.

**Response 201:** the created `App`.

**Errors:** `400` invalid body. `409` the identifier is taken. `500` with `{ "error": "Failed to create initial configuration. Please check your storage settings." }` if signing or the upload fails; the app and its keys are rolled back. The most common causes are storage credentials and a missing signing-key protection setting.

### GET /api/apps/{id}

Get one app.

**Response 200:** the `App`, with `_count.flags`.

**Errors:** `404` not found.

### PUT /api/apps/{id}

**Admin only.** Change an app's name or fetch policy. Every field is optional.

| Field | Type | Notes |
|---|---|---|
| `name` | string | |
| `identifier` | string | Accepted only if it equals the current value. Shipped apps fetch from this path, so it cannot change. |
| `fetchPolicy` | object | `{ "min_interval_seconds": number, "hard_ttl_days": number }`. Takes effect in bootstrap files downloaded afterwards. |

**Response 200:** the updated `App`.

**Errors:** `400` invalid body, `404` not found, `409` the identifier differs.

### DELETE /api/apps/{id}

**Admin only.** Delete an app with its flags, tests, rollouts, rules, publish ledger and publications. Signing keys are deleted only when the request asks for it. Objects already in storage are not removed, so shipped apps keep their last config but never receive another one. Activity-log rows are kept.

**Request body:**

| Field | Type | Notes |
|---|---|---|
| `confirmIdentifier` | string | Required. Must equal the app's `identifier`. |
| `deleteSigningKeys` | boolean | Default `false`. Must be `true` if the app still has signing keys; they are then deleted with it. |

**Response 200:**

```json
{ "message": "App deleted successfully", "deletedSigningKeys": ["<kid>", "..."] }
```

**Errors:** `400` `confirmIdentifier` missing or wrong. `404` not found. `409` the app still has signing keys and `deleteSigningKeys` is not `true` (the body includes `signingKeyCount`), or its keys changed during the delete. Export any key you may need first with [`POST /api/keys/export`](#post-apikeysexport); see [Deleting an app](../developers/admin/key-management.md#deleting-an-app).

## Flags

### GET /api/flags

List an app's flags, most recently updated first.

**Query:** `appId` (required).

**Response 200:** an array of `Flag` objects, each with `app.name` and `app.identifier`.

| Field | Type | Notes |
|---|---|---|
| `id` | string | Database ID. |
| `key` | string | Unique per app, for example `store/new_paywall`. |
| `displayName` | string | |
| `type` | string | `BOOL`, `STRING`, `INT`, `DOUBLE`, `DATE` or `JSON`. |
| `description` | string or null | |
| `group` | string or null | Dashboard-only grouping label. Not published. |
| `defaultValues` | object | `{ "development": value, "beta": value, "production": value }`. |
| `variants` | object | Per-environment arrays of conditional variants, in evaluation order. See [Variant](#variant). |
| `archived` | boolean | Archived flags are locked. |
| `archivedAt` | string or null | ISO 8601. |
| `firstPublishedAt` | string or null | Set by the first publish that includes the flag. |
| `lastPublishedAt` | string or null | Updated by every publish that includes the flag. |
| `appId` | string | |
| `createdAt`, `updatedAt` | string | ISO 8601. |

**Errors:** `400` `appId` missing.

### POST /api/flags

Create a flag. Variants start empty in every environment.

**Request body:**

| Field | Type | Notes |
|---|---|---|
| `appId` | string | Required. |
| `key` | string | Required, unique per app. Stored exactly as sent: the dashboard normalizes keys to `namespace/snake_case`, but the API does not, and a key that breaks the [naming rules](config-artifact.md#keys) makes validate, generate and publish fail with `500` for every flag in the app until it is fixed. |
| `displayName` | string | Required. |
| `type` | string | Required. `bool`, `string`, `int`, `double`, `date` or `json`. |
| `defaultValues` | object | Required. A value for each of `development`, `beta` and `production`. |
| `description` | string | Optional. |
| `group` | string or null | Optional. |

**Response 201:** the created `Flag`.

**Errors:** `400` invalid body. `409` the key exists in this app.

### GET /api/flags/{id}

Get one flag, with `app.name` and `app.identifier`.

**Errors:** `404` not found.

### PUT /api/flags/{id}

Update a flag. Every field is optional; omitted fields keep their values.

| Field | Type | Notes |
|---|---|---|
| `key` | string | Must equal the stored key. Keys cannot change. |
| `type` | string | Must equal the stored type. Types cannot change. |
| `displayName` | string | |
| `description` | string or null | |
| `group` | string or null | |
| `defaultValues` | object | All three environments. |
| `variants` | object | Environment name to array of [conditional variants](#variant). Replaces the stored variants. A variant with `type: "conditional"` must have at least one condition. |
| `archived` | boolean | `true` archives and sets `archivedAt`; `false` unarchives and clears it. |

**Response 200:** the updated `Flag`.

**Errors:** `400` invalid body, including a conditional variant with no conditions. `404` not found. `409` when the key or type differs; when the flag is archived and the request sends any field other than `archived` (an unchanged `key` or `type` is allowed) ("This flag is archived and locked. Unarchive it before editing."); or when archiving a flag that was never published, which should be deleted instead.

### DELETE /api/flags/{id}

Delete a flag. A flag that was never published can be deleted at once. A published flag must be archived first, and then published at least once while archived, so that apps stop receiving it before it disappears from the dashboard.

**Response 200:** `{ "success": true }`

**Errors:** `404` not found. `409` with "Archive this flag before deleting it." or "Publish the archived flag at least once before deleting it."

## Tests and rollouts

Tests and rollouts are both stored as `TestRollout` records (see [TestRollout](#testrollout)) with `type` `TEST` or `ROLLOUT`. Three sets of routes work on them:

- `/api/test-rollouts` handles both types, and is the only set that completes and abandons them.
- `/api/tests` and `/api/rollouts` filter by type and have their own create bodies.

The dashboard uses all three.

Keys are unique per app and cannot change after creation; a `key` in an update body is ignored. Creating a record whose key already exists fails with `500`, not `409`.

### GET /api/test-rollouts

List an app's tests and rollouts that are not archived, newest first.

**Query:** `appId` (required); `flagId` (optional) keeps only records attached to that flag.

**Response 200:** an array of `TestRollout` objects.

**Errors:** `400` `appId` missing.

### POST /api/test-rollouts

Create a test or rollout. The server generates the bucketing `salt` and derives the `key` from `name`: it lowercases the name, removes every character other than letters, digits and spaces, turns runs of spaces into `_`, replaces a leading non-letter with `test_` or `rollout_`, and truncates to 50 characters.

**Request body:**

| Field | Type | Notes |
|---|---|---|
| `appId` | string | Required. |
| `name` | string | Required. |
| `type` | string | Required. `TEST` or `ROLLOUT`. |
| `description` | string | Optional. |
| `group` | string or null | Optional dashboard-only label. |
| `conditions` | array | Optional entry [conditions](#condition). Default `[]`. |
| `flagIds` | array of string | Optional attached flags. Default `[]`. |
| `variants` | object | Required for `TEST`. Group name to `{ "percentage": integer 0 to 100, "values": {...} }`; percentages must add up to 100 or less. Groups get a `position` in the order sent (see [Group order](#group-order)). |
| `percentage` | integer | Required for `ROLLOUT`. 0 to 100. Rollout values start as `null` in every environment. |

**Response 201:** the created `TestRollout`.

**Errors:** `400` invalid body. `500` the derived key already exists.

### GET /api/test-rollouts/{id}

Get one test or rollout, of either type.

**Errors:** `404` not found.

### PUT /api/test-rollouts/{id}

Update a test or rollout. A field left out keeps its stored value; `null` clears `description`, `group`, `variants` and `rolloutValues`. `variants` and `rolloutValues` replace the stored value as a whole, so send every group or environment, not only the changed part.

| Field | Type |
|---|---|
| `name` | string |
| `description` | string or null |
| `group` | string or null |
| `conditions` | array of [conditions](#condition) |
| `flagIds` | array of string |
| `variants` | object or null; percentages are integers that add up to 100 or less |
| `rolloutValues` | object or null; `{ "development": value, "beta": value, "production": value }` |
| `percentage` | integer, 0 to 100 |
| `archived` | boolean; sets only the flag, without an `outcome` (to finish a test or rollout, use [complete](#post-apitest-rolloutsidcomplete) or [abandon](#post-apitest-rolloutsidarchive)) |

**Response 200:** the updated `TestRollout`.

**Errors:** `400` invalid body. `404` not found. `409` `archived: false` on a completed or abandoned record, which cannot be reactivated.

### DELETE /api/test-rollouts/{id}

Delete a test or rollout of either type.

**Response 200:** `{ "success": true }`

**Errors:** `500` if the record does not exist.

### POST /api/test-rollouts/{id}/complete

Complete a test or rollout: keep what it ships by baking it into every attached flag, then archive it with `outcome: "COMPLETED"`. It runs in one transaction and changes nothing if refused. The result is a draft until the next publish. The behavior is described for dashboard users in [Run an A/B Test](../dashboard/ab-test.md) and [Run a Gradual Rollout](../dashboard/gradual-rollout.md).

**Request body:**

| Field | Type | Notes |
|---|---|---|
| `winner` | string | Required for a test: one of its group names. A rollout takes no `winner`; send `{}` or no body. |

For each attached flag, in each environment where the test or rollout supplies a value (the rollout value, or the winning group's value):

- With no entry conditions, the value becomes the environment's default.
- With entry conditions, a conditional variant with those conditions and the value is appended after the flag's existing conditional variants.

Environments without a value are left alone. A completed rollout's `percentage` is set to 100.

Completion is refused (`409`) when baking would change what some users get compared with the test or rollout at 100%:

- another active test or rollout on the same flag and environment is evaluated after this one and the value would become the default;
- another active test or rollout on the same flag and environment is evaluated before this one and the value would become a conditional variant;
- the value is not valid for the flag's type;
- a flag the bake would change is archived;
- the record is already archived, completed or abandoned;
- the app's config cannot be generated.

The error message lists every flag and environment that blocked completion.

**Response 200:** the `TestRollout` with `archived: true`, `outcome: "COMPLETED"`, `completedAt` and, for a test, `winner`.

**Errors:** `400` a test without a valid `winner`, or a rollout given one. `404` not found. `409` as above. The activity log records action `complete` with `changes.baked` listing each change.

### POST /api/test-rollouts/{id}/archive

Abandon a test or rollout: archive it with `outcome: "ABANDONED"` and bake nothing. Its flag variants leave the next published config, so users go back to what each flag serves without it. A rollout's `percentage` is set to 0. To keep the shipped value instead, use [`POST /api/test-rollouts/{id}/complete`](#post-apitest-rolloutsidcomplete).

**Request body (optional):** `{ "type": "abandon" }`. `"cancel"` is accepted as an older spelling. `"complete"` is rejected with `400`.

**Response 200:** the `TestRollout` with `archived: true`, `archivedAt` and `outcome: "ABANDONED"`.

**Errors:** `400` any other `type`. `404` not found. `409` already archived, completed or abandoned.

### GET /api/tests

List an app's tests (`type` `TEST`), including archived ones, newest first.

**Query:** `appId` (required).

**Errors:** `400` `appId` missing.

### POST /api/tests

Create a test from a group count and a traffic split.

| Field | Type | Notes |
|---|---|---|
| `appId` | string | Required. |
| `key` | string | Required, unique per app. |
| `name` | string | Required. |
| `description` | string | Optional. |
| `group` | string or null | Optional dashboard-only label. |
| `conditions` | array | Required (may be empty). Entry [conditions](#condition). |
| `variantCount` | integer | Required, at least 2. |
| `trafficSplit` | array of number | Required. One percentage per group, adding up to exactly 100. Use whole numbers from 0 to 100: the API checks only the sum, and publishing refuses anything else. |
| `variantNames` | array of string | Required. One unique, non-empty name per group. |

Groups are stored in the order of `variantNames`, each with its `percentage`, a `position`, and `null` values in every environment. `flagIds` starts empty.

**Response 201:** the created `TestRollout`.

**Errors:** `400` invalid body, a split that doesn't add up to 100, mismatched lengths, or empty or repeated names. `500` the key exists.

### GET /api/tests/{id}

Get one test. Rollouts are not found here.

**Errors:** `404` not found.

### PUT /api/tests/{id}

Update a test. Fields: `name`, `description` (string or null), `conditions`, `variants` (replaces all groups; percentages are integers adding up to 100 or less), `flagIds`, `archived` (sets only the flag; to finish a test, use [complete or abandon](#post-apitest-rolloutsidcomplete)). Omitted fields keep their values.

**Response 200:** the updated `TestRollout`.

**Errors:** `400` invalid body. `404` not found. `409` `archived: false` on a completed or abandoned test.

### DELETE /api/tests/{id}

Delete a test.

**Response 200:** `{ "success": true }`

**Errors:** `404` not found.

### GET /api/rollouts

List an app's rollouts (`type` `ROLLOUT`), including archived ones, newest first.

**Query:** `appId` (required).

**Errors:** `400` `appId` missing.

### POST /api/rollouts

Create a rollout.

| Field | Type | Notes |
|---|---|---|
| `appId` | string | Required. |
| `key` | string | Required, unique per app. |
| `name` | string | Required. |
| `description` | string | Optional. |
| `group` | string or null | Optional dashboard-only label. |
| `conditions` | array | Required (may be empty). Entry [conditions](#condition). |
| `percentage` | integer | Required. 0 to 100. |

Rollout values start as `null` in every environment, and `flagIds` starts empty.

**Response 201:** the created `TestRollout`.

**Errors:** `400` invalid body. `500` the key exists.

### GET /api/rollouts/{id}

Get one rollout. Tests are not found here.

**Errors:** `404` not found.

### PUT /api/rollouts/{id}

Update a rollout. Fields: `name`, `description` (string or null), `conditions`, `percentage` (integer 0 to 100), `rolloutValues` (any of `development`, `beta`, `production`; replaces the stored object), `flagIds`, `archived` (sets only the flag; to finish a rollout, use [complete or abandon](#post-apitest-rolloutsidcomplete)). Omitted fields keep their values.

**Response 200:** the updated `TestRollout`.

**Errors:** `400` invalid body. `404` not found. `409` `archived: false` on a completed or abandoned rollout.

### PUT /api/rollouts/{id}/percentage

Set only a rollout's percentage, as the dashboard slider does.

**Request body:** `{ "percentage": 50 }`, a whole number from 0 to 100.

**Response 200:** the updated `TestRollout`.

**Errors:** `400` not a whole number from 0 to 100. `404` not found.

### DELETE /api/rollouts/{id}

Delete a rollout.

**Response 200:** `{ "success": true }`

**Errors:** `404` not found.

## Config

### POST /api/config/validate

Check an app's current draft without publishing.

**Request body:** `{ "appId": "..." }`

**Response 200:**

```json
{
  "errors": [{ "type": "string", "message": "string", "flagKey": "string (optional)" }],
  "warnings": [{ "type": "string", "message": "string", "flagKey": "string (optional)" }]
}
```

Errors block publishing; warnings don't. [Publish Your Changes](../dashboard/publishing.md#validation-errors-and-what-they-mean) explains each check.

**Errors:** `400` invalid body. `404` app not found.

### POST /api/config/generate

Build the config artifact from the current draft without publishing or signing it.

**Request body:** `{ "appId": "..." }`

**Response 200:** the artifact as described in [Config Artifact](config-artifact.md), with `config_version` and `published_at` set to empty strings; publishing assigns them.

**Errors:** `400` invalid body. `404` app not found.

### POST /api/config/publish

**Admin only.** [Rate limited.](#rate-limiting) Validate, version, sign and upload an app's config.

**Request body:**

```json
{ "appId": "...", "changelog": "What changed and why" }
```

`changelog` must not be empty.

The server:

1. Generates the config from the database and validates it. Any blocking error stops the publish with `400` before anything is written.
2. Ensures the app has an `ACTIVE` and a `STANDBY` signing key, promoting or minting keys if needed.
3. Reserves the next version (`YYYY-MM-DD.N`, UTC date) in the publish ledger, under a per-app database lock.
4. Serializes the config once and signs those bytes with a detached JWS (RS256).
5. Uploads `<identifier>/config.json.sig`, then `<identifier>/config.json`, with the headers and metadata listed in [Object storage](../developers/admin/production-deployment.md#object-storage-s3).
6. Writes an archive copy at `<identifier>/config-<version>.json`, used to decode fingerprints. A failure here is logged and does not fail the publish.
7. Records the publish time on every published flag.

If an upload fails before `config.json` is written, the server deletes the signature it uploaded and releases the reserved version. The previous `config.json` is then left without a signature, so apps keep their cached config until the next successful publish.

**Response 200:**

```json
{
  "version": "2026-07-03.2",
  "publishedAt": "2026-07-03T14:05:09.123Z",
  "keyId": "<kid>",
  "signed": true,
  "message": "Configuration published and signed successfully"
}
```

**Response 400 (invalid config):**

```json
{
  "error": "Configuration is invalid and cannot be published",
  "details": "messages joined with '; '",
  "errors": [{ "type": "string", "message": "string", "flagKey": "string (optional)" }],
  "warnings": [{ "type": "string", "message": "string", "flagKey": "string (optional)" }]
}
```

**Errors:** `400` invalid body or config. `404` app not found. `429` rate limited. `500` `{ "error": "Failed to publish configuration" }` for any other failure (storage, signing, database); see [Troubleshooting](troubleshooting.md#publishing-fails). A `500` doesn't always mean nothing was published: if a database write fails after `config.json` was uploaded, the new version is live. Check [`POST /api/config/history`](#post-apiconfighistory) before you retry, or the retry publishes a second version.

### POST /api/config/published

Read the app's live `config.json` from storage, for comparing against the draft.

**Request body:** `{ "appIdentifier": "..." }`

**Response 200:** `{ "config": {...}, "lastModified": "ISO 8601", "etag": "string" }`. If nothing is published yet: `{ "config": null, "message": "No published configuration found" }`.

**Errors:** `400` invalid body. `429` rate limited (it shares the [publish limit](#rate-limiting)). `500` storage read failed for another reason.

### POST /api/config/download

Download the live `config.json` as a file.

**Request body:** `{ "appIdentifier": "..." }`

**Response 200:** pretty-printed JSON with `Content-Disposition: attachment; filename="<identifier>-v<version>.json"`.

**Errors:** `400` invalid body. `500` if the object does not exist or storage fails.

### POST /api/config/history

List an app's publishes, newest first.

**Request body:** `{ "appId": "...", "limit": 10 }`. `limit` is optional and defaults to 10.

**Response 200:** an array of:

| Field | Type | Notes |
|---|---|---|
| `id` | string | |
| `version` | string | `YYYY-MM-DD.N`. |
| `publishedAt` | string | ISO 8601. |
| `publishedBy` | string | Publisher's email, `system` for the initial config, or `System` if unknown. |
| `changelog` | string | |
| `flagCount` | number | |
| `changes` | array, optional | `{ "type": "flag", "action": "added" \| "modified" \| "removed", "key": "...", "name": "..." }`. Changed tests and rollouts are listed too, also with `"type": "flag"` (a known issue), so `key` may name a test or rollout. |

**Errors:** `400` invalid body.

### POST /api/config/decode

Decode a [config fingerprint](config-fingerprint.md) reported by an app into the flag values it was using.

**Request body:** `{ "appId": "...", "code": "<fingerprint>" }`

The version inside the fingerprint selects the artifact: the archive copy `<identifier>/config-<version>.json`, or the live `config.json` if it has that version.

**Response 200:**

```json
{
  "version": "2026-07-03.2",
  "env": "production",
  "publishedAt": "ISO 8601",
  "appIdentifier": "string",
  "flags": {
    "store/new_paywall": { "type": "bool", "value": true, "reason": "production default" }
  }
}
```

Each flag resolves to its `type`, the `value` the device saw and the `reason` it got that value: `"<env> default"`, `"conditional variant (order N)"`, `"test \"<key>\" group \"<group>\""`, `"rollout \"<key>\""` or `"unrecognized variant (order N)"`.

**Errors:** `400` invalid body. `401` not signed in. `404` app not found, or no artifact for that version (only versions published with archiving can be decoded). `422` the fingerprint is malformed or doesn't match the artifact.

## Bootstrap files

These routes produce the bootstrap file an app ships with: the config URL, the trusted public keys and the fetch policy. How each SDK uses it is covered in [Swift installation](../developers/swift/installation.md) and [Android installation](../developers/android/installation.md).

Before building the key list, the server makes sure the app has an `ACTIVE` key and at least one `STANDBY` key, promoting the oldest standby or minting keys as needed. Minting needs [signing-key protection](../developers/admin/configuration.md#signing-key-protection). The list holds the `ACTIVE` key first, then every `STANDBY` key; `RETIRED` keys are left out.

### GET /api/bootstrap/plist

Download `BuntingConfig.plist` for the Swift SDK.

**Query:** `appId` or `appIdentifier` (one is required).

**Response 200:** `application/x-plist`, `Content-Disposition: attachment; filename="BuntingConfig.plist"`, `Cache-Control: private, no-cache`. Keys:

- `endpoint_url`: the app's `artifactUrl`.
- `public_keys`: array of `{ kid, pem }`.
- `fetch_policy`: the app's `{ min_interval_seconds, hard_ttl_days }`. If the app's stored policy lacks a value, `min_interval_seconds` defaults to 21600 and `hard_ttl_days` to 7.

**Errors:** `400` neither parameter. `404` app not found. `500` the keys could not be ensured, for example because no signing-key protection is configured.

### OPTIONS /api/bootstrap/plist

CORS preflight. Returns `200` with `Access-Control-Allow-Origin: *` and `Access-Control-Allow-Methods: GET`. Like every non-public route, it still requires a signed-in identity.

### GET /api/bootstrap/json

Download `bunting_config.json`, the platform-neutral bootstrap document the Android SDK uses.

**Query:** `appId` or `appIdentifier` (one is required).

**Response 200:** `application/json`, `Content-Disposition: attachment; filename="bunting_config.json"`, `Cache-Control: private, no-cache`, `Access-Control-Allow-Origin: *`. Same content as the plist, plus `app_identifier`:

```json
{
  "app_identifier": "my-app",
  "endpoint_url": "https://cdn.example.com/my-app/config.json",
  "public_keys": [{ "kid": "<kid>", "pem": "-----BEGIN PUBLIC KEY-----\n..." }],
  "fetch_policy": { "min_interval_seconds": 21600, "hard_ttl_days": 7 }
}
```

**Errors:** as for the plist.

### OPTIONS /api/bootstrap/json

CORS preflight, as for the plist.

## Signing keys

Each key has a `status`: `ACTIVE` (exactly one per app; signs publishes), `STANDBY` (trusted by apps through bootstrap files, not signing) or `RETIRED` (left out of bootstrap files, can never be activated again, and the only status that can be deleted). A key's `kid` is 32 lowercase hex characters, unique on the instance. Rotation and recovery procedures are in [Signing Keys & Security Operations](../developers/admin/key-management.md).

Private keys are never returned, except passphrase-encrypted by [`POST /api/keys/export`](#post-apikeysexport).

### GET /api/keys

List an app's keys: `ACTIVE` first, then `STANDBY`, then `RETIRED`, newest first within each.

**Query:** `appId` (required).

**Response 200:**

```json
{
  "app": "My App",
  "keys": [
    { "id": "string", "kid": "string", "publicKey": "PEM", "algorithm": "RS256", "status": "ACTIVE", "createdAt": "ISO 8601" }
  ]
}
```

**Errors:** `400` `appId` missing. `404` app not found.

### POST /api/keys

**Admin only.** Generate a new RSA-2048 key pair as `STANDBY`. The private key is encrypted before it is stored.

**Request body:** `{ "appId": "..." }`

**Response 201:** `{ "kid", "publicKey", "algorithm": "RS256", "status": "STANDBY", "createdAt", "message": "Signing key created successfully" }`

**Errors:** `400` invalid body. `404` app not found.

### PUT /api/keys

**Admin only.** Rotate: activate a `STANDBY` key. The previous `ACTIVE` key becomes `STANDBY` in the same transaction. Same effect as `PUT /api/keys/{id}` with `{ "status": "ACTIVE" }`.

**Request body:** `{ "appId": "...", "newKeyId": "<kid>" }`

**Response 200:** `{ "message": "Key rotation completed successfully", "activeKeyId": "<kid>", "previousActiveKeyId": "<kid> or null" }`

**Errors:** `400` invalid body. `404` app or key not found. `409` the key is `RETIRED`.

### GET /api/keys/{id}

Get one key. `{id}` is the key's `kid`.

**Query:** `appId` (required).

**Response 200:** `{ "key": { "id", "kid", "publicKey", "algorithm", "status", "createdAt", "app": { "id", "name", "identifier" } } }`

**Errors:** `400` `appId` missing. `404` not found.

### PUT /api/keys/{id}

**Admin only.** Change a key's status. `{id}` is the `kid`.

**Query:** `appId` (required).

**Request body:** `{ "status": "ACTIVE" }` or `{ "status": "RETIRED" }`.

| `status` | Allowed from | Effect |
|---|---|---|
| `ACTIVE` | `STANDBY` | The key signs from now on; the previous `ACTIVE` key becomes `STANDBY`. |
| `RETIRED` | `STANDBY` | The key leaves bootstrap files and can never be activated again. |

`STANDBY` cannot be set directly. Setting the status a key already has changes nothing.

**Response 200:** `{ "message": "Signing key activated" | "Signing key retired", "keyId", "status", "previousActiveKeyId" }` (`previousActiveKeyId` only when activating).

**Errors:** `400` `appId` missing or invalid status. `404` not found. `409` activating a `RETIRED` key or retiring the `ACTIVE` key.

### DELETE /api/keys/{id}

**Admin only.** Delete a `RETIRED` key. The private key is destroyed; export it first if you might need it. `{id}` is the `kid`.

**Query:** `appId` (required).

**Response 200:** `{ "message": "Signing key deleted successfully", "keyId": "<kid>" }`

**Errors:** `400` `appId` missing. `404` not found. `409` the key is `ACTIVE` or `STANDBY`.

### POST /api/keys/export

**Admin only.** Export a private key, encrypted with a passphrase, for backup or for import into another instance. The response is a download (`Content-Disposition: attachment; filename="bunting-key-<identifier>-<kid>.json"`, `Cache-Control: no-store`). The format is described in [Export and import](../developers/admin/key-management.md#export-and-import-keys).

**Request body:** `{ "keyId": "<kid>", "passphrase": "at least 12 characters" }`

**Response 200:**

```json
{
  "format": "bunting-signing-key",
  "formatVersion": 1,
  "appIdentifier": "string",
  "kid": "string",
  "algorithm": "RS256",
  "status": "ACTIVE",
  "createdAt": "ISO 8601",
  "kdf": { "name": "scrypt", "N": 131072, "r": 8, "p": 1, "salt": "base64" },
  "cipher": { "name": "aes-256-gcm", "iv": "base64", "tag": "base64" },
  "ciphertext": "base64"
}
```

**Errors:** `400` invalid body or a passphrase under 12 characters. `404` key not found.

### POST /api/keys/import

**Admin only.** Import an exported key into an app as `STANDBY`, keeping its `kid`. Activate it afterwards with [`PUT /api/keys/{id}`](#put-apikeysid).

**Request body:** `{ "appId": "...", "passphrase": "at least 12 characters", "envelope": { "...": "the export file, unchanged" } }`

**Response 201:** `{ "kid", "publicKey", "algorithm": "RS256", "status": "STANDBY", "createdAt", "message": "Signing key imported as standby" }`

**Errors:** `400` invalid envelope, KDF parameters out of range, wrong passphrase, a tampered file, or a key that is not RSA of at least 2048 bits. `404` app not found. `409` a key with the same `kid` or the same key material already exists on this instance.

### GET /api/keys/public

List an app's trusted public keys: the same set as the bootstrap files.

**Query:** `appId` or `appIdentifier` (one is required).

**Response 200** (`Cache-Control: public, max-age=3600, stale-while-revalidate=86400`, `Access-Control-Allow-Origin: *`):

```json
{
  "app_identifier": "string",
  "keys": [
    { "kid": "string", "pem": "string", "algorithm": "RS256", "status": "ACTIVE", "active": true, "created_at": "ISO 8601" }
  ],
  "key_count": 2,
  "active_keys": 1,
  "generated_at": "ISO 8601"
}
```

Despite the public cache and CORS headers, this route requires a signed-in identity, and no SDK calls it.

**Errors:** `400` neither parameter. `404` app not found or no trusted keys.

### OPTIONS /api/keys/public

CORS preflight. Returns `200` with `Access-Control-Allow-Origin: *` and `Access-Control-Allow-Methods: GET`. Like every non-public route, it still requires a signed-in identity.

## Users and access

### GET /api/me

The caller's identity and role, resolved exactly as authorization resolves them. Any signed-in user.

**Response 200** (`Cache-Control: private, no-store`):

```json
{ "email": "string", "role": "ADMIN", "name": "string or null", "image": "string or null", "authMode": "oidc" }
```

`name` and `image` come from the user record, which exists only for users who signed in through `oidc` mode. `authMode` is `oidc` or `proxy`.

**Errors:** `401` not signed in.

### GET /api/users

**Admin only.** List users who have signed in through `oidc` mode, newest first.

**Response 200:** an array of `{ "id", "email", "name", "image", "role", "createdAt", "lastActiveAt" }`.

### PATCH /api/users

**Admin only.** Change a user's stored role.

**Request body:** `{ "userId": "...", "role": "ADMIN" | "DEVELOPER" }`

The stored role is not what authorization uses: in `oidc` mode each sign-in resets it from the access list, and in `proxy` mode it is never read. To change what someone can do, change their [access list](#post-apiaccess-list) entry. See [Changing a role](../developers/admin/authentication.md#changing-a-role).

**Response 200:** the updated user.

**Errors:** `400` invalid body, or an admin demoting themselves. `404` user not found.

### GET /api/access-list

**Admin only.** List access-list entries, newest first, with `createdBy` (`id`, `email`, `name`).

**Response 200:** an array of:

| Field | Type | Notes |
|---|---|---|
| `id` | string | |
| `type` | string | `EMAIL` or `DOMAIN`. |
| `value` | string | `user@example.com` or `@example.com`, lowercase. |
| `role` | string | `ADMIN` or `DEVELOPER`. |
| `createdAt` | string | ISO 8601. |
| `createdBy` | object or null | |

### POST /api/access-list

**Admin only.** Add an entry.

**Request body:** `{ "type": "EMAIL" | "DOMAIN", "value": "...", "role": "ADMIN" | "DEVELOPER" }`. An `EMAIL` value must contain `@`; a `DOMAIN` value must start with `@`. Values are stored lowercase.

**Response 200:** the created entry.

**Errors:** `400` invalid body, bad format, or `{ "error": "Entry already exists" }`.

### DELETE /api/access-list

**Admin only.** Remove an entry. This does not end sessions that are already signed in; see [Revoking access](../developers/admin/authentication.md#revoking-access).

**Query:** `id` (required).

**Response 200:** `{ "success": true }`

**Errors:** `400` `id` missing. `500` no entry with that ID.

### GET /api/activity

**Admin only.** Read the change trail: who created, changed, archived, completed or deleted flags, tests, rollouts, apps, signing keys, users and access-list entries. It is separate from the publish history.

**Query (all optional):**

| Parameter | Notes |
|---|---|
| `appId` | Only this app's entries. |
| `entityType` | `flag`, `test`, `rollout`, `app`, `signing_key`, `user` or `access_list`. |
| `entityId` | One entity's history; pair it with `entityType`. |
| `limit` | Default 100, at most 500. A missing, zero or non-numeric value gives 100. |

**Response 200:** newest first, an array of:

| Field | Type | Notes |
|---|---|---|
| `id` | string | |
| `actor` | string | The signed-in user's email, or `unknown` if it couldn't be resolved. |
| `action` | string | `create`, `update`, `delete`, `archive`, `unarchive`, `complete`, `abandon`, `activate`, `retire`, `export` or `import`. |
| `entityType` | string | |
| `entityId` | string | |
| `appId` | string or null | `null` for users and access-list entries. |
| `summary` | string or null | One-line description. |
| `changes` | object or null | Extra detail, such as the baked values of a completion. |
| `createdAt` | string | ISO 8601. |

## Operations

### GET /api/health

Liveness and database check. Public: no sign-in needed. Runs `SELECT 1`.

**Response 200:** `{ "status": "ok", "db": "up" }`

**Response 503:** `{ "status": "degraded", "db": "down" }`. The body never includes connection details.

### GET /api/auth/{...nextauth}

The Auth.js endpoints that run sign-in in `oidc` mode: sign-in pages and redirects (`/api/auth/signin`), provider callbacks (`/api/auth/callback/<provider>`), `/api/auth/session`, `/api/auth/csrf`, `/api/auth/providers` and the sign-out page. Public. Their behavior is Auth.js's own; see [Authentication & Access Control](../developers/admin/authentication.md).

### POST /api/auth/{...nextauth}

The Auth.js form posts: starting a sign-in (`/api/auth/signin/<provider>`), callbacks that post back, and `/api/auth/signout`. Public.

### GET /api/crypto/test

**Admin only**, and `404` in production. A development check of key generation and signing.

**Query:** `type` is `full` (default, an end-to-end sign-and-verify run), `keygen`, or `publickeys` (creates a temporary app, checks key distribution, then deletes it).

**Response 200:** a test report with a `timestamp`; `full` adds `summary.overallSuccess`.

### POST /api/crypto/test

**Admin only**, and `404` in production. Checks the header format of a compact JWS. It does not verify the signature.

**Request body:** `{ "jws": "..." }`

**Response 200:** `{ "formatValidation": {...}, "timestamp": "ISO 8601" }`

**Errors:** `400` `jws` missing.

## Shared types

### Condition

Used in flag variants and as test and rollout entry conditions. All conditions in a list must match (AND).

```json
{
  "type": "app_version",
  "operator": "greater_than_or_equal",
  "values": ["2.0.0"]
}
```

- `type`: `app_version`, `os_version`, `build_number`, `platform`, `device_class`, `device_model`, `region`, `language` or `custom_attribute`.
- `operator`: `equals`, `does_not_equals`, `in`, `not_in`, `greater_than`, `less_than`, `greater_than_or_equal`, `less_than_or_equal`, `between` or `custom`.
- `values`: strings. For `custom_attribute`, `values[0]` is the attribute name.

Which operators apply to which types, and how the SDKs compare values, is defined in [Config Artifact](config-artifact.md). Test and rollout routes keep only these three fields; flag variants store conditions as sent (the dashboard adds an `id`).

### Variant

An element of a flag's per-environment `variants` array. Every stored element is published as a conditional variant; test and rollout variants in the artifact come from the tests and rollouts attached to the flag, not from this array.

```json
{ "type": "conditional", "order": 0, "conditions": [ { "type": "platform", "operator": "in", "values": ["ios"] } ], "value": true }
```

- `type`: send `conditional`. The server requires at least one condition only when `type` is `conditional`, and publishing does not check again, so a variant sent without `type` and without conditions would publish as a variant that matches everyone.
- `order`: evaluation position; the first matching variant wins.
- `conditions`: [conditions](#condition), all of which must match.
- `value`: the value served when the variant matches.

The dashboard also stores `id` and `name` on each variant; they are not published. How variants appear in the artifact is described in [Config Artifact](config-artifact.md).

### TestRollout

```json
{
  "id": "string",
  "key": "string",
  "name": "string",
  "description": "string or null",
  "group": "string or null",
  "type": "TEST",
  "salt": "string",
  "conditions": [],
  "variants": { "control": { "percentage": 50, "position": 0, "values": { "development": null, "beta": null, "production": null } } },
  "percentage": null,
  "rolloutValues": null,
  "flagIds": ["<flag id>"],
  "archived": false,
  "archivedAt": null,
  "outcome": null,
  "completedAt": null,
  "winner": null,
  "appId": "string",
  "createdAt": "ISO 8601",
  "updatedAt": "ISO 8601"
}
```

- `variants` is set for tests: group name to `{ percentage, position, values }`. `values` is keyed by environment; each entry is either a map of flag ID to value, or a single value (not an object or array) used for every attached flag. A group without a value for a flag in an environment is left out of that flag's test variant there, so its users fall through to the next variant or the default.
- `percentage` and `rolloutValues` are set for rollouts. `rolloutValues` is keyed by environment in the same way as a group's `values`.
- `outcome` is `COMPLETED`, `ABANDONED`, or `null` while active (and for records archived before outcomes were recorded). `winner` is set on a completed test.

### Group order

SDKs assign users to test groups by cumulative percentage in the order of the artifact's groups, so that order decides who lands where. It comes from each group's integer `position`, because the database does not keep JSON key order.

The server owns positions. When an update writes `variants`, a group sent without a whole-number `position` keeps the stored position of the group with the same name, or is placed after the highest position. Positions that are sent are used as given. A group renamed without its `position` therefore counts as a new group and moves to the end. Tests stored before positions existed keep their published order until their first edit records it.
