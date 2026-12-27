#!/usr/bin/env bash
# Dedicated private staging master import. Stream archive only; never add it to Git.
set -Eeuo pipefail
umask 077
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
fail(){ printf 'ERROR: %s\n' "$*" >&2; exit 1; }
[[ $# == 2 && ( "$1" == --check || "$1" == --apply ) ]] || fail 'Use --check or --apply with the reviewed private ZIP path.'
mode="$1"; package="$2"
[[ "$package" == /* && -f "$package" && ! -L "$package" ]] || fail 'Provide an absolute regular archive path outside the repository.'
path="$(realpath -e -- "$package")"
case "$path" in "$(pwd -P)"/*) fail 'Keep the confidential archive outside the checkout.';; esac
[[ "$(stat -c '%a' "$package")" == 600 ]] || fail 'Private archive must be mode 600.'
[[ -f .env && ! -L .env ]] || fail 'Existing dedicated staging configuration required.'
exec 8>.staging-deploy.lock
flock -n 8 || fail 'A staging operation is running; retry after it finishes.'
exec 9>.database-provision.lock
flock -n 9 || fail 'A database operation is running; retry after it finishes.'
[[ -z "$(git status --porcelain --untracked-files=normal)" ]] || fail 'Checkout must be clean.'
[[ ! -e "$(git rev-parse --path-format=absolute --git-path house-staging-poller.blocked)" ]] || fail 'Unresolved deployment marker.'
if [[ "$mode" == --apply ]]; then
  [[ "${HOUSE_IMPORT_MASTER:-0}" == 1 ]] || fail 'Set HOUSE_IMPORT_MASTER=1 explicitly after previewing.'
fi
python3 deployment_checks.py --expected-revision "$(git rev-parse HEAD)" >/dev/null ||
  fail 'Current private staging release has not been verified.'
python3 master_package.py --verify < "$path"
docker compose -p house-fragrance-oils --env-file .env -f compose.yaml run --rm --no-deps -T maintenance python master_package.py "$mode" < "$path"
