"""Validate the December snapshot offline or import its private identities only."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from source_intake import intake_set, parse, source_summary

ARCHIVE_SHA256 = "b5231856536ebc1540bb2034dffa32ef45cc3289207590e99c87bc4ac11c0497"
COUNTS = (1879, 2405, 1616, 1603, 2728, 3855)


def prepare(archive, directory):
    with Path(archive).open("rb") as stream:
        raw = stream.read(1024 * 1024)
    if hashlib.sha256(raw).hexdigest() != ARCHIVE_SHA256:
        raise ValueError("Archive does not match the reviewed December snapshot")
    sources = []
    with ZipFile(io.BytesIO(raw)) as bundle:
        index = list(csv.DictReader(io.StringIO(bundle.read("master-private-identity-index.csv").decode())))
        offset = 0
        for section, count in enumerate(COUNTS, 1):
            name = f"master-s{section:02d}-intake.csv"
            path = Path(directory) / name
            path.write_bytes(bundle.read(name))
            rows, _ = parse(path)
            if len(rows) != count:
                raise ValueError("Wrong section count")
            for number, (row, code, _) in enumerate(rows, 1):
                source = index[offset]
                expected = f"M261208-S{section:02d}-R{number:06d}"
                if (row, code, source["master_candidate_id"], source["source_row"]) != (
                    number, expected, expected, str(number)
                ):
                    raise ValueError("Inconsistent source index")
                offset += 1
            sources.append((f"master-261208-s{section:02d}", path, count))
        if len(index) != offset:
            raise ValueError("Unexpected index rows")
    return sources


def import_snapshot(db, sources, apply=False):
    with db.transaction():
        if not apply:
            db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        result = intake_set(db, sources, sum(COUNTS), apply)
        if apply:
            return source_summary(db, [s[0] for s in sources], sum(COUNTS))
        return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--preview", action="store_true")
    mode.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    with TemporaryDirectory() as directory:
        sources = prepare(args.archive, directory)
        if args.preview or args.apply:
            import psycopg
            with psycopg.connect() as connection:
                print(json.dumps(import_snapshot(connection, sources, args.apply)))
        else:
            print(json.dumps({"validated": sum(COUNTS), "sections": len(sources), "publications": 0}))
