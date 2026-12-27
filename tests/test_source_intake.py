"""Candidate intake must never promote source labels to the public catalogue."""
import io
import os
import tempfile
import unittest
import uuid
from pathlib import Path

from source_intake import (parse, intake, link, report, safe_cell, parse_links,
                           link_batch, source_summary, link_template, intake_set)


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



    def test_review_batch_rejects_unreviewed_duplicate_and_sensitive_fields(self):
        header = "reference,source_code,product_slug,review_reference\n"
        for value in (
            header + "snapshot,A01,,\n",
            header + "snapshot,A01,example,review\nsnapshot,A01,other,review\n",
            header + "snapshot,A01,example,review\nsnapshot,A02,example,review\n",
            header + "snapshot,A01,UPPERCASE,review\n",
            header + "snapshot,A01,example,\n",
            "reference,source_code,product_slug,review_reference,price\nsnapshot,A01,example,review,10\n",
        ):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_links(self.write(value))
        self.assertEqual(parse_links(self.write(header +
            "snapshot,A01,example,review\nsecond,A01,example,second review\n")),
            [("snapshot","A01","example","review"), ("second","A01","example","second review")])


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


    def test_751_candidate_reconciliation_and_atomic_review_batch(self):
        import csv
        import psycopg
        ref = "batch-" + uuid.uuid4().hex
        refs = [ref+"-oils",ref+"-specialty"]
        slugs = [ref+"-product-one",ref+"-product-two"]
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "source.csv"
            links = Path(root) / "links.csv"
            header = "reference,source_code,product_slug,review_reference\n"
            with psycopg.connect() as c:
                for index, count in enumerate((700,51)):
                    with path.open("w", newline="") as handle:
                        w = csv.writer(handle)
                        w.writerow(("source_row","source_code","source_label"))
                        w.writerows((n, f"X{n:04d}", f"Fixture source {n}") for n in range(1,count+1))
                    intake(c,refs[index],path,True)
                col = c.execute("SELECT id FROM collections LIMIT 1").fetchone()[0]
                for slug in slugs:
                    c.execute("INSERT INTO products(slug,name,collection_id) VALUES(%s,%s,%s)",(slug,"Fixture House product",col))
                summary=source_summary(c,refs,751)
                self.assertEqual((summary["snapshot_entries"],summary["mapped"],summary["unmapped"]),(751,0,751))
                self.assertEqual([s["candidates"] for s in summary["snapshots"]],[700,51])
                with self.assertRaisesRegex(ValueError,"expected count"):
                    source_summary(c,refs,750)
                with self.assertRaisesRegex(ValueError,"distinct"):
                    source_summary(c,[refs[0],refs[0]])
                template=io.StringIO()
                link_template(c,refs,template)
                records=list(csv.DictReader(io.StringIO(template.getvalue())))
                self.assertEqual(len(records),751)
                self.assertTrue(all(not r["product_slug"] and not r["review_reference"] for r in records))
                links.write_text(header+f"{refs[0]},X0001,{slugs[0]},fixture review\n{refs[1]},UNKNOWN,{slugs[1]},fixture review\n")
                with self.assertRaisesRegex(ValueError,"Unknown source candidate"):
                    link_batch(c,links,True)
                self.assertEqual(source_summary(c,refs)["mapped"],0)
            links.write_text(header+f"{refs[0]},X0001,{slugs[0]},fixture review\n{refs[1]},X0001,{slugs[1]},fixture review\n")
            with psycopg.connect() as c:
                c.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
                preview=link_batch(c,links)
                self.assertEqual((preview["new_links"],preview["applied"]),(2,False))
                self.assertEqual(source_summary(c,refs)["mapped"],0)
            with psycopg.connect() as c:
                result=link_batch(c,links,True)
                self.assertEqual((result["new_links"],result["unchanged_links"],result["publications"]),(2,0,0))
                self.assertEqual(link_batch(c,links,True)["unchanged_links"],2)
                summary=source_summary(c,refs,751)
                self.assertEqual((summary["mapped"],summary["unmapped"]),(2,749))
                for s in summary["snapshots"]:
                    self.assertEqual(s["states"]["draft"],1)
                    self.assertEqual(s["linked_evidence_gaps"]["Approved photo"],1)
                    self.assertEqual(s["linked_evidence_gaps"]["Current IFRA"],1)
                    self.assertEqual(s["linked_evidence_gaps"]["Current COA"],1)
                    self.assertEqual(s["linked_without_recorded_gaps"],0)
                template=io.StringIO()
                link_template(c,refs,template)
                self.assertEqual(len(list(csv.DictReader(io.StringIO(template.getvalue())))),749)
                self.assertEqual(c.execute("SELECT count(*) FROM products WHERE slug=ANY(%s) AND state='draft'",(slugs,)).fetchone()[0],2)
                self.assertEqual(c.execute("SELECT count(*) FROM products p JOIN documents d ON d.product_id=p.id WHERE p.slug=ANY(%s)",(slugs,)).fetchone()[0],0)
                self.assertEqual(c.execute("SELECT count(*) FROM products p JOIN product_images i ON i.product_id=p.id WHERE p.slug=ANY(%s)",(slugs,)).fetchone()[0],0)
                # Corruption of a stored identity must be diagnosed rather than
                # represented as an ordinary review gap.
                c.execute("UPDATE source_candidates SET source_label='changed' WHERE reference=%s AND source_row=1",(refs[0],))
                with self.assertRaisesRegex(ValueError,"differs from the snapshot"):
                    source_summary(c,refs,751)
                c.execute("UPDATE source_candidates SET source_label='Fixture source 1' WHERE reference=%s AND source_row=1",(refs[0],))


    def test_full_master_set_preview_atomic_apply_and_replay(self):
        import csv
        import psycopg
        counts = (1879,2405,1616,1603,2728,3855)
        prefix = "master-" + uuid.uuid4().hex
        with tempfile.TemporaryDirectory() as root:
            sources = []
            for i, count in enumerate(counts):
                path = Path(root) / f"section-{i}.csv"
                with path.open("w", newline="") as handle:
                    w = csv.writer(handle)
                    w.writerow(("source_row","source_code","source_label"))
                    w.writerows((n, f"X{i}-{n}", f"Fixture candidate {i}-{n}") for n in range(1,count+1))
                sources.append((prefix+f"-{i}",path,count))
            refs = [entry[0] for entry in sources]
            with psycopg.connect() as c:
                c.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
                result = intake_set(c,sources,14086)
                self.assertEqual((result["snapshot_entries"],result["applied"],result["publications"]),(14086,False,0))
                self.assertEqual(c.execute("SELECT count(*) FROM source_intakes WHERE reference=ANY(%s)",(refs,)).fetchone()[0],0)
            with psycopg.connect() as c:
                with self.assertRaisesRegex(ValueError,"expected total"):
                    intake_set(c,sources,14087,True)
                self.assertEqual(c.execute("SELECT count(*) FROM source_intakes WHERE reference=ANY(%s)",(refs,)).fetchone()[0],0)
                # A later conflicting snapshot must roll back a newly inserted first section.
                prior = Path(root) / "prior.csv"
                prior.write_text("source_row,source_code,source_label\n1,OTHER,Earlier snapshot\n")
                intake(c,refs[-1],prior,True)
                with self.assertRaisesRegex(ValueError,"different content"):
                    intake_set(c,sources,14086,True)
                self.assertEqual(c.execute("SELECT count(*) FROM source_intakes WHERE reference=ANY(%s)",(refs,)).fetchone()[0],1)
                # Use a fresh reference, preserving the earlier snapshot.
                sources[-1]=(refs[-1]+"-revised",sources[-1][1],sources[-1][2])
                refs[-1]=sources[-1][0]
                result=intake_set(c,sources,14086,True)
                self.assertEqual(result["snapshot_entries"],14086)
                self.assertFalse(any(s["already_imported"] for s in result["snapshots"]))
                self.assertTrue(all(s["already_imported"] for s in intake_set(c,sources,14086,True)["snapshots"]))
                summary=source_summary(c,refs,14086)
                self.assertEqual((summary["mapped"],summary["unmapped"]),(0,14086))
