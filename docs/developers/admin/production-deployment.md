# Production Deployment

This page covers running Bunting Admin for real: the container, the deploy bundle, Render, the database, storage, the CDN question, and day-to-day operation. For the shortest path to a running admin, start with [Deploy the Admin](../../getting-started/deploy-admin.md). Every environment variable mentioned here is described in the [Configuration Reference](configuration.md).

The admin only needs to be up while someone is authoring or publishing. Publishing writes a signed `config.json` and its `config.json.sig` to object storage, and apps download those files from storage (usually through a CDN). Apps never contact the admin, so an outage only stops publishing. [Design Decisions](../../concepts/design-decisions.md) explains why.

## Requirements

- **The container image**, `ghcr.io/benjaminbriggs/bunting-admin`, on any host that runs containers.
- **PostgreSQL.** The deploy bundle, the local stack and CI all run PostgreSQL 17.
- **One S3-compatible bucket** for published configs (AWS S3, Cloudflare R2, Backblaze B2, MinIO).
- **A public HTTPS URL for that bucket's contents**, usually a CDN. See [CDN and signature delivery](#cdn-and-signature-delivery).
- **A way to sign users in:** an OpenID Connect provider, or an authenticating reverse proxy. See [Authentication & Access Control](authentication.md).
- **Signing-key protection:** an AWS KMS key or a locally held secret. See [Protect keys at rest](key-management.md#protect-private-keys-at-rest).

## Single-instance assumptions

Run **exactly one instance** of the admin. Two behaviors depend on it:

- **Publish rate limiting is in memory.** Each process counts the 20-per-minute publish limit on its own, so N instances allow N times as many publishes, and every restart resets the counters. If you need a strict limit, enforce it at your reverse proxy or gateway.
- **Migrations run at boot.** Every container start runs `prisma migrate deploy` before the server starts (see [Boot sequence](#boot-sequence)). Two containers starting at once can race on the same migration.

If you must run several replicas, replace the image's entrypoint so they skip migrations, and run the migrations once from the new image before each rollout. The entrypoint (`docker-entrypoint.sh`) always migrates and ignores any command you pass, so overriding the command alone is not enough:

```bash
# Each replica: start the server without migrating.
docker run --entrypoint node ghcr.io/benjaminbriggs/bunting-admin:<version> server.js
# (Compose: entrypoint: ["node", "server.js"])

# Once per rollout, before the replicas: apply migrations.
docker run --rm -e DATABASE_URL --entrypoint sh ghcr.io/benjaminbriggs/bunting-admin:<version> \
  -c 'cd /migrate && node_modules/.bin/prisma migrate deploy'
```

The publish rate limit then applies per replica.

These are deliberate v1 limits, not misconfigurations: a single small instance is enough for a tool used only while authoring.

## Container image

Each release publishes a non-root image for `linux/amd64` and `linux/arm64`:

```text
ghcr.io/benjaminbriggs/bunting-admin:1.0.0   # exact release (pin this)
ghcr.io/benjaminbriggs/bunting-admin:1.0     # latest patch of 1.0
ghcr.io/benjaminbriggs/bunting-admin:1       # latest 1.x
```

There is no `latest` tag, and pre-releases get only their exact tag. To build the same image from a checkout: `docker build --target runner -t bunting-admin:local .`

The image runs the Next.js standalone server on port 3000 (`PORT`).

### Boot sequence

The image's [entrypoint](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/docker-entrypoint.sh) does two things in order:

1. **Applies database migrations** with `prisma migrate deploy`. If that fails (for example `DATABASE_URL` is missing or the database is unreachable), the container exits with an error and starts nothing.
2. **Starts the server** with `node server.js`.

As the server starts, it runs a configuration check ([`src/instrumentation-node.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/instrumentation-node.ts)). It fails if:

- `DATABASE_URL` or `NEXTAUTH_SECRET` is missing;
- `AUTH_MODE` is invalid, or `DEV_ADMIN_EMAIL`, `DEV_ADMIN_PASSWORD` or `DISABLE_DEV_AUTH` is present;
- in `oidc` mode, no sign-in provider is configured, or neither `AUTH_TRUST_HOST` nor `AUTH_URL` is set;
- in `proxy` mode, `AUTH_PROXY_JWKS_URL` is set without `AUTH_PROXY_JWT_HEADER` or without `AUTH_PROXY_JWT_AUDIENCE`;
- `S3_BUCKET` is missing;
- neither `SIGNING_KEY_KMS_KEY_ID` nor `SIGNING_KEY_SECRET` is set.

!!! warning "A failed check does not stop the container"
    When the check fails, the process logs `Failed to prepare server` followed by `An error occurred while loading instrumentation hook:` and the reason, but it **keeps running and answers every request, including `/api/health`, with `500 Internal Server Error`**. Health checks therefore fail: the deploy bundle's Caddy never starts, and a Render deploy never goes live. Read the container log to find the cause.

The check only confirms that values are present. Wrong credentials, an unreachable bucket or a bad KMS key show up later, when you create an app or publish.

## Docker Compose (production)

The `docker-compose.yml` at the root of the admin repository is for development only. For production, use the **deploy bundle**: each release attaches `bunting-admin-deploy-<version>.tar.gz` with `BUNTING_VERSION` already pinned. It runs on any host with Docker Compose v2.24 or later.

| Service | Image | Job |
|---|---|---|
| `app` | `ghcr.io/benjaminbriggs/bunting-admin:<version>` | The admin. Migrates the database on start. |
| `caddy` | `caddy:2` | HTTPS on ports 80 and 443 with automatic certificates. Starts once `app` is healthy. |
| `postgres` | `postgres:17-alpine` | Flags, publish history and the encrypted signing keys. |
| `backup` | `postgres:17-alpine` | `pg_dump` every 24 hours into a local volume, keeping 14 days. |
| `backup-offsite` | `rclone/rclone:1` | Copies those dumps to an S3-compatible bucket every hour. It never deletes remote copies; add a lifecycle rule to expire them. |

The bundle sets `AUTH_TRUST_HOST=true` and builds `DATABASE_URL` from `POSTGRES_PASSWORD` for you.

**First deploy:**

1. Point a DNS record for the admin's domain at the host. Caddy needs ports 80 and 443 reachable to get a certificate.
2. Copy the bundle to the host, ideally from your own private deployment repository.
3. `cp .env.example .env` and fill in every value marked REQUIRED. Use a domain you own for `CDN_BASE_URL`; see [CDN and signature delivery](#cdn-and-signature-delivery).
4. Store `SIGNING_KEY_SECRET` in your password manager. Backups hold the signing keys encrypted with it, so a restored database is useless without it. Keep the backup bucket private: dumps are not encrypted.
5. `docker compose up -d`
6. Open `https://<your domain>` and sign in. On a fresh install the first account to sign in becomes the admin, so do this before sharing the URL.

Upgrading and restoring backups are covered in [Upgrading](upgrading.md). To use an external Postgres instead of the bundled one, follow [Using an external Postgres](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/deploy/README.md#using-an-external-postgres) in the bundle README.

## Render

The admin repository includes a Render blueprint, [`render.yaml`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/render.yaml). Deploy it from `https://render.com/deploy?repo=https://github.com/BenjaminBriggs/Bunting-Admin`.

The blueprint:

- builds the image from the repository's `Dockerfile` (not the published image) on the `starter` plan, which is one instance, and redeploys on every push to the branch;
- creates a PostgreSQL database `bunting_admin` on Render's free plan and sets `DATABASE_URL`; move it to a paid plan before relying on it;
- generates `NEXTAUTH_SECRET` and `SIGNING_KEY_SECRET`, and sets `NODE_ENV=production`, `AUTH_TRUST_HOST=true` and `AUTH_MODE=oidc`;
- prompts for `NEXTAUTH_URL`, `OIDC_ISSUER`, `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET`, `S3_BUCKET`, `S3_REGION` and `CDN_BASE_URL`;
- uses `/api/health` as the health check.

Render has no AWS instance role, so add `S3_ACCESS_KEY_ID` and `S3_SECRET_ACCESS_KEY` (and `S3_ENDPOINT` for storage other than AWS) to the service's environment yourself. Copy the generated `SIGNING_KEY_SECRET` into your password manager.

## Other platforms

Any host that runs one long-lived container works, for example a VM with Docker, ECS with one task, or a single-replica Kubernetes deployment. Pass the variables from the [Configuration Reference](configuration.md), keep it to one instance (see [Single-instance assumptions](#single-instance-assumptions)), and put TLS in front.

Serverless platforms such as Vercel are not supported. Migrations run from the container entrypoint, the rate limiter keeps state in process memory, and many short-lived instances can run at once, so none of the assumptions above hold.

## Database

Set `DATABASE_URL` to your provider's connection string, adding `?sslmode=require` if the provider enforces TLS:

```bash
DATABASE_URL="postgresql://user:pass@host:5432/bunting?sslmode=require"
```

The container applies migrations itself at every start, so a single instance needs no separate migration step. Use `prisma migrate deploy` (the image's entrypoint, or `pnpm run db:deploy` from a checkout) for production databases. Never use `prisma db push` or `make db-migrate` (which runs the interactive `prisma migrate dev`) against them.

The database holds every flag, the publish history and the encrypted signing keys. Losing it means losing the keys your shipped apps trust, so back it up: the deploy bundle does this for you; elsewhere, use your provider's snapshots or point-in-time recovery.

## Object storage (S3)

Every app publishes to one bucket, `S3_BUCKET`, under its identifier. This table is the reference for the objects the admin writes and their headers; other pages link here.

| Object | Written | Cache-Control |
|---|---|---|
| `<identifier>/config.json` | When the app is created (an empty config), then on every publish, overwritten each time | `max-age=300, stale-while-revalidate=86400` from a publish; `max-age=300` from app creation |
| `<identifier>/config.json.sig` | With each `config.json`, uploaded just before it | Same as `config.json` |
| `<identifier>/config-<version>.json` | Every publish (not app creation), never overwritten | `public, max-age=31536000, immutable` |

`config.json` also carries the object metadata `x-bunting-key-id`, `x-bunting-algorithm` and `x-bunting-version`. The versioned copies let the admin [decode config fingerprints](../../reference/config-fingerprint.md) for past versions. The admin never deletes them.

### AWS S3

Leave `S3_ENDPOINT`, `S3_ACCESS_KEY_ID` and `S3_SECRET_ACCESS_KEY` unset to use the AWS default credential chain (task role, instance profile, or the standard `AWS_*` variables):

```bash
S3_BUCKET=bunting-configs
S3_REGION=us-east-1
CDN_BASE_URL=https://flags.example.com
```

Minimum IAM permissions:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"],
      "Resource": "arn:aws:s3:::bunting-configs/*"
    },
    {
      "Effect": "Allow",
      "Action": "s3:ListBucket",
      "Resource": "arn:aws:s3:::bunting-configs"
    }
  ]
}
```

- `s3:PutObject` publishes.
- `s3:GetObject` reads the live config for the publish diff, the Releases download and fingerprint decoding.
- `s3:DeleteObject` removes an orphaned signature when a publish fails halfway.
- `s3:ListBucket` makes a missing object return "not found" instead of "access denied". The admin relies on that when decoding a fingerprint for a version that has no archive copy (such as an app's initial config), and when an app has nothing published.

If you use KMS for signing keys, the same role also needs KMS permissions; see [AWS KMS](key-management.md#aws-kms).

### S3-compatible storage

For Cloudflare R2, Backblaze B2 or MinIO, set the endpoint and explicit keys. The client always uses path-style requests.

```bash
S3_ENDPOINT=https://<account-id>.r2.cloudflarestorage.com
S3_BUCKET=bunting-configs
S3_REGION=auto
S3_ACCESS_KEY_ID=...
S3_SECRET_ACCESS_KEY=...
CDN_BASE_URL=https://flags.example.com
```

## CDN and signature delivery

**Bunting does not require a CDN. It requires that apps can download two files anonymously over HTTPS:** the app's config URL, and the same URL with `.sig` appended. A CDN is the usual way to get that, and the recommended one.

How it works:

- Each app's config URL (`endpoint_url` in its bootstrap file) is set **once, when the app is created**: `<CDN_BASE_URL>/<identifier>/config.json`. The SDK fetches exactly that URL, and fetches the signature from the `x-bunting-signature` response header if present, otherwise from `<config URL>.sig`. [Security Model](../../concepts/security-model.md#signature-delivery) explains the verification.
- The admin uploads both files without any ACL. Your bucket policy, or whatever sits in front of the bucket, must allow anonymous reads of them.
- The SDK sends `If-None-Match` and `If-Modified-Since` and handles `304 Not Modified`, so whatever serves the files must pass `ETag` and `Last-Modified` through unchanged.
- Serve them over HTTPS. The SDKs don't add their own check, but App Transport Security on Apple platforms and Android's cleartext policy block plain HTTP by default.

**Set `CDN_BASE_URL` to a domain you own before you create your first app.** The URL is stored with the app and compiled into every build you ship. Changing `CDN_BASE_URL` later affects only apps created afterwards, and there is no setting to change an existing app's URL. A domain you control lets you move storage or CDN providers later without stranding shipped builds.

If `CDN_BASE_URL` is unset, the admin derives the URL from storage settings:

| Settings | Derived URL | Works when |
|---|---|---|
| `S3_ENDPOINT` set | `<S3_ENDPOINT>/<S3_BUCKET>/<identifier>/config.json` | The endpoint serves anonymous reads, as the local MinIO stack does. Not Cloudflare R2's S3 endpoint, which accepts only signed requests. |
| AWS (no `S3_ENDPOINT`) | `https://<S3_BUCKET>.s3.<S3_REGION>.amazonaws.com/<identifier>/config.json` | The bucket allows public `s3:GetObject`. |

You need a CDN or another public front (such as a custom domain on an R2 bucket) when the bucket cannot serve anonymous HTTPS reads itself, and you want one anyway for a stable domain, edge caching and lower storage costs.

**Caching.** The admin sets `Cache-Control: max-age=300, stale-while-revalidate=86400` on both files, so a CDN that honors it serves a new publish within about five minutes. The two files are cached separately, so for a short time after a publish a client can receive a new `config.json` with the previous signature. Verification then fails, the SDK keeps its cached config, and a later refresh picks up the matching pair.

**Saving the second request.** A CDN can attach the signature to the `config.json` response as an `x-bunting-signature` header, which saves the SDK one request per refresh. It is purely an optimization: correctness and security are the same without it. It needs edge compute that can fetch the sibling `.sig` object. A plain caching CDN can't do it, and neither can CloudFront Functions, which have no network access. Lambda@Edge, or the equivalent on another CDN, can.

### Lambda@Edge example

An origin-response function that reads the sibling `.sig` object and adds the header:

```javascript
// origin-response Lambda@Edge function (Node.js 20.x runtime; @aws-sdk/client-s3 is preinstalled).
// Lambda@Edge has no environment variables, so set the bucket name at deploy time.
const { S3Client, GetObjectCommand } = require('@aws-sdk/client-s3');

const BUCKET = 'bunting-configs'; // your bucket name
const s3 = new S3Client({ region: 'us-east-1' }); // your bucket's region

exports.handler = async (event) => {
  const { request, response } = event.Records[0].cf;

  if (response.status !== '200' || !request.uri.endsWith('/config.json')) {
    return response;
  }

  try {
    const sigKey = request.uri.slice(1) + '.sig'; // strip the leading '/'
    const sigObj = await s3.send(new GetObjectCommand({ Bucket: BUCKET, Key: sigKey }));
    const signature = await sigObj.Body.transformToString();
    response.headers['x-bunting-signature'] = [
      { key: 'X-Bunting-Signature', value: signature },
    ];
  } catch (err) {
    // Fail open: the SDK fetches the .sig file itself.
    console.error('Failed to inject signature header:', err);
  }

  return response;
};
```

- Deploy Lambda@Edge functions in `us-east-1`, whatever region your bucket and distribution use.
- The function's role needs `s3:GetObject` on `arn:aws:s3:::<bucket>/*.sig`.
- Attach it to **origin-response**, so it runs only on cache misses.
- If it fails, the SDK's own `.sig` fetch still verifies the config; it only costs the extra request.

## Reverse proxy and TLS

Terminate TLS in front of the admin and never expose port 3000 directly. The deploy bundle uses Caddy. With nginx:

```nginx
server {
    listen 443 ssl;
    server_name admin.example.com;

    ssl_certificate     /etc/ssl/certs/admin.example.com.pem;
    ssl_certificate_key /etc/ssl/private/admin.example.com.key;

    location / {
        proxy_pass http://127.0.0.1:3000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

- Set `AUTH_TRUST_HOST=true` (or `AUTH_URL`) and `NEXTAUTH_URL=https://admin.example.com`.
- The publish rate limit keys on the **first** address in `X-Forwarded-For`. Have your proxy set that header to the client address, as above, rather than append to whatever the client sent.
- In `proxy` mode, make sure the admin can be reached only through the authenticating proxy; see [Proxy mode](authentication.md#proxy-mode).

### Security headers

The admin sends these headers on every response ([`next.config.js`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/next.config.js)), so your proxy doesn't need to add them:

| Header | Value | What it means for you |
|---|---|---|
| `Content-Security-Policy` | Scripts, styles, images, fonts and requests only from the admin's own origin, plus inline scripts and styles (`'unsafe-inline'`); no `<object>`; no framing | A script a proxy or CDN loads from another origin (analytics, bot checks) is blocked. An inline script it injects still runs, so the CSP doesn't protect against a proxy you don't trust |
| `Strict-Transport-Security` | `max-age=63072000; includeSubDomains; preload` (production only) | Once a browser has loaded the admin over HTTPS, it refuses plain HTTP for that host and its subdomains for two years. Serve the admin on a host where that is acceptable |
| `X-Frame-Options` | `DENY` | The admin can't be embedded in an iframe |
| `X-Content-Type-Options` | `nosniff` | |
| `Referrer-Policy` | `strict-origin-when-cross-origin` | |
| `Permissions-Policy` | `camera=(), microphone=(), geolocation=()` | |

If your proxy also sets any of them, make sure it doesn't send a second, conflicting copy.

## Health checks

`GET /api/health` needs no sign-in. It runs `SELECT 1` and returns:

- `200 {"status":"ok","db":"up"}` when the server is up and the database answers;
- `503 {"status":"degraded","db":"down"}` when the database can't be reached;
- `500` when the [boot check](#boot-sequence) failed.

Point your orchestrator or load balancer at it:

```yaml
healthcheck:
  test: ['CMD', 'wget', '-qO-', 'http://127.0.0.1:3000/api/health']
  interval: 30s
  timeout: 5s
  retries: 3
  start_period: 60s
```

The response never includes connection details, so it is safe to expose to a load balancer.

## Logging

The admin writes structured JSON logs to stdout with [pino](https://getpino.io). Collect stdout with whatever your platform provides (`docker compose logs app`, CloudWatch, Loki, Datadog). Set the level with `LOG_LEVEL`; it defaults to `info` in production. Fields named `password`, `secret`, `token`, `privateKey`, `privateKeyPem`, `passphrase` or `authorization` are redacted.

API errors return a generic message (for example "Failed to publish configuration"); the cause is only in these logs.

Two tables record what happened, separately from the logs:

- the **publish ledger** (`audit_logs`), shown on the Releases screen and by [`POST /api/config/history`](../../reference/admin-api.md#post-apiconfighistory);
- the **activity log** (`activity_logs`): every create, change, archive, completion and deletion of flags, tests, rollouts, apps, keys, users and access-list entries, with the actor's email. Admins read it with [`GET /api/activity`](../../reference/admin-api.md#get-apiactivity).

## Monitoring and maintenance

**Alert on these log lines.** All are logged at `error` level (`"level":50` in the JSON):

| Message | What happened | What to do |
|---|---|---|
| `Error publishing config` | A publish failed; the dashboard showed an error. Apps usually keep the previous config, but if the failure came after the upload the new version is already live (see [`POST /api/config/publish`](../../reference/admin-api.md#post-apiconfigpublish)). | Read the logged `err` and fix the cause (usually storage credentials or signing-key protection). Check **Releases** for the new version before you publish again. |
| `Failed to delete orphaned signature during rollback` | A publish failed after uploading the new `config.json.sig`, and the cleanup couldn't remove it. The old `config.json` is now paired with the new signature, so apps that fetch fail verification and keep their cached config. | Publish again: a successful publish writes a matching pair. |
| `Failed to release reserved version during rollback` | A publish failed before `config.json` was uploaded, and the cleanup couldn't remove the version it had reserved. **Releases** lists that version, but it was never published. | Nothing for apps. Ignore that entry in **Releases**; the next publish takes the next version number. |
| `Failed to write versioned config archive` | The publish succeeded, but its `config-<version>.json` archive wasn't written, so fingerprints from that version can't be decoded. | Nothing for apps. Fingerprints from that version stay undecodable; check storage permissions so later publishes archive normally. |
| `Error publishing initial config` | Creating an app failed; the app and its keys were rolled back. | Fix storage or signing-key protection, then create the app again. |

Also alert when [`GET /api/health`](#health-checks) stops returning `200`.

**Rehearse a restore.** A backup is only proven by restoring it. Every so often, restore the latest dump into a scratch database (the commands are in [Roll back](upgrading.md#roll-back)) and start an admin against it with the same `SIGNING_KEY_SECRET` or KMS key and a scratch bucket. Publishing there proves both the data and the signing keys are recoverable.

**Upgrading PostgreSQL to a new major version.** A new major version can't read the old data directory. With the deploy bundle, take a dump (as in [Upgrade the deploy bundle](upgrading.md#upgrade-the-deploy-bundle)), stop the stack, change the `postgres` and `backup` images in `compose.yaml` to the new version, remove the `postgres_data` volume, start `postgres` alone, restore the dump, then start the rest. Managed databases have their own upgrade procedure.

**Bucket versioning is optional.** The admin keeps an immutable copy of every published config (`config-<version>.json`), so you can always see what was published. Versioning the bucket also keeps old `config.json.sig` files and protects against deletes made outside the admin.

## What operators provide

| Concern | What to do |
|---|---|
| TLS | Terminate at a reverse proxy or load balancer. |
| Public delivery of configs | Public HTTPS reads of `config.json` and `config.json.sig`, normally through a CDN. |
| Database backups | The deploy bundle's backups, or your provider's snapshots. Keep `SIGNING_KEY_SECRET` (or the KMS key) with them. |
| Strict rate limiting | At the proxy or gateway, if the in-memory publish limit is not enough. |
| Network isolation (proxy mode) | Allow traffic to the admin only from the authenticating proxy. |
| Retention | `audit_logs`, `activity_logs` and the versioned `config-<version>.json` objects grow without limit. Prune them on your own schedule if needed. |
| Secret rotation | Changing `NEXTAUTH_SECRET` signs everyone out. Changing `SIGNING_KEY_SECRET` makes stored keys unreadable; see [Signing Keys & Security Operations](key-management.md). |

## Post-deploy checklist

- [ ] The container log shows migrations applied and no `Failed to prepare server` error.
- [ ] `GET /api/health` returns `200`.
- [ ] `NEXTAUTH_URL` is the admin's public HTTPS URL, and `AUTH_TRUST_HOST=true` or `AUTH_URL` is set.
- [ ] The OAuth redirect URI `<NEXTAUTH_URL>/api/auth/callback/<provider>` is registered with your identity provider.
- [ ] You signed in first, so your account is the admin.
- [ ] `SIGNING_KEY_SECRET` is in your password manager, or the KMS key is set and the role can use it.
- [ ] `CDN_BASE_URL` is a domain you own, set before creating the first app.
- [ ] Creating an app succeeded (it uploads and signs an initial config, which proves storage and signing work).
- [ ] `curl -I <config URL>` and `curl -I <config URL>.sig` both return `200` without credentials, with an `ETag`.
- [ ] A test app fetched and verified the config. The [bunting-cli](../../reference/troubleshooting.md#check-a-published-config-from-the-command-line) can check this from a terminal.
- [ ] Container stdout reaches your log system.
