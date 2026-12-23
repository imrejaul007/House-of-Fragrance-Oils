"""Candidate intake must never promote source labels to the public catalogue."""
import io
import os
import tempfile
import unittest
import uuid
from pathlib import Path

from source_intake import parse, intake, link, report, safe_cell


class SourceParsing(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "source.csv"

    def write(self, body):
        self.path.write_text(body, encoding="utf-8")
        return self.path

    def test_identity_digest_is_stable_under_row_reordering(self):
        header = "source_row,source_code,source_label\n"
        a = parse(self.write(header + '2,A002,"Cedar, citrus"\n1,A001,Example oil\n'))
        b = parse(self.write(header + '1,A001,Example oil\n2,A002,"Cedar, citrus"\n'))
        self.assertEqual(a, b)
        self.assertEqual(a[0], [(1,"A001","Example oil"), (2,"A002","Cedar, citrus")])

    def test_sensitive_or_ambiguous_columns_rejected(self):
        header = "source_row,source_code,source_label\n"
        for value in (
            "source_row,source_code,source_label,cost\n1,A001,Example,10\n",
            header + "1,A001,Example\n1,A002,Duplicate row\n",
            header + "1,A001,Example\n2,A001,Duplicate code\n",
            header + "1,A001,Example,unexpected\n",
            header + '1,A001,"Embedded\nnewline"\n',
            header + "0,A001,Invalid number\n",
            header + "1, BAD,Invalid code\n",
            header,
        ):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse(self.write(value))

    def test_report_spreadsheet_escape(self):
        self.assertEqual(safe_cell("=1+1"), "'=1+1")
        self.assertEqual(safe_cell("Oil"), "Oil")
        self.assertEqual(safe_cell(1), 1)


@unittest.skipUnless(os.getenv("RUN_DB_TESTS") == "1" and os.getenv("PGDATABASE","").endswith("_test"), "requires isolated CI DB")
class SourceDatabase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from manage import migrate
        migrate()

    def test_readonly_preview_apply_replay_conflict_and_review_link(self):
        import psycopg
        ref = "fixture-" + uuid.uuid4().hex
        slug = ref + "-product"
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "source.csv"
            path.write_text("source_row,source_code,source_label\n1,A001,Example source\n2,A002,Second source\n")
            with psycopg.connect() as c:
                c.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
                self.assertFalse(intake(c,ref,path)["applied"])
                self.assertIsNone(c.execute("SELECT 1 FROM source_intakes WHERE reference=%s",(ref,)).fetchone())
            with psycopg.connect() as c:
                self.assertTrue(intake(c,ref,path,True)["applied"])
                self.assertEqual(c.execute("SELECT count(*) FROM source_candidates WHERE reference=%s",(ref,)).fetchone()[0],2)
                self.assertTrue(intake(c,ref,path,True)["already_imported"])
                self.assertEqual(c.execute("SELECT count(*) FROM products WHERE slug=%s",(slug,)).fetchone()[0],0)
                out=io.StringIO()
                report(c,ref,out)
                self.assertEqual(out.getvalue().count("UNMAPPED"),2)
                path.write_text("source_row,source_code,source_label\n1,A001,Changed label\n")
                with self.assertRaisesRegex(ValueError,"different content"):
                    intake(c,ref,path,True)
                col=c.execute("SELECT id FROM collections LIMIT 1").fetchone()[0]
                pid=c.execute("INSERT INTO products(slug,name,collection_id) VALUES(%s,%s,%s) RETURNING id",(slug,"Fixture source link",col)).fetchone()[0]
                self.assertTrue(link(c,ref,"A001",slug,"fixture approval reference"))
                self.assertFalse(link(c,ref,"A001",slug,"fixture approval reference"))
                with self.assertRaisesRegex(ValueError,"already linked"):
                    link(c,ref,"A002",slug,"different candidate")
                with self.assertRaisesRegex(ValueError,"no implicit remapping"):
                    link(c,ref,"A001",slug,"changed review reference")
                out=io.StringIO()
                report(c,ref,out)
                for issue in ("Active pack","Approved photo","Current IFRA","Current COA","UNMAPPED"):
                    self.assertIn(issue,out.getvalue())
                self.assertEqual(c.execute("SELECT state FROM products WHERE id=%s",(pid,)).fetchone()[0],"draft")
                self.assertEqual(c.execute("SELECT count(*) FROM variants WHERE product_id=%s",(pid,)).fetchone()[0],0)
                self.assertEqual(c.execute("SELECT count(*) FROM documents WHERE product_id=%s",(pid,)).fetchone()[0],0)
