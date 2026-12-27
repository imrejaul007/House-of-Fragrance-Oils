"""Auditable product, asset, document and locale readiness checks.

This module deliberately treats the private supplier intake as *not* being a
sellable product catalogue. A product becomes eligible only after the normal
staff review workflow has recorded its identity, active priced pack, approved
photo, current technical evidence and approved translations.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import re
from collections import Counter

try:
    from localization import LOCALES
except ModuleNotFoundError:
    # Keeps the offline manifest validator usable before application
    # dependencies are installed. The runtime report imports the authoritative
    # mapping when available; these are the same 19 supported locale codes.
    LOCALES = {code: () for code in (
        "fr", "de", "es", "it", "pt", "pl", "ar", "ru", "ja", "zh",
        "ha", "sw", "hi", "tr", "nl", "ko", "th", "vi", "id",
    )}

MANIFEST_FIELDS = (
    "product_slug", "photo_path", "photo_sha256", "photo_alt",
    "sds_reference", "ifra_reference", "coa_reference", "spec_reference",
    "source_reference", "reviewer",
)
REQUIRED_DOCUMENT_KINDS = ("SDS", "IFRA", "COA", "SPEC")
SHA256 = re.compile(r"^[0-9a-f]{64}$")


def _safe_reference(value: str, label: str) -> str:
    value = (value or "").strip()
    if not value or len(value) > 300 or "\x00" in value:
        raise ValueError(f"{label} is required and must be <= 300 characters")
    return value


def validate_manifest(stream) -> list[dict[str, str]]:
    """Validate a staff-prepared evidence manifest without touching the DB.

    The parser is intentionally strict: it rejects missing columns, duplicate
    products, path traversal, malformed hashes and blank evidence references.
    It does not approve anything; the normal staff review endpoints still do
    that after the files have been checked.
    """
    reader = csv.DictReader(stream)
    if tuple(reader.fieldnames or ()) != MANIFEST_FIELDS:
        raise ValueError("manifest columns must exactly match: " + ",".join(MANIFEST_FIELDS))
    rows: list[dict[str, str]] = []
    seen: set[str] = set()
    for number, raw in enumerate(reader, 2):
        row = {key: (raw.get(key) or "").strip() for key in MANIFEST_FIELDS}
        slug = _safe_reference(row["product_slug"], "product_slug")
        if slug in seen:
            raise ValueError(f"duplicate product_slug at row {number}: {slug}")
        seen.add(slug)
        photo_path = _safe_reference(row["photo_path"], "photo_path")
        if photo_path.startswith(("/", "\\")) or ".." in photo_path.replace("\\", "/").split("/"):
            raise ValueError(f"photo_path must be a relative approved-asset path at row {number}")
        if not SHA256.fullmatch(row["photo_sha256"]):
            raise ValueError(f"photo_sha256 must be lowercase SHA-256 at row {number}")
        for field in ("photo_alt", "sds_reference", "ifra_reference", "coa_reference", "spec_reference", "source_reference", "reviewer"):
            _safe_reference(row[field], field)
        rows.append(row)
    return rows


def blank_manifest(output) -> None:
    csv.writer(output, lineterminator="\n").writerow(MANIFEST_FIELDS)


def readiness(connection) -> dict:
    """Return aggregate readiness data using only approved/public-safe fields."""
    products = connection.execute("""
        SELECT state, count(*) AS total FROM products GROUP BY state ORDER BY state
    """).fetchall()
    counts = Counter()
    for row in products:
        counts[f"{row['state']}_products"] = int(row["total"])
    counts.update({
        "eligible_products": int(connection.execute("SELECT count(*) AS n FROM products WHERE state='approved'").fetchone()["n"]),
        "approved_active_packs": int(connection.execute("SELECT count(*) AS n FROM variants WHERE active AND available_qty>0 AND price_minor IS NOT NULL").fetchone()["n"]),
        "approved_product_images": int(connection.execute("SELECT count(*) AS n FROM product_images WHERE approved_at IS NOT NULL").fetchone()["n"]),
        "verified_documents": int(connection.execute("SELECT count(*) AS n FROM documents WHERE verified_at IS NOT NULL").fetchone()["n"]),
        "approved_translations": int(connection.execute("SELECT count(*) AS n FROM product_translations WHERE approved_at IS NOT NULL").fetchone()["n"]),
    })
    docs = {kind: int(connection.execute("SELECT count(*) AS n FROM documents WHERE kind=%s AND verified_at IS NOT NULL", (kind,)).fetchone()["n"])
            for kind in REQUIRED_DOCUMENT_KINDS}
    locale_rows = connection.execute("""
        SELECT l.locale, count(t.product_id) FILTER (WHERE t.approved_at IS NOT NULL) AS reviewed
        FROM unnest(%s::text[]) AS l(locale)
        LEFT JOIN product_translations t ON t.locale=l.locale
        GROUP BY l.locale ORDER BY l.locale
    """, (list(LOCALES),)).fetchall()
    locales = {row["locale"]: int(row["reviewed"]) for row in locale_rows}
    return {
        "languages": len(LOCALES),
        "counts": dict(counts),
        "verified_documents_by_kind": docs,
        "approved_translations_by_locale": locales,
        "publishable": bool(counts["eligible_products"] and counts["approved_active_packs"] and counts["approved_product_images"] and all(docs.values())),
        "note": "Private source rows are excluded from product readiness until an explicit reviewed source link exists.",
    }


def main(argv=None):
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("template")
    validate = sub.add_parser("manifest-validate")
    validate.add_argument("path", nargs="?", default="-")
    sub.add_parser("readiness")
    args = parser.parse_args(argv)
    if args.command == "template":
        blank_manifest(__import__("sys").stdout)
        return
    if args.command == "manifest-validate":
        source = __import__("sys").stdin if args.path == "-" else open(args.path, encoding="utf-8", newline="")
        try:
            rows = validate_manifest(source)
        finally:
            if source is not __import__("sys").stdin:
                source.close()
        print(json.dumps({"valid": True, "rows": len(rows)}, sort_keys=True))
        return
    import psycopg
    with psycopg.connect() as connection:
        connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        print(json.dumps(readiness(connection), ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
