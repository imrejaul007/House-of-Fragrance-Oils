"""Private, maintenance-only inventory source intake. Never publishes products."""
import csv
import hashlib
import io
import json
import re
from pathlib import Path

FIELDS = ("source_row", "source_code", "source_label")
MAX_BYTES = 2 * 1024 * 1024
MAX_ROWS = 10_000
REFERENCE = re.compile(r"[a-z0-9][a-z0-9._-]{0,79}")
CODE = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,63}")


def checked_reference(reference):
    if not REFERENCE.fullmatch(reference):
        raise ValueError("Invalid source reference")
    return reference


def parse(path):
    """Exact three-column allowlist excludes purchase prices and unrelated source fields."""
    with Path(path).open("rb") as handle:
        raw = handle.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Source CSV exceeds 2 MiB")
    reader = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    if next(reader, None) != list(FIELDS):
        raise ValueError("Source CSV must have exactly source_row,source_code,source_label")
    rows, seen_rows, seen_codes = [], set(), set()
    for n, record in enumerate(reader, 2):
        if len(record) != 3 or len(rows) >= MAX_ROWS:
            raise ValueError(f"Invalid source CSV shape or size at record {n}")
        index, code, label = record
        if not re.fullmatch(r"[1-9][0-9]{0,6}", index) or int(index) > 1_000_000:
            raise ValueError(f"Invalid source row at record {n}")
        if not CODE.fullmatch(code) or not 1 <= len(label) <= 200 or label != label.strip() or any(ord(ch) < 32 or ord(ch) == 127 for ch in label):
            raise ValueError(f"Invalid candidate identity at record {n}")
        index = int(index)
        if index in seen_rows or code in seen_codes:
            raise ValueError(f"Duplicate source identity at record {n}")
        seen_rows.add(index)
        seen_codes.add(code)
        rows.append((index, code, label))
    if not rows:
        raise ValueError("Empty source CSV")
    rows.sort()
    digest = hashlib.sha256(json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()
    return rows, digest


def intake(connection, reference, path, apply=False):
    checked_reference(reference)
    rows, digest = parse(path)
    return intake_rows(connection, reference, rows, digest, apply)


def intake_rows(connection, reference, rows, digest, apply=False, *, locked=False):
    # Serialize source writes across maintenance workers. No catalogue mutations.
    if apply and not locked:
        connection.execute("SELECT pg_advisory_xact_lock(812764322)")
    previous = connection.execute(
        "SELECT sha256,row_count FROM source_intakes WHERE reference=%s", (reference,)
    ).fetchone()
    if previous:
        if previous != (digest, len(rows)):
            raise ValueError("Source reference already exists with different content; use a new reviewed reference")
        stored = connection.execute(
            "SELECT source_row,source_code,source_label FROM source_candidates WHERE reference=%s ORDER BY source_row",
            (reference,),
        ).fetchall()
        if stored != rows:
            raise ValueError("Stored source candidate content differs from the snapshot")
    elif apply:
        connection.execute(
            "INSERT INTO source_intakes(reference,sha256,row_count) VALUES(%s,%s,%s)",
            (reference, digest, len(rows)),
        )
        with connection.cursor() as cur:
            cur.executemany(
                "INSERT INTO source_candidates(reference,source_row,source_code,source_label) VALUES(%s,%s,%s,%s)",
                [(reference, *row) for row in rows],
            )
    return {"reference": reference, "candidates": len(rows), "sha256": digest,
            "already_imported": bool(previous), "applied": apply,
            "publications": 0}


def intake_set(connection, sources, expected, apply=False):
    """Validate and apply all selected snapshots in one transaction.

    A failed or interrupted set never leaves part of a newly imported master.
    Existing snapshots are immutable and replayed only if their digests match.
    """
    checked_references([entry[0] for entry in sources])
    if not 1 <= expected <= 100_000:
        raise ValueError("Expected total must be between 1 and 100000")
    prepared = []
    total = 0
    for n, (reference, filename, raw_count) in enumerate(sources, 1):
        if not re.fullmatch(r"[1-9][0-9]{0,4}", str(raw_count)) or int(raw_count) > MAX_ROWS:
            raise ValueError(f"Invalid expected row count for snapshot {n}")
        rows, digest = parse(filename)
        if len(rows) != int(raw_count):
            raise ValueError(f"Unexpected source candidate count for snapshot {n}")
        total += len(rows)
        if total > expected:
            raise ValueError("Selected source count exceeds the expected total")
        prepared.append((reference, rows, digest))
    if total != expected:
        raise ValueError("Selected source count differs from the expected total")
    with connection.transaction():
        if apply:
            connection.execute("SELECT pg_advisory_xact_lock(812764322)")
        results = [intake_rows(connection, reference, rows, digest, apply, locked=apply)
                   for reference, rows, digest in prepared]
    return {"snapshot_entries": total, "snapshots": results,
            "applied": apply, "publications": 0}


def checked_link(reference, code, product_slug, review_reference):
    checked_reference(reference)
    if not CODE.fullmatch(code) or not 1 <= len(review_reference) <= 200 or review_reference != review_reference.strip() or any(ord(ch) < 32 or ord(ch) == 127 for ch in review_reference):
        raise ValueError("Exact source code and private review reference are required")
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", product_slug) or len(product_slug) > 120:
        raise ValueError("Invalid exact House product slug")


def link(connection, reference, code, product_slug, review_reference, apply=True, *, locked=False):
    checked_link(reference, code, product_slug, review_reference)
    if apply and not locked:
        connection.execute("SELECT pg_advisory_xact_lock(812764322)")
    candidate = connection.execute("SELECT 1 FROM source_candidates WHERE reference=%s AND source_code=%s", (reference, code)).fetchone()
    if not candidate:
        raise ValueError("Unknown source candidate")
    product = connection.execute("SELECT id FROM products WHERE slug=%s AND state IN ('draft','approved')" + (" FOR SHARE" if apply else ""), (product_slug,)).fetchone()
    if not product:
        raise ValueError("Unknown or archived catalogue product")
    existing = connection.execute(
        "SELECT product_id,review_reference FROM source_candidate_links WHERE reference=%s AND source_code=%s",
        (reference, code),
    ).fetchone()
    if existing:
        if existing != (product[0], review_reference):
            raise ValueError("Candidate already linked; no implicit remapping")
        return False
    if connection.execute("SELECT 1 FROM source_candidate_links WHERE reference=%s AND product_id=%s", (reference, product[0])).fetchone():
        raise ValueError("Product already linked in this source snapshot")
    if apply:
        connection.execute(
            "INSERT INTO source_candidate_links(reference,source_code,product_id,review_reference) VALUES(%s,%s,%s,%s)",
            (reference, code, product[0], review_reference),
        )
    return True


REPORT_SQL = """
SELECT sc.source_row,sc.source_code,sc.source_label,coalesce(p.slug,''),coalesce(p.state,'unmapped'),
    CASE WHEN p.id IS NULL THEN 'UNMAPPED' ELSE
        array_to_string(array_remove(ARRAY[
          CASE WHEN p.state='archived' THEN 'Archived product' END,
          CASE WHEN NOT EXISTS(SELECT 1 FROM variants v WHERE v.product_id=p.id AND v.active) THEN 'Active pack' END,
          CASE WHEN NOT EXISTS(SELECT 1 FROM variants v WHERE v.product_id=p.id AND v.active AND v.available_qty>0) THEN 'Recorded stock' END,
          CASE WHEN EXISTS(SELECT 1 FROM variants v WHERE v.product_id=p.id AND v.active AND (v.price_minor IS NULL OR v.currency IS NULL)) OR NOT EXISTS(SELECT 1 FROM variants v WHERE v.product_id=p.id AND v.active AND v.price_minor IS NOT NULL AND v.currency IS NOT NULL) THEN 'Pack pricing' END,
          CASE WHEN NOT EXISTS(SELECT 1 FROM product_images i WHERE i.product_id=p.id AND i.approved_at IS NOT NULL AND nullif(btrim(i.alt_text),'') IS NOT NULL) THEN 'Approved photo' END,
          CASE WHEN EXISTS(SELECT 1 FROM product_images i WHERE i.product_id=p.id AND i.approved_at IS NOT NULL AND (SELECT count(*) FROM image_sizes s WHERE s.image_id=i.id AND s.width IN (96,320,640,1200))<4) THEN 'Photo sizes' END
        ],NULL) || ARRAY(SELECT 'Current '||k FROM unnest(ARRAY['SDS','IFRA','ALLERGEN','SPEC','COA']) AS kinds(k)
          WHERE NOT EXISTS(SELECT 1 FROM documents d WHERE d.product_id=p.id AND d.kind=k AND d.verified_at IS NOT NULL
            AND d.content IS NOT NULL AND (d.issued_on IS NULL OR d.issued_on<=current_date)
            AND (d.expires_on IS NULL OR d.expires_on>=current_date)
            AND NOT EXISTS(SELECT 1 FROM document_supersessions s WHERE s.old_document_id=d.id))), ' | ')
    END
FROM source_candidates sc
LEFT JOIN source_candidate_links l ON l.reference=sc.reference AND l.source_code=sc.source_code
LEFT JOIN products p ON p.id=l.product_id
WHERE sc.reference=%s ORDER BY sc.source_row
"""


def safe_cell(value):
    # Mitigate formula interpretation in spreadsheet software.
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def report(connection, reference, output):
    checked_reference(reference)
    if not connection.execute("SELECT 1 FROM source_intakes WHERE reference=%s", (reference,)).fetchone():
        raise ValueError("Unknown source reference")
    writer = csv.writer(output, quoting=csv.QUOTE_ALL)
    writer.writerow((*FIELDS, "product_slug", "product_state", "evidence_gaps"))
    for row in connection.execute(REPORT_SQL, (reference,)):
        writer.writerow(safe_cell(value) for value in row)



LINK_FIELDS = ("reference", "source_code", "product_slug", "review_reference")


def parse_links(path):
    """Reviewed mappings only; no automatic matching or confidential pricing fields."""
    with Path(path).open("rb") as handle:
        raw = handle.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Link CSV exceeds 2 MiB")
    reader = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    if next(reader, None) != list(LINK_FIELDS):
        raise ValueError("Link CSV must have exactly reference,source_code,product_slug,review_reference")
    rows, seen_codes, seen_products = [], set(), set()
    for n, record in enumerate(reader, 2):
        if len(record) != 4 or len(rows) >= MAX_ROWS:
            raise ValueError(f"Invalid link CSV shape or size at record {n}")
        reference, code, slug, review_reference = record
        try:
            checked_link(*record)
        except ValueError as exc:
            raise ValueError(f"Link record {n}: {exc}") from None
        if (reference, code) in seen_codes or (reference, slug) in seen_products:
            raise ValueError(f"Duplicate source or product identity in snapshot at record {n}")
        seen_codes.add((reference, code))
        seen_products.add((reference, slug))
        rows.append(tuple(record))
    if not rows:
        raise ValueError("Empty reviewed link CSV")
    return rows


def link_batch(connection, path, apply=False):
    """Validate all links, then persist atomically only by explicit request."""
    rows = parse_links(path)
    new = 0
    # A savepoint keeps callers from accidentally committing part of a batch
    # even if they catch a validation error in an outer transaction.
    with connection.transaction():
        if apply:
            connection.execute("SELECT pg_advisory_xact_lock(812764322)")
        for n, row in enumerate(rows, 2):
            try:
                new += bool(link(connection, *row, apply=apply, locked=apply))
            except ValueError as exc:
                raise ValueError(f"Link record {n}: {exc}") from None
    return {"rows": len(rows), "new_links": new, "unchanged_links": len(rows)-new,
            "applied": apply, "publications": 0}


def checked_references(references):
    if not 1 <= len(references) <= 100 or len(set(references)) != len(references):
        raise ValueError("Select 1 to 100 distinct source references")
    return [checked_reference(ref) for ref in references]


def source_summary(connection, references, expected=None):
    """Count outstanding evidence by selected snapshot, without exposing labels."""
    snapshots = []
    for reference in checked_references(references):
        stored = connection.execute(
            "SELECT sha256,row_count FROM source_intakes WHERE reference=%s", (reference,)
        ).fetchone()
        if not stored:
            raise ValueError("Unknown source reference")
        rows = list(connection.execute(REPORT_SQL, (reference,)))
        digest = hashlib.sha256(json.dumps([r[:3] for r in rows], ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()
        if stored != (digest, len(rows)):
            raise ValueError("Stored source candidate content differs from the snapshot")
        states = {state: 0 for state in ("unmapped", "draft", "approved", "archived")}
        gaps = {}
        no_recorded_gaps = 0
        for row in rows:
            states[row[4]] += 1
            if row[4] == "unmapped":
                continue
            if not row[5]:
                no_recorded_gaps += 1
                continue
            for gap in row[5].split(" | "):
                gaps[gap] = gaps.get(gap, 0) + 1
        snapshots.append({
            "reference": reference, "candidates": len(rows),
            "mapped": len(rows)-states["unmapped"], "states": states,
            "linked_without_recorded_gaps": no_recorded_gaps,
            "linked_evidence_gaps": gaps,
        })
    total = sum(s["candidates"] for s in snapshots)
    if expected is not None and total != expected:
        raise ValueError("Selected source candidate count differs from the expected count")
    return {"snapshot_entries": total, "mapped": sum(s["mapped"] for s in snapshots),
            "unmapped": sum(s["states"]["unmapped"] for s in snapshots),
            "snapshots": snapshots, "publications": 0,
            "note": "Snapshot entries are not unique physical products or publication approvals."}


def link_template(connection, references, output):
    """Export unmapped source codes with blank House identity and review reference."""
    references = checked_references(references)
    # Validate every reference before producing any CSV.
    for reference in references:
        if not connection.execute("SELECT 1 FROM source_intakes WHERE reference=%s", (reference,)).fetchone():
            raise ValueError("Unknown source reference")
    writer = csv.writer(output, quoting=csv.QUOTE_ALL)
    writer.writerow(LINK_FIELDS)
    for reference in references:
        for (code,) in connection.execute("""
            SELECT sc.source_code FROM source_candidates sc
            LEFT JOIN source_candidate_links l ON l.reference=sc.reference AND l.source_code=sc.source_code
            WHERE sc.reference=%s AND l.source_code IS NULL ORDER BY sc.source_row
        """, (reference,)):
            writer.writerow((reference, code, "", ""))


def main(args):
    import psycopg
    import sys
    try:
        with psycopg.connect() as connection:
            if args.command == "source-intake":
                if not args.apply:
                    connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
                result = intake(connection, args.reference, args.filename, args.apply)
            elif args.command == "source-intake-set":
                if not args.apply:
                    connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
                result = intake_set(connection, args.source, args.expect_candidates, args.apply)
            elif args.command == "source-link":
                result = {"linked": link(connection, args.reference, args.source_code, args.product_slug, args.review_reference), "publications": 0}
            elif args.command == "source-link-batch":
                if not args.apply:
                    connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
                result = link_batch(connection, args.filename, args.apply)
            elif args.command == "source-summary":
                connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
                result = source_summary(connection, args.references, args.expect_candidates)
            elif args.command == "source-link-template":
                connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
                link_template(connection, args.references, sys.stdout)
                result = None
            else:
                connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
                report(connection, args.reference, sys.stdout)
                result = None
        if result is not None:
            print(json.dumps(result, sort_keys=True))
    except (ValueError, OSError, csv.Error, UnicodeError) as exc:
        # Do not leak original source rows or filenames through command diagnostics.
        if isinstance(exc, (OSError, UnicodeError)):
            raise SystemExit("Unable to read UTF-8 source CSV") from None
        raise SystemExit(str(exc)) from None
