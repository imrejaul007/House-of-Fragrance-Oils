#!/usr/bin/env bash
# Read the existing House database only. No service startup, deletion or credential changes.
set -Eeuo pipefail
umask 077
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
root="$(pwd -P)"
project=house-fragrance-oils
fail(){ printf '%s\n' "$*" >&2; exit 1; }
dest="${1:?Supply an existing private absolute backup directory outside the checkout}"
[[ "$dest" == /* && -d "$dest" && ! -L "$dest" ]] || fail 'Choose an absolute, non-symlink directory.'
dest="$(cd "$dest" && pwd -P)"
[[ "$dest/" != "$root/"* && -O "$dest" && "$(stat -c %a "$dest")" == 700 ]] ||
  fail 'Use a separate backup directory owned by this account with mode 700.'
exec 9>.database-provision.lock
flock -n 9 || fail 'A database operation is already running.'
id="$(docker ps -q --filter "label=com.docker.compose.project=$project" --filter label=com.docker.compose.service=db)"
[[ "$id" =~ ^[0-9a-f]+$ ]] || fail 'Expected one running House database.'
location="$(docker inspect --format '{{index .Config.Labels "com.docker.compose.project.working_dir"}}' "$id")"
[[ "$location" == "$root" ]] || fail 'This database belongs to another checkout.'
[[ -z "$(docker port "$id")" ]] || fail 'Investigate the published database port.'
client=(docker exec -i "$id")
identity="$("${client[@]}" psql -X -U house_fragrance -d house_fragrance_oils -At -v ON_ERROR_STOP=1 -c \
  'SELECT current_database(),current_user,count(*),max(version) FROM schema_migrations')"
[[ "$identity" =~ ^house_fragrance_oils\|house_fragrance\|([1-9][0-9]*)\|([1-9][0-9]*)$ ]] ||
  fail 'Unexpected database identity or migration history.'
[[ "${BASH_REMATCH[1]}" == "${BASH_REMATCH[2]}" ]] || fail 'Incomplete migration history.'
python3 deployment_capacity.py --mode backup --backup-dir "$dest" ||
  fail 'Insufficient or unobservable space for backup and isolated restore.'
partial="$(mktemp "$dest/house-$(date -u +%Y%m%dT%H%M%SZ)-XXXXXX.partial")"
trap 'rm -f -- "$partial"' EXIT
"${client[@]}" pg_dump -Fc -U house_fragrance -d house_fragrance_oils > "$partial"
[[ -s "$partial" ]] || fail 'Empty archive.'
"${client[@]}" pg_restore --list < "$partial" >/dev/null
bash scripts/verify-backup.sh "$partial"
final="${partial%.partial}.dump"
ln -- "$partial" "$final"
(cd "$dest" && sha256sum -- "$(basename "$final")" > "$(basename "$final").sha256")
printf 'HOUSE_BACKUP_VERIFIED %s\n' "$final"
