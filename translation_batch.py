"""Maintenance-only, atomic intake of returned product translation drafts."""
import csv
import io
import json
import re
import sys

from translation_coverage import language_codes, source_hash

FIELDS = ("product_id", "locale", "source_sha256", "draft_name", "draft_description")
MAX_ROWS = 20000
MAX_BYTES = 32 * 1024 * 1024


def parse(data, locales=None):
    """Strict UTF-8 CSV; never accept review/publish fields or arbitrary products."""
    if not isinstance(data, bytes) or not data or len(data) > MAX_BYTES:
        raise ValueError("Translation CSV is empty or exceeds 32 MiB")
    locales = set(language_codes() if locales is None else locales)
    try:
        reader = csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
        if tuple(next(reader, ())) != FIELDS:
            raise ValueError("Expected exactly the five translation intake columns")
        rows = []
        seen = set()
        for row_number, cells in enumerate(reader, 2):
            if len(rows) >= MAX_ROWS:
                raise ValueError("Translation CSV exceeds 20,000 rows")
            if len(cells) != len(FIELDS):
                raise ValueError(f"Invalid column count at record {row_number}")
            pid, locale, digest, name, description = cells
            if (not re.fullmatch(r"[1-9][0-9]{0,18}", pid)
                    or int(pid) > 9223372036854775807
                    or locale not in locales
                    or not re.fullmatch(r"[0-9a-f]{64}", digest)):
                raise ValueError(f"Invalid product identity, locale or source digest at record {row_number}")
            name, description = name.strip(), description.strip()
            if (not 1 <= len(name) <= 200 or not 1 <= len(description) <= 4000
                    or any((ord(ch) < 32 and ch not in "\n\t\r") or ord(ch) == 127
                           for ch in name + description)):
                raise ValueError(f"Invalid translated text at record {row_number}")
            key = (int(pid), locale)
            if key in seen:
                raise ValueError(f"Duplicate product/locale at record {row_number}")
            seen.add(key)
            rows.append((key[0], locale, digest, name, description, row_number))
        if not rows:
            raise ValueError("Translation CSV contains no draft records")
        return sorted(rows, key=lambda r: (r[0], r[1]))
    except (UnicodeDecodeError, csv.Error):
        raise ValueError("Invalid UTF-8 or CSV structure") from None


def import_drafts(connection, rows):
    """All checks and inserts share one transaction; callers must commit or roll back.

    Lock products before translations, consistently with staff review. Existing
    approved translations and differing drafts must never be overwritten.
    """
    inserted = unchanged = 0
    prior_pid = None
    for pid, locale, digest, name, description, number in rows:
        if pid != prior_pid:
            source = connection.execute("""
                SELECT name,coalesce(description,''),state FROM products
                 WHERE id=%s FOR UPDATE
            """, (pid,)).fetchone()
            prior_pid = pid
        if not source or source[2] not in ("draft", "approved"):
            raise ValueError(f"Unknown or ineligible product at record {number}")
        if source_hash(source[0], source[1]) != digest:
            raise ValueError(f"English source changed at record {number}; export a fresh worklist")
        existing = connection.execute("""
            SELECT name,description,approved_at FROM product_translations
             WHERE product_id=%s AND locale=%s FOR UPDATE
        """, (pid, locale)).fetchone()
        if existing:
            if existing[2] is not None:
                raise ValueError(f"Translation is already reviewed at record {number}")
            if existing[:2] != (name, description):
                raise ValueError(f"Different draft already exists at record {number}; use staff review")
            unchanged += 1
            continue
        result = connection.execute("""
            INSERT INTO product_translations(product_id,locale,name,description,reviewer,approved_at)
            VALUES(%s,%s,%s,%s,NULL,NULL)
            ON CONFLICT(product_id,locale) DO NOTHING
        """, (pid, locale, name, description))
        if result.rowcount != 1:
            raise ValueError(f"Concurrent translation edit at record {number}; retry after review")
        inserted += 1
    return {"records": len(rows), "new_drafts": inserted, "unchanged_drafts": unchanged,
            "approved": 0}


def main(apply=False):
    import psycopg
    try:
        rows = parse(sys.stdin.buffer.read(MAX_BYTES + 1))
        with psycopg.connect() as connection:
            result = import_drafts(connection, rows)
            if not apply:
                connection.rollback()
        print(json.dumps({"mode": "applied" if apply else "preview_rolled_back", **result}, sort_keys=True))
    except ValueError as error:
        raise SystemExit(str(error)) from None
    except psycopg.Error:
        raise SystemExit("Translation intake database operation failed; no partial batch committed") from None
