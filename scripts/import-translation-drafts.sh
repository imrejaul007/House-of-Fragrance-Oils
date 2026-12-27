#!/usr/bin/env bash
# Dedicated private staging translation intake. Never put translated draft data in Git.
set -Eeuo pipefail
umask 077
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
fail(){ printf 'ERROR: %s\n' "$*" >&2; exit 1; }
[[ $# == 2 && ( "$1" == --check || "$1" == --apply ) ]] || fail 'Use --check or --apply with a private translation CSV path.'
mode="$1"; input="$2"
[[ "$input" == /* && -f "$input" && ! -L "$input" ]] || fail 'Provide an absolute regular CSV path outside the repository.'
path="$(realpath -e -- "$input")"
case "$path" in "$(pwd -P)"/*) fail 'Keep the private CSV outside the checkout.';; esac
[[ "$(stat -c '%a' "$path")" == 600 ]] || fail 'Private CSV must be mode 600.'
[[ "$(stat -c '%s' "$path")" -le 33554432 ]] || fail 'Private CSV exceeds 32 MiB.'
[[ -f .env && ! -L .env ]] || fail 'Existing dedicated staging configuration required.'
args=()
if [[ "$mode" == --apply ]]; then
  [[ "${HOUSE_IMPORT_TRANSLATIONS:-0}" == 1 ]] || fail 'Set HOUSE_IMPORT_TRANSLATIONS=1 explicitly after previewing.'
  args+=(--apply)
fi
exec 8>.staging-deploy.lock
flock -n 8 || fail 'A staging operation is running; retry after it finishes.'
exec 9>.database-provision.lock
flock -n 9 || fail 'A database operation is running; retry after it finishes.'
[[ -z "$(git status --porcelain --untracked-files=normal)" ]] || fail 'Checkout must be clean.'
[[ ! -e "$(git rev-parse --path-format=absolute --git-path house-staging-poller.blocked)" ]] || fail 'Unresolved deployment marker.'
python3 deployment_checks.py --expected-revision "$(git rev-parse HEAD)" >/dev/null ||
  fail 'Current private staging release has not been verified.'
docker compose -p house-fragrance-oils --env-file .env -f compose.yaml run --rm --no-deps -T maintenance python manage.py translation-import "${args[@]}" < "$path"
