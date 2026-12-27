#!/usr/bin/env bash
# Dedicated staging only. Initial deployment and user access are prerequisites.
set -Eeuo pipefail
umask 077
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
root="$(pwd -P)"
fail(){ printf 'ERROR: %s\n' "$*" >&2; exit 1; }
[[ $# == 2 && ( "$1" == --check || "$1" == --apply ) ]] ||
  fail 'Use --check ACCOUNT or --apply ACCOUNT (existing checkout account).'
mode="$1"; account="$2"
[[ "$(id -u)" == 0 ]] || fail 'Run from an authorized root shell on the existing VPS.'
for command in git systemctl systemd-analyze runuser python3 stat cmp install; do
  command -v "$command" >/dev/null || fail "$command is required."
done
[[ "$account" =~ ^[a-z_][a-z0-9_-]{0,31}$ ]] || fail 'Invalid deployment account.'
id "$account" >/dev/null 2>&1 || fail 'Deployment account does not exist.'
[[ "$(stat -c %U "$root")" == "$account" ]] || fail 'Checkout owner must be the existing deployment account.'
[[ -f .env && ! -L .env ]] || fail 'Initial private deployment must be provisioned first.'
[[ "$(stat -c %U .env)" == "$account" && "$(stat -c %a .env)" == 600 ]] ||
  fail 'Existing .env must be mode 600 and owned by the deployment account.'
work="$(mktemp -d)"
trap 'rm -rf -- "$work"' EXIT
python3 staging_poller_units.py "$root" "$account" "$work"
systemd-analyze verify "$work/house-staging-poll.service" "$work/house-staging-poll.timer" ||
  fail 'Generated unit verification failed.'
for name in house-staging-poll.service house-staging-poll.timer; do
  dest="/etc/systemd/system/$name"
  fragment="$(systemctl show --property=FragmentPath --value "$name" 2>/dev/null || true)"
  [[ -z "$fragment" || "$fragment" == "$dest" ]] || fail 'A different installed systemd unit already exists.'
  [[ ! -L "$dest" ]] || fail 'Refusing to replace a symlinked unit.'
  if [[ -e "$dest" ]]; then
    cmp -s "$work/$name" "$dest" || fail 'Existing unit differs; review it manually rather than overwriting.'
  fi
done
# These checks execute as the same checkout owner, not with more Git privileges.
runuser -u "$account" -- bash scripts/poll-staging.sh --check
current="$(runuser -u "$account" -- git rev-parse HEAD)"
runuser -u "$account" -- python3 deployment_checks.py --expected-revision "$current" >/dev/null ||
  fail 'Existing staging deployment is not verified.'
if [[ "$mode" == --check ]]; then
  printf 'STAGING_POLLER_INSTALL_CHECK_PASSED\nNo systemd units or service settings changed.\n'
  exit 0
fi
[[ "${HOUSE_INSTALL_STAGING_POLLER:-0}" == 1 ]] ||
  fail 'Set HOUSE_INSTALL_STAGING_POLLER=1 explicitly for authorized installation.'
# Install only absent units; never overwrite a changed unit or create an account.
for name in house-staging-poll.service house-staging-poll.timer; do
  dest="/etc/systemd/system/$name"
  if [[ ! -e "$dest" ]]; then
    install -o root -g root -m 0644 "$work/$name" "$dest"
  fi
done
systemctl daemon-reload
# Confirm one real poll (which may safely advance an approved main) before enabling periodic deployment.
systemctl start house-staging-poll.service ||
  fail 'Initial poll failed; timer was not enabled by this run. Review the service journal.'
systemctl enable --now house-staging-poll.timer
systemctl is-enabled --quiet house-staging-poll.timer &&
  systemctl is-active --quiet house-staging-poll.timer ||
  fail 'Timer was not confirmed enabled and active.'
printf 'STAGING_POLLER_INSTALLED_AND_ACTIVE\n'
printf 'Timer is private staging only; public mode and live commerce remain blocked.\n'
