# Authentication & Access Control

This page covers how people sign in to Bunting Admin, who is let in, and what each role can do. It is not about the keys that sign `config.json` for your apps; those are in [Signing Keys & Security Operations](key-management.md). Every variable named here is described in the [Configuration Reference](configuration.md#authentication).

## Two modes

`AUTH_MODE` chooses who authenticates users:

- **`oidc`** (the default): the admin runs sign-in itself with [Auth.js](https://authjs.dev), against your OpenID Connect provider or a named provider (Google, GitHub, Microsoft). The access list decides who may enter.
- **`proxy`**: an identity-aware proxy in front of the admin (oauth2-proxy, Cloudflare Access, Google IAP, Pomerium) authenticates users and passes their email to the admin. The proxy decides who may enter.

In both modes every request except sign-in pages, `/api/auth/*` and `/api/health` needs an identity; without one, pages redirect to sign-in and API calls get `401`. There is no built-in username and password.

## Sign-in providers (`oidc` mode)

Configure one or more. The sign-in page shows a button for each, and in production the admin will not serve requests until at least one is set (see [Boot sequence](production-deployment.md#boot-sequence)). Every provider's callback URL is `<NEXTAUTH_URL>/api/auth/callback/<id>`.

| Provider | Variables | Callback `<id>` |
|---|---|---|
| Any OpenID Connect provider | `OIDC_ISSUER`, `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET` | `oidc` |
| Google | `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | `google` |
| GitHub | `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET` | `github` |
| Microsoft Entra ID | `MICROSOFT_CLIENT_ID`, `MICROSOFT_CLIENT_SECRET`, `MICROSOFT_TENANT_ID` | `azure-ad` |

The provider must return an email address: sign-ins without one are refused.

### Generic OIDC

Works with Okta, Auth0, Keycloak, Google Workspace, Entra ID and any other OpenID Connect provider that publishes `<OIDC_ISSUER>/.well-known/openid-configuration`. Register `<NEXTAUTH_URL>/api/auth/callback/oidc` as the redirect URI. The sign-in button reads **Continue with SSO**. `OIDC_SCOPES` overrides the default `openid email profile`.

This is the most flexible option: to limit sign-in to one organization, configure that in your provider, or rely on the access list.

### Google

1. In the [Google Cloud Console](https://console.cloud.google.com), create an OAuth 2.0 client ID for a web application.
2. Add `<NEXTAUTH_URL>/api/auth/callback/google` as an authorized redirect URI.
3. Set `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`.

### GitHub

1. On GitHub, open **Settings → Developer settings → OAuth Apps** and create an app.
2. Set its callback URL to `<NEXTAUTH_URL>/api/auth/callback/github`.
3. Set `GITHUB_CLIENT_ID` and `GITHUB_CLIENT_SECRET`.

### Microsoft Entra ID

1. In the [Azure Portal](https://portal.azure.com), open **App registrations** and register an application.
2. Add a web redirect URI `<NEXTAUTH_URL>/api/auth/callback/azure-ad`.
3. Set `MICROSOFT_CLIENT_ID`, `MICROSOFT_CLIENT_SECRET` and `MICROSOFT_TENANT_ID`.

!!! warning "`MICROSOFT_TENANT_ID` does not restrict the tenant"
    The sign-in page shows the Microsoft button only when `MICROSOFT_TENANT_ID` is set, but its value is not passed to the provider, which uses Microsoft's multi-tenant `common` endpoint. Accounts from any tenant can complete sign-in, and only the access list keeps them out. To accept only your tenant, also set `AUTH_MICROSOFT_ENTRA_ID_ISSUER=https://login.microsoftonline.com/<tenant-id>/v2.0`, which Auth.js reads directly.

### Email magic links (Resend)

!!! danger "Do not enable Resend in this release"
    Setting `RESEND_API_KEY` adds Auth.js's email provider, which requires a database adapter that Bunting Admin does not configure. Auth.js then rejects every authentication request with a configuration error (`MissingAdapter` in the server log), so **nobody can sign in with any provider**. Leave `RESEND_API_KEY` unset.

### Local development

Local development signs in through a real OpenID Connect provider too: the repository's Docker stack runs [Dex](https://dexidp.io). See [Local Development](local-development.md). The old development-login variables `DEV_ADMIN_EMAIL`, `DEV_ADMIN_PASSWORD` and `DISABLE_DEV_AUTH` do nothing, and if any of them is present in production the admin refuses to serve requests.

## Proxy mode

Set `AUTH_MODE=proxy` when an identity-aware proxy authenticates users. The admin then takes each request's identity from the proxy instead of running sign-in, and there is no sign-out button (the proxy owns the session).

**Signed JWT (recommended).** The proxy sends a signed assertion, which the admin verifies against the proxy's published keys:

```bash
AUTH_MODE=proxy
AUTH_PROXY_JWKS_URL=https://<team>.cloudflareaccess.com/cdn-cgi/access/certs
AUTH_PROXY_JWT_HEADER=cf-access-jwt-assertion
AUTH_PROXY_JWT_AUDIENCE=<your application audience tag>
# AUTH_PROXY_JWT_EMAIL_CLAIM=email   # the default
```

The JWT's signature and `aud` claim must check out, and the email is read from the named claim. When `AUTH_PROXY_JWKS_URL` is set, the plain email header is ignored entirely, so a forged header cannot downgrade to unsigned trust.

**Plain header.** The proxy sends the email in a header (default `x-forwarded-email`, set with `AUTH_PROXY_EMAIL_HEADER`). The admin trusts whatever that header says, so **this is only safe if nothing but the proxy can reach the admin**. Anyone who can reach the container directly can claim any email.

In proxy mode **the access list does not control entry**: every identity the proxy passes through gets in, as `DEVELOPER` unless the access list gives it a role. Restrict who can reach the admin in the proxy's own policy.

## First admin

There is no setup wizard and nothing to seed. On a fresh install, where there are no users and no access-list entries, the first identity to arrive becomes `ADMIN`, and is written into the access list as an `EMAIL` entry with role `ADMIN`.

- In `oidc` mode this happens at the first successful sign-in.
- In `proxy` mode it happens on the first authenticated request. It is serialized by a database lock, so two simultaneous first requests cannot both become admin.

Whichever mode bootstraps first claims the instance: once the access list has an entry, nobody else is promoted automatically. **Sign in yourself before you share the URL.**

## Access list

The access list maps email addresses and domains to roles:

| Type | Value | Role | Effect |
|---|---|---|---|
| `EMAIL` | `alice@example.com` | `ADMIN` | Alice is an admin. |
| `DOMAIN` | `@example.com` | `DEVELOPER` | Everyone at example.com is a developer. |

An exact email entry wins over a domain entry. Values are stored lowercase, and email entries match regardless of case.

!!! warning "Known issue"
    In `oidc` mode, domain entries match only when the domain part of the signed-in email is already lowercase: `alice@example.com` matches `@example.com`, but `Alice@Example.COM` doesn't, so that user is refused. `proxy` mode isn't affected, because it lowercases the email first. **Workaround:** add an `EMAIL` entry for that user, or have your identity provider send lowercase emails.

- In `oidc` mode, every sign-in after the first admin is checked against it: someone whose email and domain are both missing is refused, and sees "Your email isn't authorized for this instance. Ask an admin to grant access, then try again." Their role is the matching entry's role.
- In `proxy` mode, it only assigns roles; see [Proxy mode](#proxy-mode).

Admins add entries under **Settings → User Management → Grant access**, or with the [access-list API](../../reference/admin-api.md#post-apiaccess-list). In `oidc` mode, the page lists entries only until someone they match signs in (an email entry once that user has, a domain entry once anyone in the domain has); after that it shows the user instead, and the entry can't be removed or changed there. In `proxy` mode nobody is recorded as signed in, so every entry stays listed and can be removed there.

In `oidc` mode, to change the role of someone who has signed in, replace their entry through the API: find its `id` with [`GET /api/access-list`](../../reference/admin-api.md#get-apiaccess-list), remove it with [`DELETE /api/access-list`](../../reference/admin-api.md#delete-apiaccess-list), and add it again with the new role with `POST /api/access-list`. When the new role applies depends on the mode; see [Roles](#roles).

!!! warning "Known issue"
    The access-list API doesn't stop an admin from removing the last `ADMIN` entry, their own included, and then nobody can manage access. In `oidc` mode the removed admin keeps the role until their session ends, then is refused at the next sign-in unless a domain entry matches (which gives that entry's role); in `proxy` mode, from the next request they get a matching domain entry's role or `DEVELOPER`, and if the access list is now empty, whoever makes the next request becomes `ADMIN`. **Recovery:** add the entry in the database. With the deploy bundle, using your email in lowercase:

    ```bash
    docker compose exec postgres psql -U bunting -d bunting -c \
      "INSERT INTO access_list (id, type, value, role) VALUES ('recovered-admin', 'email', 'you@example.com', 'admin') ON CONFLICT (type, value) DO UPDATE SET role = 'admin';"
    ```

    In `proxy` mode the role applies from your next request; in `oidc` mode, sign out and in again.

## Roles

There are two roles, `ADMIN` and `DEVELOPER`. A user's role applies to every app on the instance; there are no per-app permissions.

| Action | Developer | Admin |
|---|---|---|
| Create and edit flags, tests and rollouts; complete and abandon them | Yes | Yes |
| Create apps | Yes | Yes |
| View signing keys, download bootstrap files, decode fingerprints | Yes | Yes |
| Publish | No | Yes |
| Rename, change fetch policy of, or delete apps | No | Yes |
| Create, activate, retire, delete, export and import signing keys | No | Yes |
| Manage the access list and users | No | Yes |
| Read the activity log | No | Yes |

The server enforces these rules on every route, whatever the dashboard shows. [Admin API](../../reference/admin-api.md#authorization) lists the admin-only routes.

### Changing a role

What counts is the role the admin resolves for each request:

- **`oidc` mode:** the role is read from the access list **when the user signs in** and kept in their session. Changing their access-list entry takes effect the next time they sign in.
- **`proxy` mode:** the role is read from the access list on every request, so changes apply immediately.

The role selector on the **User Management** page changes only the stored user record. In `oidc` mode the next sign-in overwrites it from the access list, and in `proxy` mode it is never read, so it has no lasting effect. Change the access-list entry instead.

The role selector won't let an admin set their own role to `DEVELOPER`. Nothing stops them removing their own access-list entry, though; see the known issue under [Access list](#access-list).

### Revoking access

In `oidc` mode, removing someone from the access list stops their next sign-in, but **does not end a session they already have**. A session lasts 14 days and is extended while it is in use, so an active user can stay signed in. To cut everyone off at once, change `NEXTAUTH_SECRET` and restart: every session becomes invalid and everyone must sign in again, through the access list.

In `proxy` mode, revoke access in the proxy.

## Sessions

| Setting | Value |
|---|---|
| Strategy | Signed and encrypted JWT in a cookie (no session table) |
| Lifetime | 14 days, extended while in use |
| Secret | `NEXTAUTH_SECRET` |
| Contents | Email, name, picture, user ID and the role at sign-in |

Generate the secret with `openssl rand -hex 32`. Changing it signs everyone out.

## Next steps

- [Production Deployment](production-deployment.md): TLS, reverse proxies and network isolation
- [Signing Keys & Security Operations](key-management.md): the keys that sign your configs
