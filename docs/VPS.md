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
