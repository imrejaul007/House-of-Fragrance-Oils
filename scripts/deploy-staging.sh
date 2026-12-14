#!/usr/bin/env bash
# Authorized project checkout only. Does not pull code or change DNS/proxy.
set -Eeuo pipefail
umask 077
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
root="$(pwd -P)"
project=house-fragrance-oils
fail(){ printf 'ERROR: %s\n' "$*" >&2; exit 1; }
for cmd in docker flock git; do command -v "$cmd" >/dev/null || fail "$cmd is required."; done
docker info >/dev/null 2>&1 || fail 'Docker unavailable.'
docker compose version >/dev/null || fail 'Docker Compose v2 required.'
exec 8>.staging-deploy.lock
flock -n 8 || fail 'Another staging deployment is running.'
git diff --quiet && git diff --cached --quiet || fail 'Tracked files have uncommitted changes; review before deploying.'
# Check all project containers before any stop or mutation.
while IFS= read -r id; do
  [[ -z "$id" ]] && continue
  location="$(docker inspect --format '{{index .Config.Labels "com.docker.compose.project.working_dir"}}' "$id")"
  [[ "$location" == "$root" ]] || fail 'Existing Compose project belongs to another checkout.'
done < <(docker ps -aq --filter "label=com.docker.compose.project=$project")
unset COMPOSE_PROJECT_NAME COMPOSE_FILE POSTGRES_PASSWORD RUNTIME_DB_PASSWORD SECRET_KEY APP_PORT PUBLIC_ORIGIN
compose=(docker compose -p "$project" --env-file .env -f compose.yaml)
# Existing app is stopped before migrations: old code must not process new schema.
if [[ -e .env ]]; then
  [[ -f .env && ! -L .env ]] || fail '.env must be a regular file.'
  "${compose[@]}" config --quiet
  "${compose[@]}" stop app
elif [[ -n "$(docker ps -aq --filter "label=com.docker.compose.project=$project")" ]]; then
  fail 'Existing containers but .env missing; recover original configuration.'
fi
printf 'Preparing database and runtime role. Existing data will not be deleted.\n'
bash scripts/provision-database.sh
"${compose[@]}" up -d --no-deps app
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
"${compose[@]}" exec -T app python -c 'import urllib.request; r=urllib.request.urlopen("http://127.0.0.1:8000/",timeout=10); assert r.status==200 and "noindex" in r.headers.get("X-Robots-Tag",""); print("Staging homepage verified")'
printf 'STAGING_APP_DEPLOYED_AND_VERIFIED\nCommit: %s\n' "$(git rev-parse HEAD)"
printf 'Loopback only. Existing reverse proxy, DNS, other databases and public indexing are unchanged.\n'
