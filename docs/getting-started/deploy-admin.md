# Deploy the Admin

Bunting is self-hosted: there is no managed Bunting service. You run the admin application yourself, and your apps fetch signed config artifacts from infrastructure you control. The admin only needs to run while someone is authoring or publishing flags; production apps never talk to it, only to your CDN.

This page gets a working admin running in minutes. For hardening, Docker, reverse proxies, and storage detail, see [Production deployment](../developers/admin/production-deployment.md).

## What you need

| Component | Role |
|---|---|
| Next.js admin app | Authors and publishes flag configurations |
| PostgreSQL 13+ | Stores apps, flags, tests, rollouts, and publish history |
| S3-compatible object storage | Receives published `config.json` and `config.json.sig` artifacts |
| CDN in front of S3 | Serves the artifacts to your apps in production |

## Self-host with Docker

Each release publishes the image `ghcr.io/benjaminbriggs/bunting-admin:<version>` and attaches a deploy bundle, `bunting-admin-deploy-<version>.tar.gz`, with the version already pinned. The bundle runs the admin with Postgres, Caddy (automatic HTTPS), and off-host database backups on any machine with Docker Compose v2.24 or later. Fill in `.env` from `.env.example`, run `docker compose up -d`, and sign in; the first account becomes the admin. Keep the bundle in your own deployment repository and upgrade by changing `BUNTING_VERSION`. See [Production deployment](../developers/admin/production-deployment.md#docker-compose-production) for the walkthrough.

Behind any reverse proxy, `AUTH_TRUST_HOST=true` (or `AUTH_URL`) is required; the app refuses to boot in production without one. The bundle sets it for you.

## One-click deploy to Render

The fastest path is the Render blueprint in the [Bunting-Admin repository](https://github.com/BenjaminBriggs/Bunting-Admin). The `render.yaml` blueprint provisions a PostgreSQL database and deploys the container image (the `Dockerfile`, not a buildpack). The container's entrypoint runs `prisma migrate deploy` on every boot, so the database schema is created and kept in sync automatically, with no separate migration step.

Deploy from: `https://render.com/deploy?repo=https://github.com/BenjaminBriggs/Bunting-Admin`

There is no in-app setup wizard; authentication and storage are configured entirely through environment variables. The blueprint generates `NEXTAUTH_SECRET` and `SIGNING_KEY_SECRET` and wires `DATABASE_URL` for you, but Render prompts for the rest on first deploy:

- **Auth**: `OIDC_*` variables, or `AUTH_MODE=proxy`
- **Storage**: `S3_BUCKET`, `S3_REGION`, `CDN_BASE_URL`
- **`NEXTAUTH_URL`**: your deployed admin URL
- **`AUTH_TRUST_HOST=true`** (or `AUTH_URL`): required behind a proxy or platform router

The app refuses to boot in production until these are set. The full list lives in `.env.example` in the repo.

!!! note "Single instance only"
    Running migrations from the container entrypoint suits a single instance (the Render starter plan). If you scale to multiple replicas, run `prisma migrate deploy` as a one-off release step instead so concurrent boots don't race. The admin's v1 rate limiting is also in-memory and assumes one instance.

## Post-deploy checklist

1. **Configure authentication** via environment variables. `AUTH_MODE` selects `oidc` (the default, where you bring your own OpenID Connect identity provider) or `proxy` (a trusted reverse proxy authenticates users). In `oidc` mode at least one provider must be set or the app refuses to boot. Named providers (Google, GitHub, Microsoft) and email magic links (Resend) are supported alongside generic OIDC. See [Authentication](../developers/admin/authentication.md) for provider setup and role details.
2. **Configure object storage** (`S3_BUCKET`, `S3_REGION`, `CDN_BASE_URL`, and optionally `S3_ENDPOINT` and access keys), plus a signing-key protection scheme (`SIGNING_KEY_KMS_KEY_ID` or `SIGNING_KEY_SECRET`; see [Key management](../developers/admin/key-management.md)).
3. **Open the deployed URL and sign in.** On a fresh install, the first user to authenticate is automatically granted the **ADMIN** role. Later sign-ins start as **DEVELOPER** unless pre-listed in the access list, which admins manage under **Settings**.
4. **Create your first app** at `/setup/app`. This is the only setup step that happens in the UI.

## Put a CDN in front of S3

Bunting ships no CDN of its own; fronting S3 with one for production traffic is on you. When you publish, the admin uploads two files to S3:

- `{app-identifier}/config.json`: the config artifact
- `{app-identifier}/config.json.sig`: the detached JWS (RS256) signature

The SDKs first check the `x-bunting-signature` response header; if it's absent, they automatically fall back to fetching `config.json.sig` as a sibling object. **A plain CDN in front of S3, with no custom logic, works correctly out of the box.** Injecting the header at the edge is an optional optimisation that saves one HTTP request per config refresh. See [Production deployment](../developers/admin/production-deployment.md) for a working example, and the [security model](../concepts/security-model.md) for why signatures matter.

## Next steps

- [Production deployment](../developers/admin/production-deployment.md): hardening, Docker, storage, and reverse-proxy configuration
- [Authentication](../developers/admin/authentication.md): OIDC and proxy modes, provider guides, roles and access control
- [Key management](../developers/admin/key-management.md): signing-key generation, protection, and rotation
- [Create a flag](../dashboard/create-a-flag.md): start authoring once you're signed in
- [Swift quickstart](swift-quickstart.md) / [Android quickstart](android-quickstart.md): wire an app up to your new admin
