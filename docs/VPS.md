# Dedicated VPS deployment (staging)

No VPS or database has been provisioned by this commit. Run on the existing authorized VPS only. Verify Docker Compose v2, available RAM/disk, backups, firewall and unused port before deploying; do not change existing brands' services. This stack creates a separate named PostgreSQL database and volume, with no database port published. It does not use a paid managed database.

1. Clone this repo into a dedicated directory and verify the desired main commit.
2. Copy .env.example to .env; set file mode 600. Generate unique values using openssl rand -hex 32 for POSTGRES_PASSWORD, RUNTIME_DB_PASSWORD and SECRET_KEY. Never paste them into chat or GitHub. Choose an unused APP_PORT.
3. Run docker compose config --quiet, then docker compose up -d db.
4. Run docker compose run --rm maintenance python manage.py migrate, then docker compose run --rm maintenance python manage.py grant-runtime. Use maintenance also for create-staff, import-catalog and attach-document.
5. Run docker compose up -d --build app.
6. Run curl -fsS http://127.0.0.1:8087/healthz (adjust port); verify ready=true. Run docker compose exec -T db psql -U house_fragrance -d house_fragrance_oils -c "select count(*) from collections;" (expect 62).
7. Configure existing reverse proxy for a dedicated staging hostname, HTTPS, access restriction, request rate limits and upstream loopback port. Do not replace the existing default virtual host. Validate config before reload. Secure cookies require HTTPS for browser form submission.
8. Back up before every deployment: docker compose exec -T db pg_dump -U house_fragrance -d house_fragrance_oils -Fc > backup.dump; secure and encrypt backup, and test restoring to a separate staging database. Keep backups outside the repo and away from public web roots.
9. Rollback: stop app, checkout last known working release, rebuild app, restart and verify health. Restore database only from a verified backup after evaluating migration compatibility; do not use docker compose down -v.

The web process uses a restricted non-owner role, while maintenance uses the owner. The runtime role has data-level permissions necessary for authenticated staff operations, but cannot create schema objects, modify staff accounts, delete tables or alter audit events. Re-run grant-runtime after schema changes. On an existing installation, configure the new distinct runtime password before upgrading. Review retention, privacy, admin authentication, spam control, monitoring and email delivery before public traffic.

## Database-only provisioning on the existing VPS

On the authorized Hostinger VPS Web Console, use a dedicated checkout and run `bash scripts/provision-database.sh`. It checks Docker and existing Compose ownership, generates private credentials only for a new deployment, leaves existing credentials unchanged, takes a pre-migration dump when the project's volume already exists, applies migrations, grants the restricted runtime role, and checks the actual database, role, migration versions, catalog counts and absence of published database ports. It does not start the persistent web application or alter the proxy, DNS, host packages or another project's services. If it reports an error, stop and investigate rather than resetting credentials or deleting volumes. This script requires existing Docker Compose v2, OpenSSL and flock, sufficient disk/RAM and an authorized shell. A successful run prints DATABASE_PROVISIONED_AND_VERIFIED and a non-secret JSON result. That output is required before claiming actual VPS provisioning.

## Staging application upgrade

After the administrator has reviewed the exact desired commit and updated the existing checkout, run `bash scripts/deploy-staging.sh` during an approved maintenance window. It refuses a different project checkout or dirty tracked files, stops only this project's application, backs up an existing database through the provisioning script, applies only missing migrations, refreshes grants, rebuilds and checks the app and loopback-only binding. Failure can leave this app stopped, so plan downtime and review logs/backups before retrying. It never force-pulls Git, restores a database, deletes a volume, changes other brand services, or opens public indexing. The script applies only to the dedicated Compose deployment, not an unrelated external database. Verify output STAGING_APP_DEPLOYED_AND_VERIFIED on the actual VPS; CI success is not proof of production deployment.

## Staging verification and repeat backups

The staging script requires Python 3 on the host. It checks the effective Compose public mode and notification worker before stopping an existing app. Existing databases must pass an isolated restore before migration. Allow space for the archive, temporary database and new image build. A failure after the stop requires operator review. When the service starts, the loopback check reads the database health response, homepage, research and FAQ pages, destination search, Singapore guide, private pilot and robots file. Each must remain excluded from indexing. Repeat it with `docker compose exec -T app python scripts/check-staging.py`.

Run `bash scripts/backup-database.sh /absolute/private/directory` from the dedicated checkout. The directory must already exist outside the checkout, be owned by the backup account and have mode 700. The script uses the project lock and checks the container, database identity, migration count and port exposure. It creates an archive, restores it in a disposable isolated PostgreSQL container and writes a SHA-256 sidecar for the completed dump. A failed restore removes only the new incomplete archive.

For daily backups, use the existing host scheduler to call the same script by absolute path under the same account. Schedule it outside the deployment window. Alert on missing or failed runs. Keep the destination off the web root, monitor free space, encrypt copies off-host and set retention according to the applicable policy. The script installs no schedule and never deletes older backups. Verify a transferred archive with `sha256sum -c NAME.dump.sha256` from the destination directory and test a trusted copy with `bash scripts/verify-backup.sh /path/to/NAME.dump`.

### Upgrade checks for schema 024

The staging script holds the database lock before stopping the app and through final verification. A running backup, a public app container, or an app with unknown release mode blocks the upgrade. Check the running configuration before retrying. The internal --locked flag requires the inherited lock descriptor. Pre-migration dumps have adjacent SHA-256 files. Verify them from the backups directory with `sha256sum --check ./*.dump.sha256`. Store independent copies off-host.

The uncached /healthz endpoint requires contiguous migration history, the expected department, collection and destination counts and the active product translation review trigger. Investigate an unexpected 503 before routing traffic. The endpoint does not verify seller approval or third-party services.

## Read-only running deployment evidence (Phase 00B)

The staging deployment command now labels its app build with the trusted checkout's
full Git revision and verifies the actual running container before reporting success.
The label is build metadata, not a cryptographic attestation of the image contents.
Use only a reviewed checkout and build context.

After deploying the new revision, run from the same authorized checkout:

```sh
python3 deployment_checks.py --expected-revision "$(git rev-parse HEAD)"
```

The command checks the exact project and checkout labels, running app image
revision, app loopback binding, absence of published database ports, actual
database and restricted runtime role, migration history, local HTTP health and
disabled staging commerce flags. It uses a read-only database transaction,
does not pull, build, restart, write to the database or alter any settings.
It returns nonzero for missing evidence. A legacy unlabeled image fails
revision verification; do not interpret that as evidence of a damaged database.

Run the existing readiness report separately for catalogue and editorial
coverage. Neither report proves external TLS/DNS, encrypted off-host backup,
provider acceptance or public deployment. Keep detailed reports private.

## Phase 00C / 14B — Read-only storage preflight

Run `python3 deployment_capacity.py` from the trusted dedicated checkout on
the **same local Linux Docker host** before provisioning or upgrading.
The report uses the actual available filesystem blocks, inode headroom and, if
the dedicated volume already exists, the exact PostgreSQL database size from the
running, private, checkout-owned database. It does not expose credentials,
read customer rows, delete files, prune Docker, change configuration or start or
stop a service. A remote Docker context, stopped/unobservable existing database,
foreign volume, published database port or unreadable filesystem is a hard
failure. Review the actual host before proceeding rather than overriding it.

Estimated allowances: 2 GiB reserve per distinct participating filesystem,
2 GiB for build/pull, at least 256 MiB or one current DB size for an archive,
at least 512 MiB or two DB sizes for the isolated restore, and at least 512 MiB
or one DB size for migration/growth. A fresh database receives a 512 MiB minimum
allowance. Shared devices are grouped to avoid pretending that each has separate
free capacity. The report also requires at least 10,000 free inodes when the
filesystem reports an inode count. These are planning heuristics, not hard
upper bounds; other services, image layers, WAL, temporary files, tablespaces,
filesystem quotas and concurrent operations may change actual needs. Review
the full host capacity and retain verified off-host backups.

The existing scripts now fail before build, check again before stopping an
existing staging app, and refuse provisioning before credential or volume
initialization if this preflight fails. Repeat backup also checks the requested
existing private backup directory and estimated isolated restoration space
before creating a partial archive. Default reserve may be increased, never
reduced below 2 GiB, with `HOUSE_CAPACITY_RESERVE_GIB` or the standalone
`--reserve-gib` option. A nonzero exit is not a request to delete anything.
For direct restoration of an archive without the source database, the operator
must independently establish sufficient uncompressed restore headroom.

The check cannot guarantee successful deployment or reserve space; another
process can consume capacity after the check. CI uses only disposable
infrastructure. It does not measure the current Hostinger VPS.

## Optional staged automatic updates

After manually verifying the authorized dedicated private staging deployment, the [host-side staging poller](STAGING_POLLER.md) can check main and apply fast-forward updates without using GitHub Actions as a deployment runner. It requires explicit host opt-in and verified current revision, holds both existing locks, and stops retries after a failed update. Do not enable until the actual VPS path, service account, repo access and baseline health are independently checked. Public deployment is intentionally refused.
