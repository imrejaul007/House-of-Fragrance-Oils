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
from pathlib import Path
import re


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
    "sds_reference", "ifra_reference", "allergen_reference", "coa_reference", "spec_reference",
    "source_reference", "reviewer",
)
REQUIRED_DOCUMENT_KINDS = ("SDS", "IFRA", "ALLERGEN", "COA", "SPEC")
SHA256 = re.compile(r"^[0-9a-f]{64}$")


def _safe_reference(value: str, label: str) -> str:
    value = (value or "").strip()
    if (not value.isprintable() or len(value) > 300 or
            value.casefold() in {"", "unknown", "pending", "n/a", "none", "tbd", "-"}):
        raise ValueError(f"{label} is required and must be <= 300 characters")
    return value


def validate_manifest(stream) -> list[dict[str, str]]:
    """Validate a staff-prepared evidence manifest without touching the DB.

    The parser is intentionally strict: it rejects missing columns, duplicate
    products, path traversal, malformed hashes and blank evidence references.
    It does not approve anything; the normal staff review endpoints still do
    that after the files have been checked.
    """
    reader = csv.DictReader(stream, strict=True)
    if tuple(reader.fieldnames or ()) != MANIFEST_FIELDS:
        raise ValueError("manifest columns must exactly match: " + ",".join(MANIFEST_FIELDS))
    rows: list[dict[str, str]] = []
    seen: set[str] = set()
    for number, raw in enumerate(reader, 2):
        if None in raw or any(v is None for v in raw.values()):
            raise ValueError(f"invalid manifest row width at row {number}")
        row = {key: (raw.get(key) or "").strip() for key in MANIFEST_FIELDS}
        slug = _safe_reference(row["product_slug"], "product_slug")
        if slug in seen:
            raise ValueError(f"duplicate product_slug at row {number}: {slug}")
        seen.add(slug)
        photo_path = _safe_reference(row["photo_path"], "photo_path")
        if (":" in photo_path or "\\" in photo_path or
                any(part in ("", ".", "..") for part in photo_path.split("/"))):
            raise ValueError(f"photo_path must be a relative approved-asset path at row {number}")
        if not SHA256.fullmatch(row["photo_sha256"]):
            raise ValueError(f"photo_sha256 must be lowercase SHA-256 at row {number}")
        for field in ("photo_alt", "sds_reference", "ifra_reference", "allergen_reference", "coa_reference", "spec_reference", "source_reference", "reviewer"):
            _safe_reference(row[field], field)
        rows.append(row)
    if not rows:
        raise ValueError("empty evidence manifest")
    return rows


def verify_photos(rows, directory):
    """Match each reference to a private file. Never approve or upload it."""
    from PIL import Image, UnidentifiedImageError
    root = Path(directory).resolve(strict=True)
    if not root.is_dir():
        raise ValueError("Expected a photo directory")
    for number, row in enumerate(rows, 2):
        path = root / row["photo_path"]
        try:
            resolved = path.resolve(strict=True)
            if resolved != path or not resolved.is_relative_to(root) or not resolved.is_file():
                raise ValueError(f"Invalid photo location at row {number}")
            with resolved.open("rb") as handle:
                if hashlib.file_digest(handle, "sha256").hexdigest() != row["photo_sha256"]:
                    raise ValueError(f"Photo digest mismatch at row {number}")
                handle.seek(0)
                with Image.open(handle) as image:
                    image.verify()
                handle.seek(0)
                with Image.open(handle) as image:
                    image.load()
        except (OSError, RuntimeError, UnidentifiedImageError, Image.DecompressionBombError) as exc:
            raise ValueError(f"Unreadable photo at row {number}") from exc


def blank_manifest(output) -> None:
    csv.writer(output, lineterminator="\n").writerow(MANIFEST_FIELDS)


def readiness(connection) -> dict:
    """Maintenance report. Never pool unrelated product evidence into a pass."""
    from money import EXPONENTS
    products = connection.execute("SELECT state,count(*) AS n FROM products GROUP BY state").fetchall()
    counts = {r["state"]+"_products": r["n"] for r in products}
    docs = dict.fromkeys(REQUIRED_DOCUMENT_KINDS, 0)
    locales = dict.fromkeys(LOCALES, 0)
    for name in ("eligible_products", "approved_active_packs", "approved_product_images",
                 "verified_documents", "approved_translations", "linked_products",
                 "complete_products"):
        counts[name] = 0
    # Filter before grouping. A draft's stock, another oil's COA, an expired
    # report or unreviewed translation cannot complete a different product.
    rows = connection.execute("""
        WITH packs AS (
          SELECT product_id,count(*) AS n FROM variants WHERE active
            AND available_qty>0 AND price_minor>0 AND currency::text=ANY(%s)
            AND btrim(sku)<>'' AND btrim(pack_label)<>'' GROUP BY product_id
        ), photos AS (
          SELECT i.product_id,count(*) AS n FROM product_images i
          WHERE i.approved_at IS NOT NULL AND btrim(i.alt_text)<>''
            AND octet_length(i.content)>0 AND encode(sha256(i.content),'hex')=i.sha256
            AND (SELECT count(DISTINCT s.width) FROM image_sizes s WHERE s.image_id=i.id AND s.width IN (96,320,640,1200) AND octet_length(s.content)>0)=4
          GROUP BY i.product_id
        ), papers AS (
          SELECT d.product_id,array_agg(d.kind) AS kinds FROM documents d
          WHERE d.verified_at IS NOT NULL AND octet_length(d.content)>0
            AND encode(sha256(d.content),'hex')=d.sha256
            AND (d.issued_on IS NULL OR d.issued_on<=current_date)
            AND (d.expires_on IS NULL OR d.expires_on>=current_date)
            AND (d.kind<>'COA' OR EXISTS (SELECT FROM batches b WHERE b.product_id=d.product_id
                 AND b.coa_document_id=d.id AND btrim(b.batch_code)<>''))
          GROUP BY d.product_id
        ), translations AS (
          SELECT product_id,array_agg(locale) AS languages FROM product_translations
          WHERE approved_at IS NOT NULL AND btrim(name)<>'' AND btrim(description)<>''
            AND nullif(btrim(reviewer),'') IS NOT NULL GROUP BY product_id
        ), linked AS (
          SELECT DISTINCT l.product_id FROM source_candidate_links l
          JOIN source_unit_basis b USING(reference,source_code)
          LEFT JOIN source_unit_confirmations u USING(reference,source_code)
          WHERE b.has_name AND (b.basis IN ('kg','volume') OR u.unit IS NOT NULL)
        )
        SELECT p.id, btrim(p.name)<>'' AND btrim(p.description)<>'' AS named,
          packs.n AS packs,photos.n AS photos,papers.kinds,translations.languages,
          linked.product_id IS NOT NULL AS linked
        FROM products p LEFT JOIN packs ON p.id=packs.product_id
        LEFT JOIN photos ON p.id=photos.product_id LEFT JOIN papers ON p.id=papers.product_id
        LEFT JOIN translations ON p.id=translations.product_id LEFT JOIN linked ON p.id=linked.product_id
        WHERE p.state='approved'
    """, (list(EXPONENTS),))
    for row in rows:
        kinds = row["kinds"] or []
        languages = set(row["languages"] or []) & set(locales)
        counts["approved_active_packs"] += row["packs"] or 0
        counts["approved_product_images"] += row["photos"] or 0
        counts["verified_documents"] += len(kinds)
        counts["approved_translations"] += len(languages)
        counts["linked_products"] += int(row["linked"])
        for code in languages:
            locales[code] += 1
        for kind in docs:
            docs[kind] += kinds.count(kind)
        if row["named"] and row["linked"] and row["packs"] and row["photos"] and set(docs)<=set(kinds):
            counts["eligible_products"] += 1
            if len(languages) == len(locales):
                counts["complete_products"] += 1
    return {
        "languages": len(LOCALES), "counts": counts,
        "verified_documents_by_kind": docs, "approved_translations_by_locale": locales,
        "publishable": 0 < counts["complete_products"] == counts.get("approved_products", 0),
        "note": "Structural review of approved source-linked oils only. Verify actual pack identity, stock and commercial approval separately.",
    }


def main(argv=None):
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("template")
    validate = sub.add_parser("manifest-validate")
    validate.add_argument("path", nargs="?", default="-")
    validate.add_argument("--photo-root", help="Check each local image and its SHA-256")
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
        if args.photo_root:
            verify_photos(rows, args.photo_root)
        print(json.dumps({"valid": True, "photos_checked": bool(args.photo_root), "rows": len(rows)}, sort_keys=True))
        return
    import psycopg
    from psycopg.rows import dict_row
    with psycopg.connect(row_factory=dict_row) as connection:
        connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        print(json.dumps(readiness(connection), ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
