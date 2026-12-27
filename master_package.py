"""Validate and import the exact private December 2026 House master package.

Does not include or publish any catalogue data. Reads a private ZIP from stdin.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import zipfile

from source_intake import MAX_BYTES, parse, intake_set, source_summary

PACKAGE_SHA256 = "b5231856536ebc1540bb2034dffa32ef45cc3289207590e99c87bc4ac11c0497"
MAX_PACKAGE = 1024 * 1024
SECTIONS = (1879, 2405, 1616, 1603, 2728, 3855)
EXPECTED = sum(SECTIONS)
EXTRA_NAMES = {"README.txt", "legacy-751-reconciliation.csv", "master-private-identity-index.csv", "summary.json"}

def unpack(raw, destination, *, expected_sha=PACKAGE_SHA256, counts=SECTIONS):
    if len(raw)>MAX_PACKAGE or hashlib.sha256(raw).hexdigest()!=expected_sha:
        raise ValueError("Package checksum or size differs from the reviewed private archive")
    names = [f"master-s{i:02d}-intake.csv" for i in range(1,len(counts)+1)]
    paths = []
    with zipfile.ZipFile(io.BytesIO(raw)) as package:
        archive_names = package.namelist()
        if len(archive_names)!=len(set(archive_names)) or set(archive_names)!=set(names)|EXTRA_NAMES:
            raise ValueError("Unexpected archive members")
        for i,(name,count) in enumerate(zip(names,counts),1):
            info=package.getinfo(name)
            if info.file_size>MAX_BYTES or info.is_dir() or info.flag_bits&1:
                raise ValueError("Unexpected intake CSV size or encoding")
            with package.open(info) as stream:
                data=stream.read(MAX_BYTES+1)
            if len(data)!=info.file_size or len(data)>MAX_BYTES:
                raise ValueError("Truncated or oversized intake CSV")
            # Only six CSVs are materialized, never source identity or crosswalk extras.
            path=destination/name
            with path.open("xb") as f:
                f.write(data)
            rows,_=parse(path)
            if len(rows)!=count or any(row[0]!=n for n,row in enumerate(rows,1)):
                raise ValueError("Snapshot row count or sequence differs")
            paths.append((f"master-20261208-s{i:02d}",str(path),count))
    return paths

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    mode=cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify",action="store_true",help="Verify the exact archive offline; no database connection")
    mode.add_argument("--check",action="store_true",help="Preview against live dedicated database, read-only")
    mode.add_argument("--apply",action="store_true",help="Import the exact set as private source candidates")
    args=cli.parse_args()
    # Input is bounded and never printed, persisted to Git, or sent to external services.
    raw=sys.stdin.buffer.read(MAX_PACKAGE+1)
    try:
        with tempfile.TemporaryDirectory(prefix="hfo-master-") as temporary:
            sources=unpack(raw,Path(temporary))
            if args.verify:
                print(json.dumps({"verified":True,"candidates":EXPECTED,"snapshots":len(sources),"publications":0}))
                return
            import psycopg
            with psycopg.connect() as connection:
                if args.check:
                    connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
                result=intake_set(connection,sources,EXPECTED,args.apply)
                if args.apply:
                    result["verification"]=source_summary(connection,[s[0] for s in sources],EXPECTED)
            print(json.dumps(result,sort_keys=True))
    except (OSError,ValueError,UnicodeError,zipfile.BadZipFile) as exc:
        # Source labels and private filenames are not emitted.
        raise SystemExit("Private master package refused; verify archive, snapshot counts and existing source references.") from None

if __name__=="__main__":
    main()
