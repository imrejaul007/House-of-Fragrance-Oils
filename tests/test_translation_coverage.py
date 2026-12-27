"""A full 19-language review queue never counts private source identity as a product."""
import csv
import io
import os
import unittest
import uuid
from unittest.mock import patch
from translation_coverage import coverage, worklist, source_hash


class TranslationHash(unittest.TestCase):
    def test_source_fingerprint_changes_on_content_change(self):
        self.assertEqual(source_hash("Example","Original"),source_hash("Example","Original"))
        self.assertNotEqual(source_hash("Example","Original"),source_hash("Example","Edited"))

    def test_worklist_rejects_invalid_filters_without_query(self):
        with patch("translation_coverage.language_codes",return_value=("fr",)):
            for args in (("xx","approved",0,100),("fr","archived",0,100),("fr","approved",-1,100),("fr","approved",0,10001)):
                with self.assertRaises(ValueError):
                    worklist(None,args[0],io.StringIO(),*args[1:])


@unittest.skipUnless(os.getenv("RUN_DB_TESTS")=="1" and os.getenv("PGDATABASE","").endswith("_test"),"requires isolated CI DB")
class TranslationCoverageDatabase(unittest.TestCase):
    def test_language_counts_and_missing_worklist(self):
        import psycopg
        from manage import migrate
        migrate()
        slug="translation-fixture-"+uuid.uuid4().hex
        with psycopg.connect() as c:
            before=coverage(c)
            self.assertEqual(before["languages"],19)
            self.assertEqual(len(before["coverage"]),38)
            col=c.execute("SELECT id FROM collections LIMIT 1").fetchone()[0]
            pid=c.execute("INSERT INTO products(slug,name,collection_id,description) VALUES(%s,%s,%s,%s) RETURNING id",(slug,"Example name",col,"Example original description")).fetchone()[0]
            result=coverage(c)
            previous={(r["locale"],r["product_state"]):r for r in before["coverage"]}
            for r in result["coverage"]:
                self.assertEqual(r["eligible"],r["missing"]+r["draft"]+r["reviewed"])
                old=previous[(r["locale"],r["product_state"])]
                if r["product_state"]=="draft":
                    self.assertEqual(r["missing"],old["missing"]+1)
                else:
                    self.assertEqual(r,old)
            out=io.StringIO()
            worklist(c,"fr",out,"draft",after_id=pid-1,limit=1)
            rows=list(csv.DictReader(io.StringIO(out.getvalue())))
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]["product_slug"],slug)
            self.assertEqual(rows[0]["translation_status"],"missing")
            self.assertEqual(rows[0]["source_sha256"],source_hash("Example name","Example original description"))
            self.assertEqual(rows[0]["review_reference"],"")
            self.assertEqual(c.execute("SELECT count(*) FROM product_translations WHERE product_id=%s",(pid,)).fetchone()[0],0)
