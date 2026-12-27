import csv
import io

import pytest

from product_readiness import MANIFEST_FIELDS, validate_manifest


def manifest(**overrides):
    row = {
        "product_slug": "amber-01",
        "photo_path": "approved/amber-01.webp",
        "photo_sha256": "a" * 64,
        "photo_alt": "Amber fragrance oil bottle",
        "sds_reference": "sds-amber-rev1",
        "ifra_reference": "ifra-amber-rev1",
        "coa_reference": "coa-amber-batch1",
        "spec_reference": "tds-amber-rev1",
        "source_reference": "supplier-master-2026-12-08:row-1",
        "reviewer": "staff@example.test",
    }
    row.update(overrides)
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=MANIFEST_FIELDS, lineterminator="\n")
    writer.writeheader(); writer.writerow(row)
    return io.StringIO(out.getvalue())


def test_valid_manifest_is_strict_and_non_approving():
    rows = validate_manifest(manifest())
    assert len(rows) == 1
    assert rows[0]["product_slug"] == "amber-01"


@pytest.mark.parametrize("field,value", [("photo_sha256", "bad"), ("photo_path", "../outside.webp"), ("sds_reference", "")])
def test_manifest_rejects_unreviewable_asset_rows(field, value):
    with pytest.raises(ValueError):
        validate_manifest(manifest(**{field: value}))


def test_manifest_rejects_duplicate_products():
    first = manifest().getvalue().splitlines()
    second = manifest().getvalue().splitlines()[1]
    stream = io.StringIO("\n".join([first[0], first[1], second]) + "\n")
    with pytest.raises(ValueError, match="duplicate"):
        validate_manifest(stream)
