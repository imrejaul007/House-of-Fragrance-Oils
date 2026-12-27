import csv
import io
import os
import unittest
import uuid
from unittest.mock import patch

from translation_batch import FIELDS, parse, import_drafts
from translation_coverage import source_hash

DIGEST = source_hash("Source", "English description")
LOCALES = ("ar", "fr", "ja", "de", "es", "it", "pt", "pl", "ru", "zh", "ha", "sw", "hi", "tr", "nl", "ko", "th", "vi", "id")


def encoded(rows, fields=FIELDS):
    out = io.StringIO(newline="")
    writer = csv.writer(out)
    writer.writerow(fields)
    writer.writerows(rows)
    return out.getvalue().encode("utf-8")


class TranslationBatchParser(unittest.TestCase):
    def test_unicode_multiline_and_full_751_by_19_capacity(self):
        data = encoded((pid, locale, DIGEST, "ترجمة", 'Description, "test"\nligne')
                       for pid in range(1, 752) for locale in LOCALES)
        rows = parse(b"\xef\xbb\xbf" + data, LOCALES)
        self.assertEqual(len(rows), 751 * 19)
        self.assertEqual(rows[0][:5], (1, "ar", DIGEST, "ترجمة", 'Description, "test"\nligne'))
        self.assertEqual(rows[-1][0], 751)

    def test_rejects_malformed_unsafe_or_ambiguous_rows(self):
        valid = (1, "fr", DIGEST, "Nom", "Description")
        bad = [b"", b"\xff", encoded([]), encoded([valid, valid]),
               encoded([valid], FIELDS + ("approved_at",)),
               encoded([(0, "fr", DIGEST, "Nom", "Description")]),
               encoded([(9223372036854775808, "fr", DIGEST, "Nom", "Description")]),
               encoded([(1, "en", DIGEST, "Nom", "Description")]),
               encoded([(1, "fr", "bad", "Nom", "Description")]),
               encoded([(1, "fr", DIGEST, " ", "Description")]),
               encoded([(1, "fr", DIGEST, "Nom", "x" * 4001)]),
               encoded([(1, "fr", DIGEST, "Nom", "bad\x00")]),
               encoded([(1, "fr", DIGEST, "Nom")])]
        for data in bad:
            with self.subTest(size=len(data)), self.assertRaises(ValueError):
                parse(data, LOCALES)
        with patch("translation_batch.MAX_ROWS", 1), self.assertRaises(ValueError):
            parse(encoded([valid, (2, *valid[1:])]), LOCALES)
        with patch("translation_batch.MAX_BYTES", 3), self.assertRaises(ValueError):
            parse(encoded([valid]), LOCALES)


@unittest.skipUnless(os.getenv("RUN_DB_TESTS") == "1" and os.getenv("PGDATABASE", "").endswith("_test"),
                     "requires isolated CI DB")
class TranslationBatchDatabase(unittest.TestCase):
    def setUp(self):
        import psycopg
        from manage import migrate
        migrate()
        self.c = psycopg.connect()
        self.addCleanup(self.c.close)
        self.addCleanup(self.c.rollback)
        collection = self.c.execute("SELECT id FROM collections LIMIT 1").fetchone()[0]
        self.pid = self.c.execute("""
            INSERT INTO products(slug,name,collection_id,description)
            VALUES(%s,%s,%s,%s) RETURNING id
        """, ("translation-batch-fixture-" + uuid.uuid4().hex, "Source", collection, "English description")).fetchone()[0]

    def rows(self, entries):
        return parse(encoded((self.pid, locale, digest, name, description)
                             for locale, digest, name, description in entries))

    def test_draft_import_replay_and_conflicts_are_atomic(self):
        rows = self.rows([("fr", DIGEST, "Nom", "Description"), ("ar", DIGEST, "اسم", "وصف")])
        with self.c.transaction(force_rollback=True):
            result = import_drafts(self.c, rows)
            self.assertEqual(result["new_drafts"], 2)
        self.assertEqual(self.c.execute("SELECT count(*) FROM product_translations WHERE product_id=%s", (self.pid,)).fetchone()[0], 0)
        self.assertEqual(import_drafts(self.c, rows)["new_drafts"], 2)
        self.assertEqual(import_drafts(self.c, rows)["unchanged_drafts"], 2)
        self.assertEqual(self.c.execute("SELECT count(*) FROM product_translations WHERE product_id=%s AND approved_at IS NOT NULL", (self.pid,)).fetchone()[0], 0)
        for conflict in [("fr", DIGEST, "Other", "Description"),
                         ("fr", "a" * 64, "Nom", "Description")]:
            with self.assertRaises(ValueError), self.c.transaction():
                import_drafts(self.c, self.rows([("de", DIGEST, "Name", "Beschreibung"), conflict]))
            self.assertFalse(self.c.execute("SELECT 1 FROM product_translations WHERE product_id=%s AND locale='de'", (self.pid,)).fetchone())
        self.c.execute("UPDATE product_translations SET approved_at=now(), reviewer='test reviewer' WHERE product_id=%s AND locale='fr'", (self.pid,))
        with self.assertRaises(ValueError), self.c.transaction():
            import_drafts(self.c, self.rows([("fr", DIGEST, "Nom", "Description")]))
        self.assertTrue(self.c.execute("SELECT approved_at FROM product_translations WHERE product_id=%s AND locale='fr'", (self.pid,)).fetchone()[0])

    def test_source_change_withdraws_review_preserves_text(self):
        import_drafts(self.c, self.rows([("fr", DIGEST, "Nom", "Description"), ("ar", DIGEST, "اسم", "وصف")]))
        self.c.execute("UPDATE product_translations SET approved_at=now(),reviewer='test reviewer' WHERE product_id=%s", (self.pid,))
        self.c.execute("UPDATE products SET name=name,description=description WHERE id=%s", (self.pid,))
        self.assertEqual(self.c.execute("SELECT count(*) FROM product_translations WHERE product_id=%s AND approved_at IS NOT NULL", (self.pid,)).fetchone()[0], 2)
        self.c.execute("UPDATE products SET description='Updated source' WHERE id=%s", (self.pid,))
        rows = self.c.execute("SELECT locale,name,description,reviewer,approved_at FROM product_translations WHERE product_id=%s ORDER BY locale", (self.pid,)).fetchall()
        self.assertEqual(rows, [("ar", "اسم", "وصف", None, None), ("fr", "Nom", "Description", None, None)])
        with self.assertRaises(ValueError), self.c.transaction():
            import_drafts(self.c, self.rows([("ja", DIGEST, "名称", "説明")]))
        updated = source_hash("Source", "Updated source")
        self.assertEqual(import_drafts(self.c, self.rows([("ja", updated, "名称", "説明")]))["new_drafts"], 1)
