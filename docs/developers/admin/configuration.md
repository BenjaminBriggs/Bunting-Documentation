# Configuration Reference

Bunting Admin is configured entirely through environment variables. This page lists every variable the admin reads, and it is the only page that does: other pages link here rather than repeating them.

Where you set them depends on how you deploy:

- **Deploy bundle (Docker Compose):** copy `.env.example` to `.env` in the bundle directory. See [Docker Compose (production)](production-deployment.md#docker-compose-production).
- **Render:** the blueprint generates the secrets and prompts for the rest. See [Render](production-deployment.md#render).
- **Anywhere else:** pass them to the container with your orchestrator.

The admin repository's [`.env.example`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/.env.example) is a commented template of the same variables for local and production use.

In the tables below, **Required** means the production container will not serve requests without it. What happens when a required value is missing is described in [Boot sequence](production-deployment.md#boot-sequence).

## Core

| Variable | Required | Default | Description |
|---|---|---|---|
| `DATABASE_URL` | Yes | None | PostgreSQL connection string, for example `postgresql://user:pass@host:5432/bunting?sslmode=require`. Used by the app (through the Prisma `pg` driver adapter) and by `prisma migrate deploy`, which the container runs on every boot. The deploy bundle builds it from `POSTGRES_PASSWORD` unless you set it yourself. |
| `NEXTAUTH_SECRET` | Yes | None | Secret that signs and encrypts session cookies. Generate one with `openssl rand -hex 32`. Changing it signs every user out. The boot check requires this exact name, even though Auth.js would also accept `AUTH_SECRET`. |
| `NEXTAUTH_URL` | Recommended | None | Public origin of the admin, without a path, for example `https://admin.example.com`. Auth.js uses it to build OAuth callback URLs (`<NEXTAUTH_URL>/api/auth/callback/<provider>`); if it is unset, Auth.js derives the origin from the request's `X-Forwarded-Host` (or `Host`) and `X-Forwarded-Proto` headers. Setting it does not count as trusting the host; see `AUTH_TRUST_HOST`. |
| `AUTH_URL` | No | None | Alternative to `NEXTAUTH_URL` (Auth.js prefers it when both are set). Unlike `NEXTAUTH_URL`, setting it also satisfies the trusted-host requirement. |
| `AUTH_TRUST_HOST` | Yes, in `oidc` mode, unless `AUTH_URL` is set | None | Set to `true` when a reverse proxy (Caddy, nginx, Render, a load balancer) sets the `Host` header. Without it or `AUTH_URL`, the production boot check fails because Auth.js would reject every sign-in with `UntrustedHost`. Any non-empty value counts. The deploy bundle and the Render blueprint set it for you. |
| `LOG_LEVEL` | No | `info` in production, `debug` otherwise | Log verbosity: `trace`, `debug`, `info`, `warn`, `error`, `fatal` or `silent`; `silent` must be lowercase, the others work in any case. Logs are JSON on stdout. Any other value makes the logger throw when it loads, so the API routes answer `500`; `/api/health` still answers, so a health check won't catch it. |

## Authentication

How these combine is explained in [Authentication & Access Control](authentication.md).

| Variable | Required | Default | Description |
|---|---|---|---|
| `AUTH_MODE` | No | `oidc` | `oidc` (the admin runs sign-in itself) or `proxy` (a trusted reverse proxy authenticates users). Any other value fails the boot check. |
| `OIDC_ISSUER` | In `oidc` mode, one provider is required | None | Issuer URL of any OpenID Connect provider (Okta, Auth0, Keycloak, Entra ID, Google Workspace). The provider is enabled only when `OIDC_ISSUER`, `OIDC_CLIENT_ID` and `OIDC_CLIENT_SECRET` are all set. Callback path: `/api/auth/callback/oidc`. |
| `OIDC_CLIENT_ID` | With `OIDC_ISSUER` | None | Client ID for the generic OIDC provider. |
| `OIDC_CLIENT_SECRET` | With `OIDC_ISSUER` | None | Client secret for the generic OIDC provider. |
| `OIDC_PROVIDER_NAME` | No | `SSO` | The generic OIDC provider's name inside Auth.js. It has no visible effect: the sign-in button always reads **Continue with SSO**. |
| `OIDC_SCOPES` | No | `openid email profile` (the Auth.js default) | Space-separated scopes requested from the OIDC provider. The admin needs an `email` claim. |
| `GOOGLE_CLIENT_ID` | No | None | Google OAuth client ID. Google sign-in is enabled when this and `GOOGLE_CLIENT_SECRET` are set. Callback path: `/api/auth/callback/google`. |
| `GOOGLE_CLIENT_SECRET` | With `GOOGLE_CLIENT_ID` | None | Google OAuth client secret. |
| `GITHUB_CLIENT_ID` | No | None | GitHub OAuth app client ID. GitHub sign-in is enabled when this and `GITHUB_CLIENT_SECRET` are set. Callback path: `/api/auth/callback/github`. |
| `GITHUB_CLIENT_SECRET` | With `GITHUB_CLIENT_ID` | None | GitHub OAuth app client secret. |
| `MICROSOFT_CLIENT_ID` | No | None | Microsoft Entra ID application (client) ID. Microsoft sign-in is enabled when this and `MICROSOFT_CLIENT_SECRET` are set. Callback path: `/api/auth/callback/azure-ad`. |
| `MICROSOFT_CLIENT_SECRET` | With `MICROSOFT_CLIENT_ID` | None | Microsoft Entra ID client secret. |
| `MICROSOFT_TENANT_ID` | For the Microsoft button to appear | None | The sign-in page shows the Microsoft button only when this is set as well. Its value is not used: it does **not** restrict which tenant can sign in. See [Microsoft Entra ID](authentication.md#microsoft-entra-id). |
| `AUTH_MICROSOFT_ENTRA_ID_ISSUER` | No | `https://login.microsoftonline.com/common/v2.0` | Read by Auth.js, not by Bunting's own code. Set it to `https://login.microsoftonline.com/<tenant-id>/v2.0` to accept only accounts from your Entra tenant. |
| `RESEND_API_KEY` | No | None | Enables magic-link email sign-in through Resend. **Do not set it in this release**: see [Email magic links](authentication.md#email-magic-links-resend). |
| `EMAIL_FROM` | With `RESEND_API_KEY` | None | Sender address for magic-link emails. |
| `AUTH_PROXY_EMAIL_HEADER` | No | `x-forwarded-email` | In `proxy` mode, the request header carrying the signed-in user's email. Ignored when `AUTH_PROXY_JWKS_URL` is set. |
| `AUTH_PROXY_JWKS_URL` | No | None | In `proxy` mode, the proxy's JWKS URL. When set, identity comes only from a signed JWT verified against these keys, and the plain email header is ignored. |
| `AUTH_PROXY_JWT_HEADER` | With `AUTH_PROXY_JWKS_URL` | None | Header carrying the proxy's signed JWT, for example `cf-access-jwt-assertion`. Missing it fails the boot check when `AUTH_PROXY_JWKS_URL` is set. |
| `AUTH_PROXY_JWT_AUDIENCE` | With `AUTH_PROXY_JWKS_URL` | None | Expected `aud` claim of the proxy's JWT. Missing it fails the boot check when `AUTH_PROXY_JWKS_URL` is set. |
| `AUTH_PROXY_JWT_EMAIL_CLAIM` | No | `email` | JWT claim that holds the user's email. |
| `DEV_ADMIN_EMAIL` | Must be unset in production | None | Leftover development setting. The admin never uses its value, but if it is present at all in production the boot check refuses to start. |
| `DEV_ADMIN_PASSWORD` | Must be unset in production | None | As `DEV_ADMIN_EMAIL`. |
| `DISABLE_DEV_AUTH` | Must be unset in production | None | As `DEV_ADMIN_EMAIL`. |
| `VERCEL` | No | Set by the platform | Set automatically on Vercel. Counts as `AUTH_TRUST_HOST`. Bunting does not support running on Vercel; see [Other platforms](production-deployment.md#other-platforms). |
| `CF_PAGES` | No | Set by the platform | Set automatically on Cloudflare Pages. Counts as `AUTH_TRUST_HOST`. |

In `oidc` mode in production, at least one provider (generic OIDC, Google, GitHub, Microsoft, or `RESEND_API_KEY` with `EMAIL_FROM`) must be configured or the boot check fails.

## Storage

How storage and the public URL fit together is described in [Object storage](production-deployment.md#object-storage-s3) and [CDN and signature delivery](production-deployment.md#cdn-and-signature-delivery).

| Variable | Required | Default | Description |
|---|---|---|---|
| `S3_BUCKET` | Yes | None | The single bucket every app publishes to, under `<app-identifier>/`. Missing it fails the boot check. |
| `S3_REGION` | No | `us-east-1` | Region for the S3 client. Use `auto` for Cloudflare R2. Also the fallback region for KMS. |
| `S3_ENDPOINT` | For non-AWS storage | None (AWS S3) | Endpoint of an S3-compatible store (MinIO, Cloudflare R2, Backblaze B2). The client always uses path-style addressing. |
| `S3_ACCESS_KEY_ID` | No | None | Explicit S3 access key. Used only when `S3_SECRET_ACCESS_KEY` is also set; otherwise the AWS default credential chain applies (environment, task role, instance profile). |
| `S3_SECRET_ACCESS_KEY` | With `S3_ACCESS_KEY_ID` | None | Explicit S3 secret key. |
| `CDN_BASE_URL` | Strongly recommended | Derived (see description) | Public base URL apps download configs from, without a trailing path: an app's URL is `<CDN_BASE_URL>/<app-identifier>/config.json`. If unset, the admin derives `<S3_ENDPOINT>/<S3_BUCKET>/...` when `S3_ENDPOINT` is set, or `https://<S3_BUCKET>.s3.<S3_REGION>.amazonaws.com/...` otherwise. The URL is fixed for each app when the app is created and is compiled into the apps you ship, so set this before creating your first app. |

## Signing-key protection

At least one scheme must be configured, or the boot check fails. If both are set, KMS is used for every key, and keys already stored with the local scheme can no longer be decrypted, so publishing fails. Pick one scheme before you create your first app; read [Protect private keys at rest](key-management.md#protect-private-keys-at-rest) before changing either variable.

| Variable | Required | Default | Description |
|---|---|---|---|
| `SIGNING_KEY_KMS_KEY_ID` | One of the two | None | AWS KMS key ID, ARN or alias. Private signing keys are encrypted with KMS before they are stored. |
| `SIGNING_KEY_SECRET` | One of the two | None | Passphrase for local AES-256-GCM encryption of private signing keys. Generate one with `openssl rand -hex 32` and back it up: a database restored without it cannot sign configs. |
| `AWS_REGION` | No | `S3_REGION`, then `us-east-1` | Region of the KMS key. Only the KMS client reads it; the S3 client always uses `S3_REGION`. |

The KMS client always authenticates through the AWS default credential chain (the standard `AWS_*` variables, a task role or an instance profile), never with `S3_ACCESS_KEY_ID`.

## Deploy bundle

These variables belong to the deploy bundle's `compose.yaml` and its helper containers, not to the admin process. Its `.env.example` marks which are required.

| Variable | Required | Default | Description |
|---|---|---|---|
| `BUNTING_VERSION` | Yes | Pinned in each release bundle | Image tag of `ghcr.io/benjaminbriggs/bunting-admin` to run. Change it to upgrade. |
| `BUNTING_SITE_ADDRESS` | Yes | None | Domain Caddy serves and gets a certificate for, for example `admin.example.com`. |
| `POSTGRES_PASSWORD` | Yes | None | Password for the bundled Postgres. Also used to build the default `DATABASE_URL`. |
| `BACKUP_INTERVAL_SECONDS` | No | `86400` | How often the `backup` container runs `pg_dump`. |
| `BACKUP_KEEP_DAYS` | No | `14` | Local dumps older than this are deleted. |
| `BACKUP_OFFSITE_INTERVAL_SECONDS` | No | `3600` | How often `backup-offsite` copies dumps to the backup bucket. |
| `BACKUP_S3_PROVIDER` | No | `Cloudflare` | rclone S3 provider name for the backup bucket. |
| `BACKUP_S3_ENDPOINT` | Yes | None | Endpoint of the off-host backup bucket. |
| `BACKUP_S3_REGION` | No | `auto` | Region of the backup bucket. |
| `BACKUP_S3_ACCESS_KEY_ID` | Yes | None | Access key for the backup bucket. |
| `BACKUP_S3_SECRET_ACCESS_KEY` | Yes | None | Secret key for the backup bucket. |
| `BACKUP_S3_BUCKET` | Yes | None | Name of the backup bucket. Keep it private: dumps are not encrypted. |
| `BACKUP_S3_PREFIX` | No | `bunting` | Prefix for dumps inside the backup bucket. |

## Runtime variables you don't need to set

The image sets `NODE_ENV=production`, `PORT=3000` and `HOSTNAME=0.0.0.0`; leave them alone unless your platform requires a different port. The code also reads `NODE_ENV` and Next.js's own `NEXT_RUNTIME` to decide when to run the production boot check.

Variables read only by tests and development scripts (for example `CI`, `PLAYWRIGHT_BASE_URL`, `TEST_MODE` and `TEST_DATABASE_URL`) are described in the admin repository's [testing guide](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/docs/testing.md).
