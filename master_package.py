"""Validate and import the exact private December 2026 House master package.

Does not include or publish any catalogue data. Reads a private ZIP from stdin.
"""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import zipfile

from source_intake import MAX_BYTES, parse, intake_set, source_summary
from master_snapshot import resolve_snapshots
import source_units

PACKAGE_SHA256 = "b5231856536ebc1540bb2034dffa32ef45cc3289207590e99c87bc4ac11c0497"
MAX_PACKAGE = 1024 * 1024
SECTIONS = (1879, 2405, 1616, 1603, 2728, 3855)
EXPECTED = sum(SECTIONS)
EXTRA_NAMES = {"README.txt", "legacy-751-reconciliation.csv", "master-private-identity-index.csv", "summary.json"}
LEGACY_FIELDS = ("legacy_snapshot", "legacy_source_row", "legacy_source_code", "legacy_source_label",
    "review_status", "code_candidates", "name_candidates", "shared_candidates", "candidate_ids_by_code",
    "candidate_ids_by_name", "reviewed_house_slug", "review_reference", "approved_pack_grade_stock_price",
    "photo_evidence_reference", "technical_evidence_reference")
LEGACY_STATUSES = ("NAME_ONLY_REVIEW", "NO_EXACT_MATCH", "AMBIGUOUS_NAME_REVIEW")
LEGACY_EVIDENCE = ("reviewed_house_slug", "review_reference", "approved_pack_grade_stock_price",
    "photo_evidence_reference", "technical_evidence_reference")

def legacy_review_summary(raw, *, expected_sha=PACKAGE_SHA256, expected_count=751):
    """Read only aggregate evidence gaps from the immutable legacy crosswalk."""
    if len(raw)>MAX_PACKAGE or hashlib.sha256(raw).hexdigest()!=expected_sha:
        raise ValueError("Package checksum or size differs")
    with zipfile.ZipFile(io.BytesIO(raw)) as package:
        name="legacy-751-reconciliation.csv"
        if package.namelist().count(name)!=1:
            raise ValueError("Missing or ambiguous legacy crosswalk")
        info=package.getinfo(name)
        if info.file_size>MAX_BYTES or info.is_dir() or info.flag_bits&1:
            raise ValueError("Unexpected crosswalk size or encoding")
        with package.open(info) as stream:
            data=stream.read(MAX_BYTES+1)
        if len(data)!=info.file_size or len(data)>MAX_BYTES:
            raise ValueError("Truncated or oversized crosswalk")
    reader=csv.DictReader(io.StringIO(data.decode("utf-8-sig"),newline=""),strict=True)
    if tuple(reader.fieldnames or ())!=LEGACY_FIELDS:
        raise ValueError("Unexpected legacy crosswalk schema")
    statuses=dict.fromkeys(LEGACY_STATUSES,0)
    missing=dict.fromkeys(LEGACY_EVIDENCE,0)
    keys=set()
    for row in reader:
        if None in row or any(v is None for v in row.values()):
            raise ValueError("Malformed legacy crosswalk row")
        key=tuple(row[field].strip() for field in LEGACY_FIELDS[:3])
        if not all(key) or key in keys or row["review_status"] not in statuses:
            raise ValueError("Unexpected legacy identity or review state")
        keys.add(key)
        statuses[row["review_status"]]+=1
        for field in missing:
            missing[field]+=not bool(row[field].strip())
    if len(keys)!=expected_count:
        raise ValueError("Legacy crosswalk count differs")
    return {"legacy_candidates":len(keys),"review_status_counts":statuses,
        "missing_evidence_counts":missing,"publications":0,
        "note":"Immutable crosswalk evidence counts, not live product approvals or verified stock."}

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
    mode.add_argument("--review-summary",action="store_true",help="Report aggregate legacy crosswalk review gaps offline")
    mode.add_argument("--check",action="store_true",help="Preview against live dedicated database, read-only")
    mode.add_argument("--apply",action="store_true",help="Import the exact set as private source candidates")
    args=cli.parse_args()
    # Input is bounded and never printed, persisted to Git, or sent to external services.
    raw=sys.stdin.buffer.read(MAX_PACKAGE+1)
    try:
        if args.review_summary:
            print(json.dumps(legacy_review_summary(raw),sort_keys=True))
            return
        with tempfile.TemporaryDirectory(prefix="hfo-master-") as temporary:
            sources=unpack(raw,Path(temporary))
            if args.verify:
                print(json.dumps({"verified":True,"candidates":EXPECTED,"snapshots":len(sources),"publications":0}))
                return
            import psycopg
            with psycopg.connect() as connection:
                if args.check:
                    connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
                else:
                    connection.execute("SELECT pg_advisory_xact_lock(812764322)")
                sources=resolve_snapshots(connection,sources)
                rows=source_units.index_rows(raw,sources)
                result=intake_set(connection,sources,EXPECTED,args.apply)
                result["basis"]=source_units.reconcile(connection,rows,args.apply)
                if args.apply:
                    result["verification"]=source_summary(connection,[s[0] for s in sources],EXPECTED)
            print(json.dumps(result,sort_keys=True))
    except (OSError,ValueError,UnicodeError,csv.Error,zipfile.BadZipFile) as exc:
        # Source labels and private filenames are not emitted.
        raise SystemExit("Private master package refused; verify archive, snapshot counts and existing source references.") from None

if __name__=="__main__":
    main()

