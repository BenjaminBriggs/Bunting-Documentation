# Upgrading

Upgrading the admin means running a newer image. The container applies any new database migrations when it starts, and migrations only go forward, so a backup taken just before the upgrade is your way back.

Upgrading the admin never affects apps already in the field: they keep downloading the last published config. Read the [version notes](#version-notes) for every version between the one you run and the one you are moving to before you start.

## Upgrade the deploy bundle

From the bundle directory on the host:

1. Read the version notes below and the [release notes](../../reference/release-notes.md) for every version you are skipping over.
2. Take a backup:

    ```bash
    docker compose exec backup sh -c 'pg_dump --format=custom --file=/backups/bunting-pre-upgrade.dump'
    ```

3. Set `BUNTING_VERSION` in `.env` to the new version.
4. Pull and restart:

    ```bash
    docker compose pull app && docker compose up -d
    ```

5. Check the log (`docker compose logs app`) for `Applying database migrations` followed by `Starting server`, and that `/api/health` returns `200`.

Each release also ships a new bundle. Compare its `compose.yaml`, `Caddyfile`, `scripts/` and `.env.example` with your copy and bring over any changes; changing `BUNTING_VERSION` alone only updates the admin image.

## Upgrade elsewhere

- **Any container platform:** back up the database, change the image tag, and restart the single instance. If you run migrations separately (see [Single-instance assumptions](production-deployment.md#single-instance-assumptions)), run `prisma migrate deploy` from the new release first.
- **Render:** the blueprint builds the image from the connected branch of the repository and redeploys on new commits, so you run whatever that branch holds. Take a database backup before a new version deploys.

## Roll back

Migrations cannot be undone by starting an older image. To go back:

1. Stop the admin.
2. Drop and recreate the database, then restore the backup you took before upgrading into it. Restoring over the existing database (for example with `pg_restore --clean`) leaves behind tables and types that the newer migrations created, and the next upgrade then fails on them.
3. Start the previous image version.

With the deploy bundle:

```bash
docker compose stop app
docker compose cp backup:/backups/bunting-pre-upgrade.dump ./bunting-pre-upgrade.dump
docker compose cp ./bunting-pre-upgrade.dump postgres:/tmp/restore.dump
docker compose exec postgres dropdb -U bunting --force bunting
docker compose exec postgres createdb -U bunting bunting
docker compose exec postgres pg_restore -U bunting -d bunting /tmp/restore.dump
# set BUNTING_VERSION back to the previous version in .env, then:
docker compose up -d
```

The same commands restore any dump. The `backup` service writes `bunting-<UTC timestamp>.dump` files to the `backups` volume and deletes them after `BACKUP_KEEP_DAYS` (the pre-upgrade dump included, since its name matches), and `backup-offsite` copies them to `BACKUP_S3_BUCKET` under `BACKUP_S3_PREFIX`.

!!! warning
    Restored signing keys decrypt only with the `SIGNING_KEY_SECRET` (or KMS key) that was in use when the dump was taken.

## Version notes

### 1.0.0

The first stable release. If you ran the admin from source before 1.0.0, check each item.

**Before you start the new version**

- **`AUTH_TRUST_HOST` is required in production `oidc` mode.** Set `AUTH_TRUST_HOST=true` behind a reverse proxy (Caddy, Render, a load balancer), or set `AUTH_URL` to the public URL. Without either the server does not start serving requests (see [Boot sequence](production-deployment.md#boot-sequence)). `NEXTAUTH_URL` alone does not count. The deploy bundle and the Render blueprint set it.

**What the migrations change**

- **Signing keys gain a status.** Keys that were active become `ACTIVE` (if an app had several, the newest stays `ACTIVE` and the others become `STANDBY`); inactive keys become `RETIRED` and drop out of bootstrap files. The next bootstrap download or publish mints a `STANDBY` key for any app without one, so download a fresh `BuntingConfig.plist` or `bunting_config.json` for your next app release: it will trust two keys. See [Signing Keys & Security Operations](key-management.md).
- **Signing keys are no longer deleted with their app.** Deleting an app requires an admin, the typed app identifier, and explicit confirmation that its keys will be deleted. Export any key you may need first.
- **Tests and rollouts record an outcome** (`COMPLETED` or `ABANDONED`). Entries archived before 1.0.0 have none.

**Behavior that changed**

- **Publish refuses anything an SDK would not decode losslessly.** Fix the reported item and publish again. The cases most likely in existing data are A/B test group percentages that aren't whole numbers from 0 to 100 or that add up to more than 100, and fractional rollout percentages.
- **Date flags are instants.** The dashboard edits a date and time in your local time zone and stores the UTC instant (`2026-06-25T10:30:00.000Z`), the only form the SDKs decode. Older dashboards stored date-only values (`2026-06-25`), which the SDKs could never read, so apps always got the call-site default. These are now published as midnight UTC: check any date flag whose intended moment is not midnight UTC.
- **A/B test remainder.** Users whose bucket lands past every group, or in a group with no value for a flag, fall through to the next variant or the default instead of getting the first group's value. This matches the 1.0 SDKs.
- **Complete keeps what users were getting.** Completing a test (choosing a winner) or a rollout writes its value into the attached flags; **Abandon** removes it. Both take effect on the next publish. The old Complete returned users to the flag default.
- **Immutable after creation:** flag key and type, test and rollout keys, and the app identifier. Updating and deleting apps is admin-only.
- **Test edits no longer wipe values.** Before 1.0.0, saving a test from its edit page replaced every group's per-flag values with empty strings. If you edited a test that way, check its group values on the Flags page before publishing.
