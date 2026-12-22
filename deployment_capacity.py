"""Read-only, conservative host-space estimate for the dedicated staging project.

No cleanup, restart, database mutation, backup or restore is performed here.
Inputs are local filesystem counters and the exact running database size.
"""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess

PROJECT = "house-fragrance-oils"
DATABASE = "house_fragrance_oils"
VOLUME = PROJECT + "_database"
ROOT = Path(__file__).resolve().parent
GIB = 1024 ** 3
MIB = 1024 ** 2
DEFAULT_RESERVE = 2 * GIB
MIN_FREE_INODES = 10000


def command(*args):
    result = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, timeout=40)
    if result.returncode:
        # Never reveal arbitrary command output, including provider configuration.
        raise RuntimeError("Capacity observation failed: " + " ".join(args[:2]))
    return result.stdout.strip()


def local_docker_root():
    # Docker contexts can refer to a remote host. Host statvfs is meaningful only
    # for the local Linux daemon used by the project's Compose scripts.
    endpoint = os.environ.get("DOCKER_HOST") if not os.environ.get("DOCKER_CONTEXT") else None
    if not endpoint:
        endpoint = command("docker", "context", "inspect", "--format",
                           '{{(index .Endpoints "docker").Host}}')
    if not endpoint.startswith("unix://"):
        raise RuntimeError("Only a local Unix-socket Docker daemon is supported")
    path = Path(command("docker", "info", "--format", "{{.DockerRootDir}}"))
    if not path.is_absolute() or not path.is_dir():
        raise RuntimeError("Docker storage root is not observable on this host")
    return path


def host_space(path):
    stat = path.stat()
    fs = os.statvfs(path)
    return {"device": stat.st_dev, "available_bytes": fs.f_bavail * fs.f_frsize,
            "free_inodes": fs.f_favail if fs.f_files else None}


def backup_space(path):
    # Do not create directories or follow an unexpected backup symlink.
    if path.is_symlink():
        raise RuntimeError("Backup directory must not be a symlink")
    if path.exists():
        if not path.is_dir():
            raise RuntimeError("Backup destination is not a directory")
        return host_space(path)
    if path != ROOT / "backups":
        raise RuntimeError("External backup directory must already exist")
    return host_space(ROOT)


def database_observation():
    volumes = command("docker", "volume", "ls", "--format", "{{.Name}}").splitlines()
    if VOLUME not in volumes:
        return None
    label = command("docker", "volume", "inspect", "--format",
                    '{{index .Labels "com.docker.compose.project"}}', VOLUME)
    if label != PROJECT:
        raise RuntimeError("Database volume is not owned by the dedicated project")
    ids = command("docker", "ps", "-q", "--filter",
                  "label=com.docker.compose.project=" + PROJECT,
                  "--filter", "label=com.docker.compose.service=db").splitlines()
    if len(ids) != 1 or not re.fullmatch(r"[0-9a-f]{12,64}", ids[0]):
        raise RuntimeError("Existing database requires one running dedicated DB container")
    ident = ids[0]
    location = command("docker", "inspect", "--format",
                       '{{index .Config.Labels "com.docker.compose.project.working_dir"}}', ident)
    if location != str(ROOT):
        raise RuntimeError("Database belongs to another checkout")
    mounts = json.loads(command("docker", "inspect", "--format", "{{json .Mounts}}", ident))
    if not any(m.get("Type") == "volume" and m.get("Name") == VOLUME
               and m.get("Destination") == "/var/lib/postgresql/data" for m in mounts):
        raise RuntimeError("Expected dedicated database volume is not mounted")
    if command("docker", "port", ident):
        raise RuntimeError("Database has published ports")
    result = command("docker", "exec", ident, "psql", "-X", "-U", "house_fragrance",
                     "-d", DATABASE, "-At", "-v", "ON_ERROR_STOP=1", "-c",
                     "SELECT current_database(), current_user, pg_database_size(current_database())")
    fields = result.split("|")
    if (len(fields) != 3 or fields[:2] != [DATABASE, "house_fragrance"]
            or not fields[2].isdigit() or int(fields[2]) <= 0):
        raise RuntimeError("Could not establish exact database identity and size")
    mount = "/var/lib/postgresql/data"
    device = int(command("docker", "exec", ident, "stat", "-c", "%d", mount))
    block, available, free_inodes, total_inodes = map(int, command(
        "docker", "exec", ident, "stat", "-f", "-c", "%S %a %d %c", mount).split())
    if min(device, available, free_inodes, total_inodes) < 0 or block <= 0:
        raise RuntimeError("Invalid database filesystem observation")
    return {"size_bytes": int(fields[2]), "space": {"device": device,
        "available_bytes": block * available,
        "free_inodes": free_inodes if total_inodes else None}}


def evaluate(docker, backup, database=None, mode="upgrade", reserve=DEFAULT_RESERVE):
    """Group workloads by device; charge reserve once per participating filesystem.

    Archive allowance: max(database size, 256 MiB).
    Temporary isolated restore: max(2x database size, 512 MiB).
    Migration/growth: max(database size, 512 MiB). Build/pull: 2 GiB.
    These are conservative planning allowances, not exact upper bounds.
    """
    if mode not in ("upgrade", "backup") or reserve < DEFAULT_RESERVE:
        raise ValueError("Invalid capacity budget")
    if mode == "backup" and database is None:
        raise ValueError("Backup requires an observed database")
    filesystems = {}
    def add(space, name, need):
        dev = space["device"]
        available, inodes = space["available_bytes"], space["free_inodes"]
        if min(dev, available, need) < 0 or inodes is not None and inodes < 0:
            raise ValueError("Invalid filesystem observation")
        row = filesystems.setdefault(dev, {"available_bytes": available,
            "free_inodes": inodes, "workloads": {}, "reserve_bytes": reserve})
        row["available_bytes"] = min(row["available_bytes"], available)
        if inodes is not None:
            row["free_inodes"] = inodes if row["free_inodes"] is None else min(row["free_inodes"], inodes)
        row["workloads"][name] = need
    if mode == "upgrade":
        add(docker, "build_and_pull_allowance", 2 * GIB)
    if database:
        size = database["size_bytes"]
        if size <= 0:
            raise ValueError("Invalid database size")
        add(backup, "archive_allowance", max(size, 256 * MIB))
        add(docker, "isolated_restore_allowance", max(2 * size, 512 * MIB))
        if mode == "upgrade":
            add(database["space"], "migration_growth_allowance", max(size, 512 * MIB))
    else:
        add(docker, "new_database_allowance", 512 * MIB)
    rows = []
    for row in filesystems.values():
        row["required_bytes"] = row["reserve_bytes"] + sum(row["workloads"].values())
        row["sufficient_bytes"] = row["available_bytes"] >= row["required_bytes"]
        row["sufficient_inodes"] = row["free_inodes"] is None or row["free_inodes"] >= MIN_FREE_INODES
        row["ready"] = row["sufficient_bytes"] and row["sufficient_inodes"]
        rows.append(row)
    return {"ready": all(row["ready"] for row in rows), "mode": mode,
            "database_exists": database is not None,
            "database_size_bytes": database["size_bytes"] if database else None,
            "filesystems": rows, "estimate_only": True}


def inspect_capacity(mode, backup_dir, reserve):
    docker = host_space(local_docker_root())
    database = database_observation()
    backup = backup_space(backup_dir)
    return evaluate(docker, backup, database, mode, reserve)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("upgrade", "backup"), default="upgrade")
    parser.add_argument("--backup-dir", type=Path, default=ROOT / "backups")
    parser.add_argument("--reserve-gib", type=int,
                        default=os.environ.get("HOUSE_CAPACITY_RESERVE_GIB", "2"))
    args = parser.parse_args()
    try:
        if not 2 <= args.reserve_gib <= 4096:
            raise ValueError("Reserve must be between 2 and 4096 GiB")
        if not args.backup_dir.is_absolute():
            raise ValueError("Backup directory must be absolute")
        outcome = inspect_capacity(args.mode, args.backup_dir, args.reserve_gib * GIB)
    except RuntimeError as exc:
        # All RuntimeErrors in this module are authored, non-secret check labels.
        outcome = {"ready": False, "estimate_only": True,
                   "failure": "capacity_observation_unavailable_or_invalid",
                   "detail": str(exc)}
    except (OSError, ValueError, subprocess.SubprocessError):
        # A failed observation is never treated as enough space; do not emit raw
        # subprocess errors or filesystem paths that might contain credentials.
        outcome = {"ready": False, "estimate_only": True,
                   "failure": "capacity_observation_unavailable_or_invalid"}
    print(json.dumps(outcome, indent=2))
    return 0 if outcome["ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
