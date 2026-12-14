# Local Development

This page shows how to run Bunting Admin on your own machine to try it out: the whole stack starts in Docker, with local stand-ins for storage and sign-in. To change the admin's code (running from source, tests, linting), follow the [contributing guide](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/CONTRIBUTING.md) in the admin repository instead.

## Prerequisites

- Docker with Docker Compose v2.24 or later.
- Git, to clone the [admin repository](https://github.com/BenjaminBriggs/Bunting-Admin).
- Free local ports 3000, 5050, 5432, 5556, 9000 and 9001.

## Start the development stack

From a clone of the admin repository:

```bash
docker compose up -d
```

The first start builds the development image, creates the schema and compiles pages on first visit, so give it a minute. Then open <http://localhost:3000>, choose **Continue with SSO**, and sign in as `admin@bunting.dev` with password `password`. As the first user, you become the admin, and the dashboard takes you to app creation.

The stack runs:

| Service | Address | Credentials |
|---|---|---|
| Bunting Admin (Next.js dev server, live-reloads `src/`) | <http://localhost:3000> | Sign in with **Continue with SSO** |
| Dex, a local OpenID Connect provider | <http://auth.localhost:5556/dex> | `admin@bunting.dev` / `password` |
| PostgreSQL 17 | `localhost:5432`, database `bunting_admin` | `admin` / `admin123` |
| MinIO API, standing in for S3 | <http://localhost:9000> | `admin` / `admin123` |
| MinIO console | <http://localhost:9001> | `admin` / `admin123` |
| pgAdmin | <http://localhost:5050> | `admin@example.com` / `admin123` |

All of these credentials are public development values. Nothing here is fit for production; see [Production Deployment](production-deployment.md).

Sign-in uses the same OpenID Connect code path as production: there is no password bypass. The browser must resolve `auth.localhost` to your machine, which current browsers do for any `*.localhost` name.

## Published files

MinIO's `bunting-configs` bucket is public, and `CDN_BASE_URL` is `http://localhost:9000/bunting-configs`, so after you create an app called `my-app`, its files are at:

```text
http://localhost:9000/bunting-configs/my-app/config.json
http://localhost:9000/bunting-configs/my-app/config.json.sig
```

MinIO serves both files directly with no `x-bunting-signature` header; the SDK fetches the `.sig` file itself, so signature verification works unchanged. See [CDN and signature delivery](production-deployment.md#cdn-and-signature-delivery).

These URLs use plain HTTP and `localhost`, which only a client on the same machine can reach, and which platform transport-security rules may block. The SDK guides explain how to point an app at a config URL: [Swift](../swift/installation.md), [Android](../android/installation.md).

## Try the production image

To evaluate exactly what a release runs (the production image, Caddy, Postgres and backups), the repository can run the [deploy bundle](production-deployment.md#docker-compose-production) locally, with MinIO and Dex in place of your storage and identity provider. Stop the development stack first, because the ports overlap:

```bash
docker compose down
docker compose -p bunting-local -f deploy/compose.yaml -f deploy/compose.local.yaml \
  --env-file deploy/local.env up -d --build
```

Sign in at <http://localhost:3000> as `admin@bunting.dev` / `password`.

## Stop and reset

```bash
docker compose down      # stop, keeping data
docker compose down -v   # stop and delete the database, MinIO data and signing keys
```

For the production-image stack, add the same `-p bunting-local -f ... --env-file ...` arguments.

## Next steps

- [Create a Flag](../../dashboard/create-a-flag.md) and [Publish Your Changes](../../dashboard/publishing.md)
- [Production Deployment](production-deployment.md) when you are ready to run it for real
