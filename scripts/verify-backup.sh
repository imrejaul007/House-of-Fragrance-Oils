#!/usr/bin/env bash
# Test a trusted project backup in an ephemeral PostgreSQL 16 instance.
# Never connect to or restore over the source database.
set -Eeuo pipefail
umask 077
backup="${1:?Pass a trusted project pg_dump archive}"
[[ -s "$backup" && -f "$backup" ]] || { echo 'Missing or empty backup' >&2; exit 1; }
# Use a throwaway volume and no network interface or published port.
sandbox="$(docker run --detach --rm --network none -e POSTGRES_PASSWORD="$(openssl rand -hex 32)" -e POSTGRES_DB=restore_test postgres:16)"
trap 'docker rm --force --volumes "$sandbox" >/dev/null 2>&1 || true' EXIT
ready=0
for i in {1..60}; do
  # TCP only becomes available after initialization and the temporary server stop.
  if docker exec "$sandbox" pg_isready -h 127.0.0.1 -U postgres -d restore_test >/dev/null 2>&1; then
    ready=1
    break
  fi
  sleep 1
done
[[ "$ready" == 1 ]] || { echo 'Restore sandbox failed to start.' >&2; exit 1; }
docker exec -i "$sandbox" pg_restore -U postgres -d restore_test --no-owner --no-privileges --exit-on-error --single-transaction < "$backup"
docker exec -i "$sandbox" psql -X -U postgres -d restore_test -v ON_ERROR_STOP=1 <<'SQL'
DO $verify$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM schema_migrations WHERE version=1)
       OR (SELECT count(*) FROM departments) <> 7
       OR (SELECT count(*) FROM collections) <> 62 THEN
        RAISE EXCEPTION 'Unexpected project schema or taxonomy after restore';
    END IF;
END
$verify$;
SELECT max(version) AS restored_schema FROM schema_migrations;
SELECT count(*) AS restored_products FROM products;
SELECT count(*) AS restored_orders FROM orders;
SQL
echo 'ISOLATED_RESTORE_VERIFIED'
