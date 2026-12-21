"""Read-only staging deployment checks. Never emits credentials or customer data."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
from urllib.request import build_opener, ProxyHandler

PROJECT = "house-fragrance-oils"
DB = "house_fragrance_oils"
ROLE = "house_fragrance_runtime"
LABEL = "org.opencontainers.image.revision"
ROOT = Path(__file__).resolve().parent
SHA = re.compile(r"[0-9a-f]{40}")


def bindings(ports):
    return [item for entries in (ports or {}).values() for item in (entries or [])]


def evaluate(expected, app, database, runtime):
    """Check selected, non-secret metadata; a build label is not attestation."""
    failures = []
    def require(ok, name):
        if not ok:
            failures.append(name)
    require(bool(SHA.fullmatch(expected)), "invalid_expected_revision")
    require(app.get("revision") == expected, "app_image_revision_mismatch")
    require(app.get("running") is True and database.get("running") is True,
            "container_not_running")
    app_ports = bindings(app.get("ports"))
    require(bool(app_ports) and all(p.get("HostIp") == "127.0.0.1" for p in app_ports)
            and bool((app.get("ports") or {}).get("8000/tcp")), "app_not_loopback_only")
    require(not bindings(database.get("ports")), "database_published_ports")
    require(runtime.get("database") == DB and runtime.get("role") == ROLE,
            "database_identity")
    require(runtime.get("restricted_role") is True, "runtime_role_privilege")
    require(runtime.get("schema_ready") is True, "migration_history")
    require(runtime.get("health_ready") is True, "application_health")
    require(runtime.get("staging_mode") is True, "public_or_unknown_release_mode")
    require(runtime.get("live_flags_disabled") is True, "live_commerce_flags")
    return failures


def command(*args):
    # Discard stderr: a failing provider command can include private configuration.
    result = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, timeout=40)
    if result.returncode != 0:
        raise RuntimeError("Command failed: " + args[0] + " " + args[1])
    return result.stdout.strip()


def container(service):
    ids = command("docker", "ps", "-q", "--filter",
                  "label=com.docker.compose.project=" + PROJECT,
                  "--filter", "label=com.docker.compose.service=" + service).splitlines()
    if len(ids) != 1 or not re.fullmatch(r"[0-9a-f]{12,64}", ids[0]):
        raise RuntimeError("Expected exactly one running " + service + " container")
    keys = [
        '{{json (index .Config.Labels "com.docker.compose.project.working_dir")}}',
        '{{json (index .Config.Labels "com.docker.compose.project")}}',
        '{{json (index .Config.Labels "com.docker.compose.service")}}',
        '{{json (index .Config.Labels "org.opencontainers.image.revision")}}',
        '{{json .State.Running}}',
        '{{json .NetworkSettings.Ports}}',
    ]
    fields = [json.loads(value) for value in
              command("docker", "inspect", "--format", "\n".join(keys), ids[0]).splitlines()]
    location, project, actual_service, revision, running, ports = fields
    if location != str(ROOT) or project != PROJECT or actual_service != service:
        raise RuntimeError("Container does not belong to this checkout: " + service)
    return ids[0], {"revision": revision, "running": running, "ports": ports}


def runtime_snapshot():
    # Called only within the existing app container, with its configured runtime role.
    import psycopg
    with psycopg.connect(connect_timeout=5, options="-c default_transaction_read_only=on") as c:
        database, role = c.execute("SELECT current_database(), current_user").fetchone()
        registry = c.execute("SELECT to_regclass('schema_migrations') IS NOT NULL").fetchone()[0]
        actual = [r[0] for r in c.execute("SELECT version FROM schema_migrations ORDER BY version")] if registry else []
        expected = sorted(int(p.name.split("_", 1)[0]) for p in (ROOT / "db").glob("*.sql"))
        restricted = False
        if registry and c.execute("SELECT to_regclass('staff') IS NOT NULL").fetchone()[0]:
            restricted = c.execute("""
                SELECT NOT (rolsuper OR rolcreatedb OR rolcreaterole OR rolbypassrls
                    OR has_schema_privilege(current_user, 'public', 'CREATE')
                    OR has_table_privilege(current_user, 'staff', 'INSERT')
                    OR has_table_privilege(current_user, 'staff', 'UPDATE')
                    OR has_table_privilege(current_user, 'staff', 'DELETE'))
                FROM pg_roles WHERE rolname=current_user
            """).fetchone()[0]
    opener = build_opener(ProxyHandler({}))
    try:
        with opener.open("http://127.0.0.1:8000/healthz", timeout=5) as response:
            health = response.status == 200 and json.load(response).get("ready") is True
    except (OSError, ValueError):
        health = False
    return {"database": database, "role": role, "restricted_role": restricted,
            "migrations": actual, "schema_ready": bool(expected) and registry
            and expected == actual == list(range(1, len(expected) + 1)),
            "health_ready": health, "staging_mode": os.getenv("PUBLIC_SITE") == "0",
            "live_flags_disabled": all(os.getenv(flag, "0") == "0" for flag in
            ("ENABLE_STRIPE_LIVE_CHECKOUT", "ENABLE_DIRECT_OFFERS", "ENABLE_BUNDLE_OFFERS"))}


def verify(expected):
    if not SHA.fullmatch(expected):
        raise RuntimeError("Expected revision must be a full lowercase Git SHA")
    app_id, app = container("app")
    _, database = container("db")
    # Avoid querying a foreign or stale application.
    if app["revision"] != expected:
        return {"expected_revision": expected, "image_revision": app["revision"],
                "ready": False, "failures": ["app_image_revision_mismatch"],
                "runtime_checked": False}
    runtime = json.loads(command("docker", "exec", app_id, "python",
                                 "/app/deployment_checks.py", "--runtime"))
    failures = evaluate(expected, app, database, runtime)
    return {"expected_revision": expected, "image_revision": app["revision"],
            "runtime_checked": True, "runtime": runtime,
            "app_loopback_only": "app_not_loopback_only" not in failures,
            "database_ports_private": "database_published_ports" not in failures,
            "failures": failures, "ready": not failures}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-revision")
    parser.add_argument("--runtime", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.runtime and args.expected_revision:
        parser.error("Choose one mode")
    try:
        if args.runtime:
            print(json.dumps(runtime_snapshot(), sort_keys=True))
            return 0
        report = verify(args.expected_revision or command("git", "rev-parse", "HEAD"))
        print(json.dumps(report, indent=2, sort_keys=True))
        return 0 if report["ready"] else 1
    except (RuntimeError, OSError, ValueError, subprocess.SubprocessError):
        # Do not echo provider error text, which can expose configuration.
        print(json.dumps({"ready": False, "failures": ["deployment_probe_failed"]}))
        return 1
    except Exception:
        print(json.dumps({"ready": False, "failures": ["runtime_probe_failed"]}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
