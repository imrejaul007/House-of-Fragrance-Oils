import csv
import io

import unittest

from product_readiness import MANIFEST_FIELDS, validate_manifest


def manifest(**overrides):
    row = {
        "product_slug": "amber-01",
        "photo_path": "approved/amber-01.webp",
        "photo_sha256": "a" * 64,
        "photo_alt": "Amber fragrance oil bottle",
        "sds_reference": "sds-amber-rev1",
        "ifra_reference": "ifra-amber-rev1",
        "allergen_reference": "allergen-amber-rev1",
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


class ProductReadiness(unittest.TestCase):
    def test_valid_manifest_is_strict_and_non_approving(self):
        rows = validate_manifest(manifest())
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["product_slug"], "amber-01")


    def test_manifest_rejects_unreviewable_asset_rows(self):
        for field, value in (("photo_sha256", "bad"), ("photo_path", "../outside.webp"), ("sds_reference", "")):
            with self.subTest(field=field):
                with self.assertRaises(ValueError):
                    validate_manifest(manifest(**{field: value}))


    def test_manifest_rejects_duplicate_products(self):
        first = manifest().getvalue().splitlines()
        second = manifest().getvalue().splitlines()[1]
        stream = io.StringIO("\n".join([first[0], first[1], second]) + "\n")
        with self.assertRaisesRegex(ValueError, "duplicate"):
            validate_manifest(stream)

    def test_reject_placeholders_and_ambiguous_paths(self):
        for field, value in (("allergen_reference", "Pending"), ("reviewer", "-"),
                             ("photo_path", "C:/private/a.jpg"), ("photo_path", "a//b.jpg")):
            with self.subTest(field=field), self.assertRaises(ValueError):
                validate_manifest(manifest(**{field: value}))

    def test_private_photo_bytes_and_decode(self):
        from product_readiness import verify_photos
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from hashlib import sha256
        from PIL import Image
        with TemporaryDirectory() as root:
            photo = Path(root) / "sample.png"
            Image.new("RGB", (4, 4)).save(photo)
            def rows():
                return validate_manifest(manifest(photo_path=photo.name,
                    photo_sha256=sha256(photo.read_bytes()).hexdigest()))
            original = rows()
            verify_photos(original, root)
            photo.write_bytes(b"invalid image")
            with self.assertRaisesRegex(ValueError, "digest"):
                verify_photos(original, root)
            with self.assertRaisesRegex(ValueError, "Unreadable"):
                verify_photos(rows(), root)
            photo.unlink()
            with self.assertRaises(ValueError):
                verify_photos(original, root)
