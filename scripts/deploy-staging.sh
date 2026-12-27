#!/usr/bin/env bash
# Authorized project checkout only. Does not pull code or change DNS/proxy.
set -Eeuo pipefail
umask 077
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
root="$(pwd -P)"
project=house-fragrance-oils
fail(){ printf 'ERROR: %s\n' "$*" >&2; exit 1; }
for cmd in docker flock git python3; do command -v "$cmd" >/dev/null || fail "$cmd is required."; done
docker info >/dev/null 2>&1 || fail 'Docker unavailable.'
docker compose version >/dev/null || fail 'Docker Compose v2 required.'
# The host poller may already hold this exact lock across its fast-forward.
# Refuse unknown arguments or an unrelated descriptor.
if [[ $# == 1 && "$1" == --staging-lock-held ]]; then
  [[ -e /proc/$$/fd/8 && /proc/$$/fd/8 -ef .staging-deploy.lock &&
     -e /proc/$$/fd/9 && /proc/$$/fd/9 -ef .database-provision.lock ]] ||
    fail 'Expected the inherited staging and database locks.'
elif [[ $# == 0 ]]; then
  exec 8>.staging-deploy.lock
  exec 9>.database-provision.lock
else
  fail 'Unknown staging deployment argument.'
fi
flock -n 8 || fail 'Another staging deployment is running.'
# Keep the same open file description through backup, migration and health checks.
flock -n 9 || fail 'A database operation is already running.'
git diff --quiet && git diff --cached --quiet || fail 'Tracked files have uncommitted changes; review before deploying.'
# Label the image with this checkout revision, not an inherited shell value.
export HOUSE_SOURCE_REVISION="$(git rev-parse HEAD)"
# Check all project containers before any stop or mutation.
while IFS= read -r id; do
  [[ -z "$id" ]] && continue
  location="$(docker inspect --format '{{index .Config.Labels "com.docker.compose.project.working_dir"}}' "$id")"
  [[ "$location" == "$root" ]] || fail 'Existing Compose project belongs to another checkout.'
  service="$(docker inspect --format '{{index .Config.Labels "com.docker.compose.service"}}' "$id")"
  if [[ "$service" == app ]]; then
    docker inspect --format '{{json .Config.Env}}' "$id" | python3 -c '
import json,sys
flags=[v for v in json.load(sys.stdin) if v.startswith("PUBLIC_SITE=")]
if flags!=["PUBLIC_SITE=0"]:
    raise SystemExit("Existing app is public or has unknown release mode")
' || {
      [[ "${HOUSE_ADOPT_LEGACY_PRIVATE:-0}" == 1 ]] ||
        fail 'Refusing staging upgrade of an unverified app.'
      python3 legacy_staging_guard.py "$id" "$root" ||
        fail 'Legacy private staging adoption refused.'
    }
  fi
done < <(docker ps -aq --filter "label=com.docker.compose.project=$project")
# Keep this command staging-only even if run from a shell with exported variables.
[[ "${PUBLIC_SITE:-0}" == 0 ]] || fail 'Public mode requested. Staging upgrade refused.'
# Reject requested live-commerce flags before stopping or modifying any service.
for flag in ENABLE_STRIPE_LIVE_CHECKOUT ENABLE_DIRECT_OFFERS ENABLE_BUNDLE_OFFERS; do
  [[ "${!flag:-0}" == 0 ]] || fail 'Live commerce requested. Staging upgrade refused.'
done
unset PUBLIC_SITE COMPOSE_PROJECT_NAME COMPOSE_FILE POSTGRES_PASSWORD RUNTIME_DB_PASSWORD SECRET_KEY APP_PORT PUBLIC_ORIGIN
compose=(docker compose -p "$project" --env-file .env -f compose.yaml)
# Existing app is stopped before migrations: old code must not process new schema.
if [[ -e .env ]]; then
  [[ -f .env && ! -L .env ]] || fail '.env must be a regular file.'
  "${compose[@]}" config --format json | python3 -c '
import json,sys
app=json.load(sys.stdin)["services"]["app"]
if str(app["environment"].get("PUBLIC_SITE","0"))!="0":
    raise SystemExit("Refusing to upgrade a public deployment with the staging command")
if any(str(app["environment"].get(flag,"0"))!="0" for flag in
       ("ENABLE_STRIPE_LIVE_CHECKOUT","ENABLE_DIRECT_OFFERS","ENABLE_BUNDLE_OFFERS")):
    raise SystemExit("Refusing staging upgrade with live commerce flags enabled")
' || fail 'Staging configuration check failed.'
  if [[ -n "$("${compose[@]}" --profile notifications ps -q notifications)" ]]; then
    fail 'Notification worker is running. Confirm staging isolation before upgrading.'
  fi
  # Refuse the build and the eventual service stop if estimated headroom is inadequate.
  python3 deployment_capacity.py || fail 'Insufficient or unobservable host capacity; existing app left running.'
  "${compose[@]}" build app maintenance
  # Check both built images as their default non-root user before stopping app.
  # No database access, port publishing, migration or writes are performed here.
  for service in maintenance app; do
    "${compose[@]}" run --rm --no-deps -T "$service" python scripts/check-image-source.py ||
      fail 'New image source preflight failed; existing app left running.'
  done
  python3 deployment_capacity.py || fail 'Insufficient or unobservable host capacity after build; existing app left running.'
  "${compose[@]}" stop app
elif [[ -n "$(docker ps -aq --filter "label=com.docker.compose.project=$project")" ]]; then
  fail 'Existing containers but .env missing; recover original configuration.'
fi
printf 'Preparing database and runtime role. Existing data will not be deleted.\n'
VERIFY_RESTORE=1 bash scripts/provision-database.sh --locked
"${compose[@]}" up -d --force-recreate --no-deps app
ready=0
for _ in $(seq 1 45); do
  if "${compose[@]}" exec -T app python -c 'import json,urllib.request; r=urllib.request.urlopen("http://127.0.0.1:8000/healthz",timeout=3); assert json.load(r)["ready"] is True' >/dev/null 2>&1; then ready=1;break;fi
  sleep 2
done
if [[ "$ready" != 1 ]]; then
  "${compose[@]}" stop app
  fail 'Application health check failed; app stopped. Review logs and backup; do not restore automatically.'
fi
id="$("${compose[@]}" ps -q app)"
[[ -n "$id" ]] || fail 'App container not running.'
if ! docker inspect --format '{{json .NetworkSettings.Ports}}' "$id" | "${compose[@]}" exec -T app python -c 'import json,sys; p=json.load(sys.stdin); bindings=[v for rows in p.values() for v in (rows or [])]; assert bindings and all(v["HostIp"]=="127.0.0.1" for v in bindings)' ; then
  "${compose[@]}" stop app
  fail 'Unexpected app port exposure; app stopped.'
fi
if ! "${compose[@]}" exec -T app python scripts/check-staging.py; then
  "${compose[@]}" stop app
  fail 'Staging response checks failed. Review the app logs before restarting.'
fi
if ! python3 deployment_checks.py --expected-revision "$HOUSE_SOURCE_REVISION"; then
  "${compose[@]}" stop app
  fail 'Running deployment evidence check failed; app stopped. Review the report.'
fi
printf 'STAGING_APP_DEPLOYED_AND_VERIFIED\nCommit: %s\n' "$HOUSE_SOURCE_REVISION"
printf 'Loopback only. Existing reverse proxy, DNS, other databases and public indexing are unchanged.\n'
