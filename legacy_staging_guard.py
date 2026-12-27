"""One-time adoption guard for the observed pre-release-mode House staging build.

Only the explicitly audited legacy revision is supported. No service is changed.
"""
import json
import re
import subprocess
import sys

LEGACY = "c698cf919de528ef173ea8b9d0b29fa7424cf77b"
COMMERCE = {"ENABLE_STRIPE_LIVE_CHECKOUT", "ENABLE_DIRECT_OFFERS", "ENABLE_BUNDLE_OFFERS"}
LIVE_SECRETS = {"STRIPE_LIVE_KEY", "STRIPE_LIVE_WEBHOOK_SECRET"}
FOLDERS = {"content", "db", "static", "templates"}

def check_metadata(container, root):
    config = container["Config"]
    env = {}
    for value in config["Env"]:
        key, sep, data = value.partition("=")
        if not sep or key in env:
            raise ValueError("Malformed or duplicate environment")
        env[key] = data
    if "PUBLIC_SITE" in env:
        raise ValueError("Legacy release mode must be absent, not explicitly public or private")
    if any(env.get(k, "0") != "0" for k in COMMERCE) or any(env.get(k) for k in LIVE_SECRETS):
        raise ValueError("Live commerce present")
    labels = config["Labels"]
    if (labels.get("com.docker.compose.project") != "house-fragrance-oils"
            or labels.get("com.docker.compose.service") != "app"
            or labels.get("com.docker.compose.project.working_dir") != root
            or labels.get("org.opencontainers.image.revision")):
        raise ValueError("Unexpected legacy project or revision label")
    if not container["State"]["Running"] or container["Mounts"]:
        raise ValueError("Expected a running image without mounts")
    ports = container["NetworkSettings"]["Ports"]
    if set(ports) != {"8000/tcp"} or not ports["8000/tcp"] or any(
            x["HostIp"] != "127.0.0.1" for x in ports["8000/tcp"]):
        raise ValueError("Expected loopback-only application binding")

def legacy_files(tree):
    result = {}
    for record in tree.split(b"\x00"):
        if not record:
            continue
        header, name = record.split(b"\t", 1)
        mode, kind, digest = header.decode().split()
        path = name.decode()
        if ((not "/" in path and path.endswith(".py")) or path.split("/")[0] in FOLDERS):
            if kind != "blob" or mode not in {"100644", "100755"} or not re.fullmatch(r"[a-zA-Z0-9_./-]+", path):
                raise ValueError("Unexpected tracked legacy source")
            result[path] = digest
    if not {"app.py", "payments.py", "publishing.py"} <= result.keys():
        raise ValueError("Legacy source tree incomplete")
    return result

PROBE = r"""
import hashlib,json,pathlib,stat,sys,urllib.request
expected=json.load(sys.stdin)
actual={}
for name in expected:
    file=pathlib.Path('/app')/name
    if not file.is_file() or file.is_symlink() or file.resolve()!=file:
        raise SystemExit('Legacy source mismatch')
    data=file.read_bytes()
    actual[name]=hashlib.sha1(b'blob '+str(len(data)).encode()+b'\x00'+data).hexdigest()
if actual!=expected:
    raise SystemExit('Legacy source mismatch')
for path in ('/','/healthz','/robots.txt'):
    with urllib.request.urlopen('http://127.0.0.1:8000'+path,timeout=5) as r:
        if r.status!=200 or not {'noindex','nofollow'} <= {v.strip().lower() for v in r.headers.get('X-Robots-Tag','').split(',')}:
            raise SystemExit('Legacy staging response mismatch')
        if path=='/healthz' and json.load(r).get('ready') is not True:
            raise SystemExit('Legacy app not ready')
        if path=='/robots.txt' and 'Disallow: /' not in r.read(4096).decode().splitlines():
            raise SystemExit('Legacy robots mismatch')
print('LEGACY_PRIVATE_VERIFIED')
"""

def verify(container_id, root):
    if not re.fullmatch(r"[a-f0-9]{12,64}", container_id):
        raise ValueError("Invalid container ID")
    def cmd(*args, **kw):
        return subprocess.check_output(args, timeout=30, stderr=subprocess.DEVNULL, **kw)
    inspect = json.loads(cmd("docker", "inspect", container_id))[0]
    check_metadata(inspect, root)
    cmd("git", "merge-base", "--is-ancestor", LEGACY, "HEAD")
    expected = legacy_files(cmd("git", "ls-tree", "-r", "-z", LEGACY))
    output = cmd("docker", "exec", "-i", container_id, "python", "-c", PROBE,
                 input=json.dumps(expected).encode())
    if output.strip() != b"LEGACY_PRIVATE_VERIFIED":
        raise ValueError("Legacy runtime probe failed")

if __name__ == "__main__":
    try:
        if len(sys.argv)!=3:
            raise ValueError("Expected container ID and checkout path")
        verify(sys.argv[1], sys.argv[2])
    except (ValueError, KeyError, TypeError, IndexError, OSError, subprocess.SubprocessError):
        sys.exit("Legacy private staging adoption refused; review exact source, ports, and staging behavior.")
    print("LEGACY_PRIVATE_VERIFIED")
