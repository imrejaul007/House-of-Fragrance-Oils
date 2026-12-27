# Optional host-side staging update poller

This is a **private staging-only** deployment mechanism, independent of GitHub Actions. It is not installed or enabled by a repository merge. Do not use it to change a public app, activate payment, alter DNS, or deploy another repository.

## Prerequisites

- The actual dedicated checkout is on local branch `main`, uses the exact approved origin, and has no uncommitted or unignored added files.
- The existing private Compose deployment is already healthy and verified at the checkout revision. Complete the initial staging setup and backup checks manually using `scripts/deploy-staging.sh`.
- The chosen deployment OS account has intentional access to this checkout, Docker and its existing `.env`, and non-interactive read-only Git credentials. Docker access is privileged; do not create a new account or grant Docker access automatically. Do not put credentials in the unit or remote URL.
- Confirm host capacity, independent backups, network access, the repo/main merge controls, and approval to poll automatically. The poller trusts the selected Git main branch and checks fast-forward history; it does not independently require an Actions status.

From the verified checkout:

```sh
bash scripts/poll-staging.sh --check
HOUSE_AUTO_STAGING=1 bash scripts/poll-staging.sh --apply
```

Check mode reads the remote main revision without changing tracked source, stopping services or migrating the database. Apply mode requires explicit opt-in, rejects dirty or diverged checkout, verifies the exact running revision with the read-only deployment probe, fetches main, advances only by fast-forward and acquires the same staging and database-operation locks during update. It reuses the existing capacity checks, restore-verified backup, migration runner, restricted runtime grants, loopback and noindex verification; it refuses public and live-commerce flags. An unchanged revision still requires the current deployment probe but never rebuilds unnecessarily.

## One-time operator setup

The two files under `deploy/` are example systemd units only. Replace the example OS account and absolute path with the verified host values and review the unit before copying it to `/etc/systemd/system/house-staging-poll.service` and `/etc/systemd/system/house-staging-poll.timer`. Run the service manually and inspect its result before enabling the timer. On an authorized compatible system, `systemctl daemon-reload`, `systemctl start house-staging-poll.service`, and `systemctl enable --now house-staging-poll.timer` are the ordinary installation steps. Review the systemd journal and service status; no credentials should appear.

The timer checks every five minutes (plus jitter). Disable it with `systemctl disable --now house-staging-poll.timer` before maintenance or public launch. It cannot start a public deployment and is not a production availability guarantee.

## Failure and recovery

A marker at the Git metadata path printed by `git rev-parse --git-path house-staging-poller.blocked` records the previous and candidate revisions before any tracked checkout change. If checkout, migration, health verification or execution fails or is interrupted, the marker persists and subsequent polls refuse to run. Inspect the actual app revision, schema history and backup evidence, and stop the timer before attempting manual recovery. Never reset source or restore the backup blindly over subsequent database changes. After authorized resolution and a successful exact-revision read-only deployment check, an operator may remove the marker and re-enable polling. No automatic database restore or forced rollback is performed.

The script and tests do not create or enable a service on the VPS. Production activation requires separate DNS/TLS/reverse proxy, genuine seller, stock/document and provider approvals and suitable production release automation.

## Checked one-time installation

On the authorized existing VPS, after the dedicated private app is healthy,
run the installer as root with the **existing checkout owner's account**. Never
create a new privileged account or grant Docker access just for this command.
The installer needs a regular mode-600 .env owned by that account.

```sh
bash scripts/install-staging-poller.sh --check EXISTING_ACCOUNT
HOUSE_INSTALL_STAGING_POLLER=1 bash scripts/install-staging-poller.sh --apply EXISTING_ACCOUNT
```

Check mode renders and verifies temporary systemd units, refuses conflicting or
symlinked installed units, checks noninteractive Git access and verifies the
running private staging revision under the existing account. It does not install
units or change services. Apply requires explicit opt-in, writes only absent
matching units, reloads systemd, executes the existing guarded poll once, and
only then enables and verifies the timer. Stop on any failure and inspect the
service journal. The poller retains its existing locks, staging-only checks,
backup/restore and no-blind-rollback behavior. The script cannot activate
public mode, enable payment, change the proxy, or modify unrelated services.
The systemd timer, service and the running revision must be observed on the
actual VPS before reporting permanent deployment as active.

## One-time legacy adoption (only revision c698cf9)

The initial live private image predated the PUBLIC_SITE flag and image revision label. The standard deploy refuses it. For that exact known legacy build only, a manual, explicit `HOUSE_ADOPT_LEGACY_PRIVATE=1 bash scripts/deploy-staging.sh` verifies the running container's complete tracked application source against the historical Git tree, requires no mounts, correct project ownership, loopback-only port, no live payment settings, successful health, noindex and robots denial. Any mismatch refuses deployment before the app is stopped. The normal backup/restore, migration and release verification still run. Do not set this opt-in in a timer; it is only for a one-time transition, and it cannot adopt a public app. After successful deployment, install the regular staging timer.

## Restrictive checkout permissions

The poller keeps its private host umask. Git can create tracked source files and
folders with modes 0600 and 0700. Normalize read and traversal permissions only
inside the built root-owned image, never on host credentials or private data.
The runtime remains non-root. Before stopping an existing app, the deploy script
checks both new images as their default runtime user, without database access
or published ports. A failed source check leaves the old app running. Disposable
CI explicitly reproduces the restrictive file and directory modes.
