# Authentication & Access Control

This page covers how Bunting Admin authenticates users, controls access, and assigns roles. It does not cover artifact signing keys: the RS256 keys that sign `config.json` are a separate concern documented in [Signing keys & security operations](key-management.md).

## Auth layer

The admin is an [Auth.js v5 (NextAuth)](https://authjs.dev) application. Sessions use the JWT strategy: no session table is needed, and the same configuration works across multiple instances without shared state. JWTs expire after 14 days and are refreshed if the user is active within a ~24-hour window (`updateAge`).

`AUTH_MODE` selects how users are authenticated:

- `oidc` (default): the app is an OpenID Connect relying party; bring your own IdP, named OAuth providers, or magic links.
- `proxy`: a trusted reverse proxy / identity-aware proxy in front of the app authenticates users.

In production `oidc` mode, if no provider is configured the app refuses to boot.

## Sign-in methods

The sign-in page shows whichever providers are configured via environment variables. Any combination is valid.

| Method | Provider env vars |
| --- | --- |
| Generic OIDC (any IdP) | `OIDC_ISSUER`, `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET` |
| Google OAuth | `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` |
| GitHub OAuth | `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET` |
| Microsoft (Azure AD) OAuth | `MICROSOFT_CLIENT_ID`, `MICROSOFT_CLIENT_SECRET` |
| Email magic links (via Resend) | `RESEND_API_KEY`, `EMAIL_FROM` |

### Generic OIDC

Works with Okta, Auth0, Keycloak, Google Workspace, Azure, and any other OpenID Connect provider. The IdP must be discoverable at `<OIDC_ISSUER>/.well-known/openid-configuration`. Register this redirect URI with your IdP:

```
<NEXTAUTH_URL>/api/auth/callback/oidc
```

Optional extras: `OIDC_PROVIDER_NAME` sets the sign-in button label, and `OIDC_SCOPES` overrides the default `openid email profile`.

### Google

1. Visit the [Google Cloud Console](https://console.cloud.google.com) and select a project.
2. Create an OAuth 2.0 Client ID for a web application.
3. Add your app domain to the Authorized JavaScript origins and the redirect URI (`<NEXTAUTH_URL>/api/auth/callback/google`).
4. Set the Client ID and Client Secret as `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET`.

### GitHub

1. Open **Settings → Developer settings → OAuth Apps** on GitHub.
2. Create a new OAuth App with the callback URL `https://<your-domain>/api/auth/callback/github`.
3. Set the Client ID and Secret as `GITHUB_CLIENT_ID` / `GITHUB_CLIENT_SECRET`.

### Microsoft

1. In the [Azure Portal](https://portal.azure.com), open **App registrations** and create a new application.
2. Configure a web redirect URI that ends with `/api/auth/callback/azure-ad`.
3. Set the Client ID, Client Secret, and Tenant ID as `MICROSOFT_CLIENT_ID` / `MICROSOFT_CLIENT_SECRET` / `MICROSOFT_TENANT_ID`.

`MICROSOFT_TENANT_ID` scopes sign-in to one Azure AD tenant.

### Email magic links (Resend)

1. Create an account at [Resend](https://resend.com) and generate an API key.
2. Set the key as `RESEND_API_KEY` and the sending address as `EMAIL_FROM`.

### Trusted reverse-proxy mode

If an identity-aware proxy (oauth2-proxy, Cloudflare Access, Google IAP, Pomerium) sits in front of the admin, set `AUTH_MODE=proxy`. The app reads user identity from a request header instead of performing its own OAuth flow.

**Signed-JWT mode (preferred):**

```bash
AUTH_PROXY_JWKS_URL=https://proxy.example.com/.well-known/jwks.json
AUTH_PROXY_JWT_HEADER=cf-access-jwt-assertion
AUTH_PROXY_JWT_AUDIENCE=your-audience
AUTH_PROXY_JWT_EMAIL_CLAIM=email   # optional, defaults to "email"
```

The app verifies the JWT cryptographically. When `AUTH_PROXY_JWKS_URL` is set, the plain email header is ignored, which prevents header-injection and downgrade attacks.

**Plain-header mode (only safe when the app is network-isolated):**

```bash
AUTH_PROXY_EMAIL_HEADER=x-forwarded-email
```

The app trusts whatever email the proxy sets. Ensure the app cannot be reached except through the proxy.

### Local development

There is no built-in username/password login; local development uses the same providers as production. The bundled Docker setup runs a real Dex OIDC container (see [Local development](local-development.md)). The legacy dev-credentials variables (`DEV_ADMIN_EMAIL`, `DEV_ADMIN_PASSWORD`, `DISABLE_DEV_AUTH`) are no longer honored; if any of them is set in production the app refuses to boot, to catch stale configuration.

## First-admin bootstrap

There is no setup wizard or pre-seeding step. How the first admin is created depends on the auth mode:

**`oidc` mode:** the first user to complete sign-in is automatically granted the `ADMIN` role and skips the access-list check, but only on a genuinely fresh install, where both the user table and the access list are empty. If the access list already has any entry (for example because a `proxy`-mode instance bootstrapped first), sign-in is checked against it like any subsequent user. The bootstrapped admin is also written into the access list as an `EMAIL`/`ADMIN` entry, so they remain authorized on subsequent sign-ins rather than being locked out.

**`proxy` mode:** there is no discrete sign-in event, so the same outcome is reached directly against the access list: the first authenticated proxy request on an instance with a completely empty access list (and no `ADMIN` user row from a mixed deployment) is granted `ADMIN` and written into the access list as an `EMAIL`/`ADMIN` entry. The check is race-safe: it runs inside one transaction serialized by a Postgres advisory lock, so two concurrent first requests from different identities cannot both bootstrap as `ADMIN`.

Whichever mode bootstraps first "claims" the instance; the two paths are mutually exclusive by construction (each requires the access list to still be empty).

## Access lists

All sign-ins after the bootstrap are checked against the access list before a session is created. A user is allowed in if their exact email address or their `@domain` appears in the list. If neither matches, the sign-in is rejected with an "access denied" error.

Each entry has a `type` (`EMAIL` or `DOMAIN`), a `value`, and a `role`:

| type | value | role | Effect |
| --- | --- | --- | --- |
| `EMAIL` | `alice@example.com` | `ADMIN` | Alice signs in as ADMIN |
| `DOMAIN` | `@example.com` | `DEVELOPER` | All @example.com addresses sign in as DEVELOPER |

Email matching takes precedence over domain matching: a specific email entry overrides a domain entry for the same address. Values are stored lowercased. Absent a usable role on the matching entry, new users default to `DEVELOPER`.

Admins manage the access list from **Settings → Team** in the dashboard, or via the admin API; see [Admin API](../../reference/admin-api.md).

## Roles

There are two roles: `ADMIN` and `DEVELOPER`.

### ADMIN

- Full dashboard access
- Publish config artifacts to S3 (see [Publishing changes](../../dashboard/publishing.md))
- Manage the access list (add/remove email and domain entries)
- View and update all user roles via `/api/users`
- Manage signing keys: create, activate, retire, delete (retired keys only), export and import
- Update and delete apps (deleting requires typing the app identifier and confirming signing-key deletion)

### DEVELOPER

- Create and edit flags, tests, and rollouts, and create apps
- Cannot publish config artifacts
- Cannot update or delete apps
- Cannot access **Settings → Team** (user management)
- Cannot manage signing keys (they can see the key list)

The dashboard learns the signed-in user and their role from `GET /api/me`, which works the same in `oidc` and `proxy` mode. In `proxy` mode the whole dashboard works from that identity, and there is no sign-out control, because the proxy owns the session.

An admin cannot demote their own account to `DEVELOPER`.

### How authorization is enforced

Authentication is enforced globally in middleware: unauthenticated requests are rejected (401 for `/api/*`, a redirect otherwise) before reaching any route handler. Authorization (role checks) is enforced per-route: publish, key management (writes, including export and import), app update and delete, activity, users, and access-list routes are ADMIN-only; app reads and creation, flags, tests, rollouts, key reads, and config decode are open to any authenticated user. Defense-in-depth at the network layer (reverse proxy, IAP, or private network) is still recommended.

## Session configuration

| Setting | Value |
| --- | --- |
| Strategy | JWT |
| Max age | 14 days |
| Update age | ~24 hours |
| Secret | `NEXTAUTH_SECRET` |

`NEXTAUTH_SECRET` must be set in all environments. Generate one with:

```bash
openssl rand -base64 32
```

## Environment variables reference

```bash
# Required in all environments
NEXTAUTH_URL="https://admin.your-domain.com"
NEXTAUTH_SECRET="<random base64 string>"

# Auth mode (defaults to "oidc")
AUTH_MODE="oidc"   # or "proxy"

# Generic OIDC (optional)
OIDC_ISSUER="https://accounts.google.com"
OIDC_CLIENT_ID="..."
OIDC_CLIENT_SECRET="..."
OIDC_PROVIDER_NAME="Google Workspace"  # optional button label
OIDC_SCOPES="openid email profile"     # optional, this is the default

# Named OAuth providers (optional; configure as many as you need)
GOOGLE_CLIENT_ID="..."
GOOGLE_CLIENT_SECRET="..."
GITHUB_CLIENT_ID="..."
GITHUB_CLIENT_SECRET="..."
MICROSOFT_CLIENT_ID="..."
MICROSOFT_CLIENT_SECRET="..."
MICROSOFT_TENANT_ID="..."              # optional, scopes to one tenant

# Email magic links via Resend (optional)
RESEND_API_KEY="re_..."
EMAIL_FROM="noreply@your-domain.com"

# Trusted proxy mode (optional; replaces OAuth flow)
AUTH_PROXY_JWKS_URL="https://proxy.example.com/.well-known/jwks.json"
AUTH_PROXY_JWT_HEADER="cf-access-jwt-assertion"
AUTH_PROXY_JWT_AUDIENCE="your-audience"
AUTH_PROXY_JWT_EMAIL_CLAIM="email"     # optional, defaults to "email"
AUTH_PROXY_EMAIL_HEADER="x-forwarded-email"  # plain-header fallback
```

The canonical reference is [`.env.example`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/.env.example) in the Bunting-Admin repository.

## What this is not

Admin authentication controls who can log into the dashboard. It is entirely separate from the RS256 signing keys that protect the `config.json` artifact delivered to SDK clients. Those keys are generated inside the admin, encrypted at rest, and never exposed through the auth layer. See [Signing keys & security operations](key-management.md) for operations and the [Security model](../../concepts/security-model.md) for the theory.

## Next steps

- [Production deployment](production-deployment.md): reverse proxy, TLS, and network isolation for proxy mode
- [Signing keys & security operations](key-management.md): artifact signing keys and rotation
