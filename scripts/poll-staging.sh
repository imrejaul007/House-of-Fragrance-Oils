#!/usr/bin/env bash
# Staging-only fast-forward poller. Requires an already verified deployment.
set -Eeuo pipefail
umask 077
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
root="$(pwd -P)"
fail(){ printf 'ERROR: %s\n' "$*" >&2; exit 1; }
mode="${1:---check}"
[[ $# -le 1 && ( "$mode" == --check || "$mode" == --apply ) ]] ||
  fail 'Use --check (default) or --apply.'
for cmd in git flock timeout python3; do command -v "$cmd" >/dev/null || fail "$cmd is required."; done
[[ "$(git rev-parse --show-toplevel)" == "$root" ]] || fail 'Run from the dedicated repository checkout.'
[[ "$(git symbolic-ref --quiet --short HEAD)" == main ]] || fail 'A main-branch checkout is required.'
remote="$(git remote get-url origin)"
case "$remote" in
  https://github.com/imrejaul007/House-of-Fragrance-Oils|https://github.com/imrejaul007/House-of-Fragrance-Oils.git|git@github.com:imrejaul007/House-of-Fragrance-Oils.git|ssh://git@github.com/imrejaul007/House-of-Fragrance-Oils.git) ;;
  *) fail 'Origin does not match the authorized House of Fragrance Oils repository.' ;;
esac
# Hold the same lock as the manual staging command while verifying, updating
# tracked source and deploying. The child inherits this open file description.
exec 8>.staging-deploy.lock
flock -n 8 || fail 'Another staging deployment or poll is running.'
[[ -z "$(git status --porcelain --untracked-files=normal)" ]] ||
  fail 'Checkout is dirty; review the changes before any update.'
marker="$(git rev-parse --path-format=absolute --git-path house-staging-poller.blocked)"
[[ ! -e "$marker" ]] || fail 'An incomplete staging update needs operator review.'
current="$(git rev-parse HEAD)"
[[ "$current" =~ ^[0-9a-f]{40}$ ]] || fail 'Unexpected source revision.'
export GIT_TERMINAL_PROMPT=0
if [[ "$mode" == --check ]]; then
  result="$(timeout 90 git ls-remote --exit-code origin refs/heads/main 2>/dev/null)" ||
    fail 'Unable to read origin/main non-interactively.'
  target="${result%%$'\t'*}"
  [[ "$target" =~ ^[0-9a-f]{40}$ ]] || fail 'Unexpected remote revision.'
  printf 'STAGING_CHECK_ONLY\nCurrent: %s\nRemote: %s\n' "$current" "$target"
  printf 'No tracked files, services or database state changed.\n'
  exit 0
fi
[[ "${HOUSE_AUTO_STAGING:-0}" == 1 ]] || fail 'Set HOUSE_AUTO_STAGING=1 explicitly to enable the staging poller.'
[[ -f .env && ! -L .env ]] || fail 'An existing regular .env is required; complete initial staging provisioning manually.'
[[ "${PUBLIC_SITE:-0}" == 0 ]] || fail 'Public mode requested.'
for flag in ENABLE_STRIPE_LIVE_CHECKOUT ENABLE_DIRECT_OFFERS ENABLE_BUNDLE_OFFERS; do
  [[ "${!flag:-0}" == 0 ]] || fail 'Live commerce requested.'
done
# Protect migration script readers as well as the running app while changing source.
exec 9>.database-provision.lock
flock -n 9 || fail 'A database operation is already running.'
# The existing host must already be a healthy, exact-revision, private staging
# deployment with matching migration history, loopback binding and restricted role.
python3 deployment_checks.py --expected-revision "$current" >/dev/null ||
  fail 'Current staging deployment is not verified. Complete manual recovery before polling.'
timeout 90 git fetch --quiet --no-tags --no-recurse-submodules origin refs/heads/main >/dev/null 2>&1 ||
  fail 'Unable to fetch origin/main non-interactively.'
target="$(git rev-parse FETCH_HEAD)"
[[ "$target" =~ ^[0-9a-f]{40}$ ]] || fail 'Unexpected fetched revision.'
if [[ "$current" == "$target" ]]; then
  printf 'STAGING_CURRENT\nCommit: %s\n' "$current"
  exit 0
fi
git merge-base --is-ancestor "$current" "$target" ||
  fail 'Origin/main is not a fast-forward; no reset or force update attempted.'
[[ "$(git rev-parse HEAD)" == "$current" && -z "$(git status --porcelain --untracked-files=normal)" ]] ||
  fail 'Checkout changed while fetching; review before updating.'
# Leave the marker even on interrupt, checkout failure, or deploy failure: never
# keep retrying migrations or automatically restore a database over new data.
printf 'previous=%s\ncandidate=%s\n' "$current" "$target" > "$marker"
git merge --ff-only --no-edit "$target" >/dev/null ||
  fail 'Fast-forward failed; inspect the checkout and recovery marker.'
[[ "$(git rev-parse HEAD)" == "$target" ]] || fail 'Candidate revision did not match.'
bash scripts/deploy-staging.sh --staging-lock-held ||
  fail 'Staging update failed; inspect the existing service, migration history and backup. Do not reset blindly.'
python3 deployment_checks.py --expected-revision "$target" >/dev/null ||
  fail 'Final deployment evidence failed; inspect the staging update.'
rm -- "$marker"
printf 'STAGING_POLL_DEPLOYED_AND_VERIFIED\nCommit: %s\n' "$target"
