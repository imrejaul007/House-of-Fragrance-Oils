"""Read-only build source preflight, as the default unprivileged image user."""
from pathlib import Path
import os
import stat
import sys

ROOT = Path("/app")
REQUIRED = ("app.py", "manage.py", "translation_batch.py", "requirements.txt",
            "db", "templates", "static", "scripts")

def validate(root=ROOT):
    if os.geteuid() == 0:
        raise RuntimeError("Image source preflight must run as non-root")
    for name in REQUIRED:
        if not (root / name).exists():
            raise RuntimeError("Required source is missing: " + name)
    def denied(error):
        raise RuntimeError("Source directory cannot be traversed") from error
    for directory, dirs, files in os.walk(root, onerror=denied):
        for name in dirs:
            path = Path(directory) / name
            if not os.access(path, os.R_OK | os.X_OK):
                raise RuntimeError("Unreadable source directory: " + str(path.relative_to(root)))
        for name in files:
            path = Path(directory) / name
            if not os.access(path, os.R_OK):
                raise RuntimeError("Unreadable source file: " + str(path.relative_to(root)))
            if stat.S_ISREG(path.stat().st_mode):
                with path.open("rb") as handle:
                    handle.read(1)
    for name in ("app.py", "manage.py", "translation_batch.py"):
        path = root / name
        compile(path.read_bytes(), str(path), "exec")
    print("IMAGE_SOURCE_READABLE_NON_ROOT")

if __name__ == "__main__":
    try:
        validate()
    except (OSError, RuntimeError, SyntaxError) as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
