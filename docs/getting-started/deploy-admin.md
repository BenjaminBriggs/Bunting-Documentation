# Deploy the Admin

Bunting is self-hosted: there is no managed Bunting service. You run the admin, and your apps download signed configs from storage you control. The admin only needs to be up while someone is authoring or publishing; apps never talk to it.

This page gets a working admin running. [Production Deployment](../developers/admin/production-deployment.md) covers each piece in depth, and the [Configuration Reference](../developers/admin/configuration.md) lists every setting.

## What you need

| Component | Role |
|---|---|
| A host that runs one container | Runs the admin (`ghcr.io/benjaminbriggs/bunting-admin`). |
| PostgreSQL | Stores apps, flags, tests, rollouts, publish history and the encrypted signing keys. The deploy bundle includes it. |
| An S3-compatible bucket | Receives each published `config.json` and its `config.json.sig`. |
| A public HTTPS URL for the bucket | Where apps download configs, usually a CDN on a domain you own. See [CDN and signature delivery](../developers/admin/production-deployment.md#cdn-and-signature-delivery). |
| A sign-in method | Google, GitHub or Microsoft sign-in, another OpenID Connect provider (Okta and others), or an authenticating reverse proxy. |

Run a single instance: rate limiting and migrations assume it. See [Single-instance assumptions](../developers/admin/production-deployment.md#single-instance-assumptions).

## Option 1: The deploy bundle (Docker Compose)

Each release attaches `bunting-admin-deploy-<version>.tar.gz`. It runs the admin with Postgres, Caddy for automatic HTTPS, and off-host database backups on any machine with Docker Compose v2.24 or later: unpack it, fill in `.env`, and run `docker compose up -d`. Follow the steps in [Docker Compose (production)](../developers/admin/production-deployment.md#docker-compose-production).

## Option 2: Render

The admin repository includes a Render blueprint. Deploy it from `https://render.com/deploy?repo=https://github.com/BenjaminBriggs/Bunting-Admin`. It creates the database and generates the secrets, then prompts for your sign-in provider and storage settings. Details, including the storage keys you need to add yourself, are in [Render](../developers/admin/production-deployment.md#render).

## Option 3: Your own container platform

Run the image as a single container and pass it the variables from the [Configuration Reference](../developers/admin/configuration.md). The container applies database migrations every time it starts.

## Check that it started

Open `https://<your admin domain>/api/health`. It should return `{"status":"ok","db":"up"}`.

If every page returns `500 Internal Server Error`, a required setting is missing: the container log names it. See [Boot sequence](../developers/admin/production-deployment.md#boot-sequence).

## First steps in the dashboard

1. **Sign in.** On a fresh install the first person to sign in becomes the admin. After that, in `oidc` mode everyone must be on the access list; in `proxy` mode the proxy decides who gets in, and the access list only sets roles. Sign in before you share the URL. See [Authentication & Access Control](../developers/admin/authentication.md).
2. **Create your first app.** With no apps yet, the dashboard takes you straight to app creation. Creating an app also signs and uploads an initial empty config, so a success here proves storage and signing work. If it fails with "Please check your storage settings", see [Troubleshooting](../reference/troubleshooting.md#creating-an-app-fails).
3. **Check the config is public.** Open the app's **Artifact URL** (shown in **Settings**) in a private browser window, then the same URL with `.sig` added. Both must download without signing in.
4. **Invite your team** under **Settings → User Management → Grant access**, by email address or by `@domain`.

## Next steps

- [Create a Flag](../dashboard/create-a-flag.md) and [Publish Your Changes](../dashboard/publishing.md)
- [Swift Quickstart](swift-quickstart.md) or [Android Quickstart](android-quickstart.md) to connect an app
- [Signing Keys & Security Operations](../developers/admin/key-management.md) before your first release
