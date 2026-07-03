# Local Development

Run Bunting Admin locally with Docker-backed services and the standard Next.js toolchain.

## Prerequisites

- Node.js 22+ (CI runs on 22 and 24; `package.json` requires `>=22`)
- pnpm 11 (`npm install -g pnpm@11`)
- Docker Desktop (or a compatible Docker Engine) and Docker Compose

## Set up and run

1. Install dependencies:

    ```bash
    make install
    ```

2. Start the infrastructure services (PostgreSQL, MinIO, and Dex OIDC) and apply the Prisma schema:

    ```bash
    make setup
    docker compose logs -f   # optional health check
    ```

3. Start the dev server:

    ```bash
    make dev
    ```

4. Open http://localhost:3000 and sign in with the local Dex OIDC provider (`admin@bunting.dev` / `password`). The first account to sign in becomes admin automatically.

## Local services

`docker compose` runs three services: PostgreSQL (database), MinIO (S3-compatible object storage for published artifacts), and Dex (a real OIDC identity provider; there is no credentials bypass in local dev).

| Service | URL | Credentials |
| --- | --- | --- |
| Bunting Admin | http://localhost:3000 | none |
| PostgreSQL | `localhost:5432` | `admin` / `admin123` |
| MinIO console | http://localhost:9001 | `admin` / `admin123` |
| MinIO API | http://localhost:9000 | none |
| Dex OIDC | http://auth.localhost:5556/dex | `admin@bunting.dev` / `password` |
| Prisma Studio | http://localhost:5555 | run `pnpm run db:studio` |

!!! note
    MinIO serves `config.json` and `config.json.sig` directly without injecting the `x-bunting-signature` header. The SDK's sibling-`.sig` fallback handles this automatically, so you can exercise signature verification locally with no proxy, as long as both objects are reachable from the SDK. See [Security model](../../concepts/security-model.md).

These development credentials live in the Docker containers; production deployments should use a managed database and S3; see [Production deployment](production-deployment.md).

## Inspect the database

Prisma Studio gives a browsable UI over the local database:

```bash
pnpm run db:studio    # http://localhost:5555
```

## Make targets

```bash
make install          # pnpm install --frozen-lockfile
make setup            # docker compose up + schema push
make dev              # Next.js dev server
make build            # Production build
make start            # Serve production build

make db-generate      # Regenerate Prisma client
make db-migrate       # Run database migrations
make lint             # ESLint
make format           # Prettier check
make type-check       # TypeScript compiler check
make test             # All tests
make test-unit        # Unit tests only
make test-integration # Integration tests (requires Postgres)
make test-e2e         # Playwright e2e tests
make smoke            # Full-stack core-flow smoke (fresh stack → login → app → flags → publish)
make clean            # Remove .next, coverage, node_modules
```

Direct pnpm / docker equivalents when needed outside Make:

```bash
docker compose up -d          # Start services
docker compose down           # Stop services
docker compose logs -f        # Tail logs
pnpm run db:studio            # Launch Prisma Studio UI
```

## Run the tests

```bash
make test             # all tests
make test-unit        # unit tests
make test-integration # integration tests (requires Postgres)
pnpm test:e2e         # Playwright e2e tests
```

For test types, coverage requirements, and deeper testing detail, see the [Bunting-Admin repository](https://github.com/BenjaminBriggs/Bunting-Admin) (`docs/testing.md`).

## Next steps

- [Production deployment](production-deployment.md): container image, managed Postgres, S3, and the CDN requirement
- [Authentication & access control](authentication.md): auth providers, roles, and the access list
