# Admin API

The admin exposes a REST API under `/api`. Requests and responses use `application/json` unless noted. This page summarizes authentication, the error envelope, and the endpoint groups; for exhaustive request/response shapes see the source reference in the admin repository: [`docs/api-reference.md`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/docs/api-reference.md).

## Authentication

Authentication is enforced globally in edge middleware: every request except the public routes (`/api/auth/*`, `/api/health`, `/auth/*`, static assets, and `/`) must carry a valid identity, or the middleware returns `401` (for `/api/*`) or redirects to sign-in. Two auth modes are selected by `AUTH_MODE` (default `oidc`):

- **`oidc`**: NextAuth.js with a JWT session strategy. Providers configured via environment variables: Google, GitHub, Microsoft (Azure AD), a generic OIDC provider, and Resend (magic-link email).
- **`proxy`**: identity read from a trusted reverse-proxy header (optionally a signed JWT).

Roles are `ADMIN` or `DEVELOPER`. On a genuinely fresh install (empty access list, no admin yet), the first authenticated user is automatically granted `ADMIN`; subsequent users default to `DEVELOPER` unless their email or domain appears in the access list with an explicit role. Developers may author apps, flags, tests, and rollouts but may not publish or manage keys, users, or the access list.

Authorization is enforced per route: ADMIN-only routes return `403` for an authenticated non-admin and `401` if unauthenticated. See [Authentication](../developers/admin/authentication.md) for setup.

### ADMIN-only routes

`POST /api/config/publish` · `POST/PUT /api/keys` · `PUT/DELETE /api/keys/[id]` · `GET /api/activity` · `/api/users` · `/api/access-list` · the `/api/crypto/test` diagnostic.

## Error envelope

All error responses follow:

```json
{ "error": "Human-readable message" }
```

Zod validation failures additionally include a `details` array of issues:

```json
{ "error": "Invalid request data", "details": [] }
```

Common status codes: `400` bad input, `401` unauthorized, `403` forbidden (role), `404` not found, `409` conflict (duplicate key/identifier), `429` rate-limited (publish), `500` server error.

## Endpoint groups

### Apps

| Endpoint | Purpose |
|---|---|
| `GET /api/apps` | List all apps with flag/test-rollout counts. |
| `POST /api/apps` | Create an app and publish an initial empty config to S3 (`409` on duplicate identifier). |
| `GET /api/apps/[id]` | Get one app. |
| `PUT /api/apps/[id]` | Update an app; changing `identifier` re-derives the artifact URL. |
| `DELETE /api/apps/[id]` | Delete an app (cascades to flags, test-rollouts, audit logs). |

### Flags

| Endpoint | Purpose |
|---|---|
| `GET /api/flags?appId=<id>` | List flags for an app. |
| `POST /api/flags` | Create a flag (lowercase wire types `bool`, `string`, `int`, `double`, `date`, `json`; `409` on duplicate key per app). |
| `GET /api/flags/[id]` | Get one flag. |
| `PUT /api/flags/[id]` | Update a flag; `archived: true` also stamps `archivedAt`. |
| `DELETE /api/flags/[id]` | Hard-delete a flag. |

!!! note
    The database stores flag `type` as an uppercase Prisma enum (`BOOL`); the wire format and config artifact use lowercase (`bool`).

### Tests, rollouts, and the unified interface

`/api/tests` and `/api/rollouts` provide typed CRUD over `TestRollout` records (`type = TEST` or `ROLLOUT`), including `PUT /api/rollouts/[id]/percentage` for lightweight slider updates. Salts are generated server-side on creation and are immutable.

`/api/test-rollouts` is the **primary interface used by the front-end**: it operates on both record types without type filtering, auto-generates `key` from `name` on create, and adds `POST /api/test-rollouts/[id]/archive` (body `{ "type": "cancel" }` or `{ "type": "complete" }`; for rollouts this sets the percentage to 0 or 100 respectively).

### Config and publishing

| Endpoint | Purpose |
|---|---|
| `POST /api/config/validate` | Validate current database state for an app; returns blocking `errors` and informational `warnings`. |
| `POST /api/config/generate` | Generate the [config artifact](config-artifact.md) from database state without publishing (no `config_version`/`published_at`). |
| `POST /api/config/publish` | **Admin only**, rate-limited (20 req/min per client IP, `429` with `Retry-After`). Validates, assigns the next `YYYY-MM-DD.N` version, signs with a detached JWS (RS256), and uploads `config.json` + `config.json.sig` to S3. Requires a non-empty `changelog`. Any blocking validation error rejects with `400` before anything is written. |
| `POST /api/config/published` | Fetch the currently published config from S3 for change comparison. |
| `POST /api/config/download` | Download the published config as a file attachment. |
| `POST /api/config/history` | Publish history (version, publisher, changelog, per-flag changes). |
| `POST /api/config/decode` | Decode a client [config fingerprint](config-fingerprint.md) against the retained artifact for its version; returns resolved per-flag values. `404` if no retained artifact exists for that version, `422` if the code is malformed for the artifact. |

### Bootstrap

| Endpoint | Purpose |
|---|---|
| `GET /api/bootstrap/plist?appId=<id>` (or `?appIdentifier=`) | Download `BuntingConfig.plist` for the Swift SDK: endpoint URL, public keys, fetch policy (defaults 21600 s min interval / 7 day hard TTL). |
| `GET /api/bootstrap/json?appId=<id>` (or `?appIdentifier=`) | Platform-neutral bootstrap document (`bunting_config.json`), consumed directly by Android and other clients; additionally includes `app_identifier`. |

### Keys

Mutating key endpoints are **Admin only**; reads require any authenticated session. Private keys are never returned, and are encrypted before persistence.

| Endpoint | Purpose |
|---|---|
| `GET /api/keys?appId=<id>` | List signing keys for an app (public halves only). |
| `POST /api/keys` | Generate a new RSA key pair; activating it deactivates existing active keys. |
| `PUT /api/keys` | Rotate: deactivate all active keys and activate the named key. |
| `GET/PUT/DELETE /api/keys/[id]?appId=<appId>` | Get, activate/deactivate, or delete a key by `kid`. The active key cannot be deleted; deactivate it first. |
| `GET /api/keys/public?appId=<id>` | All public keys (active first), CDN-cacheable and CORS-enabled; intended for SDK distribution. |

See [Key management](../developers/admin/key-management.md) for the rotation workflow.

### Users and access list

**Admin only.** `GET /api/users` lists users; `PATCH /api/users` changes a user's role (`ADMIN` or `DEVELOPER`; self-demotion is rejected). `/api/access-list` manages pre-authorized `EMAIL` or `DOMAIN` entries with an assigned role; values are stored lowercased and duplicates rejected.

### Activity

**Admin only.** `GET /api/activity` reads the entity change trail (creates, updates, deletes, archives, and key rotations across flags, tests, rollouts, apps, keys, users, and access-list entries), filterable by `appId`, `entityType`, and `entityId`. This is distinct from the publish ledger.

### Health

`GET /api/health` is **public** (whitelisted in middleware). Returns `200 {"status": "ok", "db": "up"}` when the process is up and the database answers, or `503 {"status": "degraded", "db": "down"}`. The 503 body deliberately leaks no connection details.

### Dev/test utilities

`GET/POST /api/crypto/test` runs internal crypto validation. It is **Admin only and disabled in production**: both handlers return `404` when `NODE_ENV === "production"`.
