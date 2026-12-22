#!/usr/bin/env bash
# Provision ONLY the dedicated House of Fragrance Oils database.
# Execute on the authorized VPS from a trusted checkout.
set -Eeuo pipefail
umask 077
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
root="$(pwd -P)"
project=house-fragrance-oils
volume="${project}_database"
fail(){ printf 'ERROR: %s\n' "$*" >&2; exit 1; }
for cmd in docker openssl flock git python3; do command -v "$cmd" >/dev/null || fail "$cmd is required; no host packages were installed."; done
docker info >/dev/null 2>&1 || fail 'Docker daemon unavailable or permission denied.'
docker compose version >/dev/null 2>&1 || fail 'Docker Compose v2 is required.'
if [[ "${1:-}" == --locked ]]; then
  [[ /proc/$$/fd/9 -ef .database-provision.lock ]] || fail 'Missing inherited deployment lock.'
else
  exec 9>.database-provision.lock
fi
flock -n 9 || fail 'Another database provisioning process is running.'
# Refuse to adopt a project belonging to another checkout.
while IFS= read -r id; do
  [[ -z "$id" ]] && continue
  location="$(docker inspect --format '{{index .Config.Labels "com.docker.compose.project.working_dir"}}' "$id")"
  [[ "$location" == "$root" ]] || fail "Project already belongs to another checkout: $location. Use that checkout."
done < <(docker ps -aq --filter "label=com.docker.compose.project=$project")
existing=0
if docker volume inspect "$volume" >/dev/null 2>&1; then
  existing=1
  label="$(docker volume inspect --format '{{index .Labels "com.docker.compose.project"}}' "$volume")"
  [[ "$label" == "$project" ]] || fail 'Existing volume does not belong to this Compose project.'
fi
# Capacity check before initializing credentials, creating volumes or running migrations.
python3 deployment_capacity.py || fail 'Insufficient or unobservable host capacity; database provisioning refused.'
if [[ ! -e .env ]]; then
  [[ "$existing" == 0 ]] || fail 'Database volume exists but .env is missing; recover the original credentials before proceeding.'
  tmp="$(mktemp .env.new.XXXXXX)"
  trap 'rm -f -- "$tmp"' EXIT
  {
    printf 'POSTGRES_PASSWORD=%s\n' "$(openssl rand -hex 32)"
    printf 'RUNTIME_DB_PASSWORD=%s\n' "$(openssl rand -hex 32)"
    printf 'SECRET_KEY=%s\n' "$(openssl rand -hex 32)"
    printf 'APP_PORT=8087\nREQUIRE_STAFF_MFA=1\nAGGREGATE_METRICS=0\nPUBLIC_ORIGIN=\n'
  } > "$tmp"
  chmod 600 "$tmp"
  mv -n -- "$tmp" .env
  [[ -f .env ]] || fail 'Could not initialize .env.'
  rm -f -- "$tmp"
  trap - EXIT
fi
[[ -f .env && ! -L .env ]] || fail '.env must be a regular, non-symlink file.'
chmod 600 .env
# Compose reads secrets from this project's file, never from unrelated shell variables.
unset COMPOSE_PROJECT_NAME COMPOSE_FILE POSTGRES_PASSWORD RUNTIME_DB_PASSWORD SECRET_KEY APP_PORT
compose=(docker compose -p "$project" --env-file .env -f compose.yaml)
"${compose[@]}" config --quiet
"${compose[@]}" up -d --no-recreate db
ready=0
for _ in $(seq 1 60); do
  if "${compose[@]}" exec -T db pg_isready -U house_fragrance -d house_fragrance_oils >/dev/null 2>&1; then ready=1; break; fi
  sleep 2
done
[[ "$ready" == 1 ]] || fail 'PostgreSQL failed readiness check.'
if [[ "$existing" == 1 ]]; then
  mkdir -p backups
  chmod 700 backups
  backup="$(mktemp backups/pre-migration-XXXXXX.dump)"
  if ! "${compose[@]}" exec -T db pg_dump -U house_fragrance -d house_fragrance_oils -Fc > "$backup"; then
    rm -f -- "$backup"; fail 'Backup failed; no migrations run.'
  fi
  [[ -s "$backup" ]] || fail 'Backup is empty; no migrations run.'
  (cd backups && sha256sum -- "$(basename "$backup")" > "$(basename "$backup").sha256")
  printf 'Pre-migration backup created at %s (secure it off-host).\n' "$backup"
  if [[ "${GITHUB_ACTIONS:-false}" == true || "${VERIFY_RESTORE:-0}" == 1 ]]; then
    bash scripts/verify-backup.sh "$backup" || fail 'Isolated restore failed; no migrations run.'
  fi
fi
"${compose[@]}" build maintenance app
"${compose[@]}" run --rm --no-deps -T maintenance python manage.py migrate
"${compose[@]}" run --rm --no-deps -T maintenance python manage.py grant-runtime
"${compose[@]}" run --rm --no-deps -T app python -c '
import json
from pathlib import Path
import psycopg
with psycopg.connect(connect_timeout=10) as c:
    db,user=c.execute("SELECT current_database(), current_user").fetchone()
    actual=[r[0] for r in c.execute("SELECT version FROM schema_migrations ORDER BY version")]
    expected=sorted(int(p.name.split("_",1)[0]) for p in Path("db").glob("*.sql"))
    depts,cols,countries=c.execute("SELECT (SELECT count(*) FROM departments),(SELECT count(*) FROM collections),(SELECT count(*) FROM country_registry)").fetchone()
    restricted=not c.execute("SELECT has_schema_privilege(current_user, %s, %s) OR has_table_privilege(current_user, %s, %s)",("public","CREATE","staff","INSERT")).fetchone()[0]
    if db!="house_fragrance_oils" or user!="house_fragrance_runtime" or actual!=expected or (depts,cols,countries)!=(7,62,249) or not restricted:
        raise SystemExit("Database acceptance check failed")
    print(json.dumps({"database":db,"runtime_role":user,"migrations":actual,"departments":depts,"collections":cols,"country_territory_entries":countries,"restricted_role":restricted,"ready":True}))
'
id="$("${compose[@]}" ps -q db)"
[[ -n "$id" ]] || fail 'Database container is not running.'
[[ -z "$(docker port "$id")" ]] || fail 'Database has published ports; inspect before deployment.'
printf 'DATABASE_PROVISIONED_AND_VERIFIED\n'
printf 'Commit: %s\n' "$(git rev-parse HEAD)"
printf 'Database stays private. No persistent web app, DNS, proxy or other brand changes were made by this script.\n'
