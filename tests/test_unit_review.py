import csv
import io
import os
import unittest
import uuid
from unittest.mock import patch
from source_units import read_return, confirm, reconcile, FIELDS


class ConfirmationFile(unittest.TestCase):
    def test_exact_file_and_partial_return(self):
        header = ",".join(FIELDS)+"\n"
        good = "M261208-S04-R000003,163,0.25,L,doc-123,Reviewer,2025-12-08\n"
        blank = "M261208-S04-R000002,163,,,,,\n"
        self.assertEqual(len(read_return(io.StringIO(header+blank+good))),1)
        for body in (blank,good+good,good+"\n",good.replace("0.25","0"),
                     good.replace("0.25","NaN"),good.replace(",L,",",g/L,"),
                     good.replace("doc-123",""),good.replace("2025","2999"),
                     good.replace("Reviewer","pending"),good.replace("0.25","1.2345"),
                     good.replace("M261208","OLD"),good.replace("163","0")):
            with self.subTest(body=body), self.assertRaises(ValueError):
                read_return(io.StringIO(header+body))

    def test_original_sheet_and_partial_layout_checks(self):
        from source_units import review_pages
        header = ",".join(FIELDS)+"\n"
        pages = review_pages()
        self.assertEqual(len(pages), 7074)
        self.assertEqual(pages["M261208-S06-R003855"], 385)
        sheet = header + "".join(f"{code},{page},,,,,\n" for code,page in pages.items())
        self.assertEqual(read_return(io.StringIO(sheet), full_sheet=True), [])
        with self.assertRaises(ValueError):
            read_return(io.StringIO(sheet.rsplit("\n", 2)[0]), full_sheet=True)
        good = "M261208-S03-R000001,118,1,L,ref,Reviewer,2025-12-08\n"
        self.assertEqual(len(read_return(io.StringIO(header+good), validate_layout=True)), 1)
        for blank in ("M261208-S03-R000002,119", "M261208-S01-R000001,1",
                      "M261208-S04-R001604,205"):
            with self.assertRaises(ValueError):
                read_return(io.StringIO(header+good+blank+",,,,,\n"), validate_layout=True)

    def test_no_payment_route_can_be_enabled_by_old_env(self):
        import live_checkout, payments, direct_offers, bundle_offers
        with patch.dict(os.environ, PUBLIC_SITE='1', PUBLIC_ORIGIN='https://fixture.invalid',
                        STRIPE_TEST_KEY='sk_test_fixture', STRIPE_WEBHOOK_SECRET='whsec_fixture',
                        ENABLE_STRIPE_LIVE_CHECKOUT='1',STRIPE_LIVE_KEY='sk_live_fixture',
                        STRIPE_LIVE_WEBHOOK_SECRET='whsec_fixture',
                        ENABLE_DIRECT_OFFERS='1',ENABLE_BUNDLE_OFFERS='1'):
            for module in (payments,live_checkout,direct_offers,bundle_offers):
                self.assertFalse(module.enabled())


@unittest.skipUnless(os.environ.get("RUN_DB_TESTS")=="1" and
                     os.environ.get("PGDATABASE","").endswith("_test"),"isolated DB only")
class UnitReview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from manage import migrate
        migrate()

    def test_basis_and_confirmations_never_create_product_or_pack(self):
        import psycopg
        key = "unit-fixture-"+uuid.uuid4().hex
        a,b = "M261208-S03-R000001","M261208-S03-R000002"
        with psycopg.connect() as c, c.transaction(force_rollback=True):
            c.execute("INSERT INTO source_intakes(reference,sha256,row_count) VALUES(%s,%s,2)", (key,"1"*64))
            for n,code in enumerate([a,b],1):
                c.execute("INSERT INTO source_candidates VALUES (%s,%s,%s,'Fixture')",(key,n,code))
            rows=[(key,a,118,"unit-not-stated",True),(key,b,118,"volume",True)]
            self.assertEqual(reconcile(c, rows)["new"],2)
            self.assertEqual(reconcile(c, rows,True)["new"],2)
            self.assertEqual(reconcile(c, rows,True)["new"],0)
            with self.assertRaises(ValueError):
                reconcile(c, [(key,a,118,"kg",True)],True)
            def reply(code,amount=1,page=118):
                return read_return(io.StringIO(",".join(FIELDS)+f"\n{code},{page},{amount},kg,doc-17,Reviewer,2025-10-10\n"))
            before=c.execute("SELECT (SELECT count(*) FROM products),(SELECT count(*) FROM variants)").fetchone()
            for invalid in (reply(a,page=119),reply(a)+reply(b)):
                with self.assertRaises(ValueError):
                    confirm(c,invalid,True)
            self.assertEqual(confirm(c,reply(a))["new"],1)
            self.assertEqual(confirm(c,reply(a),True)["new"],1)
            self.assertEqual(confirm(c,reply(a),True)["new"],0)
            with self.assertRaises(ValueError):
                confirm(c,reply(a,2),True)
            self.assertEqual(c.execute("SELECT (SELECT count(*) FROM products),(SELECT count(*) FROM variants)").fetchone(),before)

    def test_product_evidence_is_specific_and_current(self):
        import psycopg
        from psycopg.rows import dict_row
        from product_readiness import readiness, LOCALES, REQUIRED_DOCUMENT_KINDS
        key = "proof-"+uuid.uuid4().hex
        with psycopg.connect(row_factory=dict_row) as c, c.transaction(force_rollback=True):
            # Isolate pre-existing fixtures inside this rolled-back transaction.
            c.execute("UPDATE products SET state='archived' WHERE state='approved'")
            def product(slug):
                return c.execute("""INSERT INTO products(slug,name,description,collection_id,state)
                    SELECT %s,'Test oil','Fixture',id,'approved' FROM collections WHERE slug='floral'
                    LIMIT 1 RETURNING id""",(slug,)).fetchone()["id"]
            pid=product(key)
            other=product(key+"-other")
            c.execute("INSERT INTO source_intakes(reference,sha256,row_count) VALUES (%s,%s,1)",(key,"f"*64))
            c.execute("INSERT INTO source_candidates VALUES (%s,1,'code','Fixture')",(key,))
            c.execute("INSERT INTO source_unit_basis VALUES (%s,'code',1,'kg',true)",(key,))
            c.execute("INSERT INTO source_candidate_links(reference,source_code,product_id,review_reference) VALUES (%s,'code',%s,'Review')",(key,pid))
            c.execute("""INSERT INTO variants(product_id,sku,pack_label,active,price_minor,currency,available_qty)
                VALUES(%s,%s,'1 kg',true,2000,'AED',12)""",(pid,key))
            image=c.execute("""INSERT INTO product_images(product_id,alt_text,content,sha256,approved_at)
                VALUES(%s,'Fixture','image',encode(sha256('image'),'hex'),now()) RETURNING id""",(other,)).fetchone()["id"]
            c.execute("INSERT INTO image_sizes SELECT %s,w,'size' FROM unnest(ARRAY[96,320,640,1200]) AS w",(image,))
            for kind in REQUIRED_DOCUMENT_KINDS:
                doc=c.execute("""INSERT INTO documents(product_id,kind,revision,issuer,storage_key,sha256,content,verified_at)
                    VALUES (%s,%s,'1','test',%s,encode(sha256('paper'),'hex'),'paper',now()) RETURNING id""",
                    (pid,kind,key+kind)).fetchone()["id"]
                if kind=="COA":
                    c.execute("INSERT INTO batches(product_id,batch_code,coa_document_id) VALUES(%s,'lot',%s)",(pid,doc))
            self.assertEqual(readiness(c)["counts"]["eligible_products"],0)
            c.execute("UPDATE product_images SET product_id=%s WHERE id=%s",(pid,image))
            c.execute("UPDATE products SET state='archived' WHERE id=%s",(other,))
            self.assertEqual(readiness(c)["counts"]["eligible_products"],1)
            self.assertFalse(readiness(c)["publishable"])
            c.execute("""INSERT INTO product_translations(product_id,locale,name,description,reviewer,approved_at)
               SELECT %s,code,'Fixture','Fixture','Reviewer',now() FROM unnest(%s::text[]) code""",(pid,list(LOCALES)))
            self.assertTrue(readiness(c)["publishable"])
            c.execute("UPDATE documents SET expires_on=current_date-1 WHERE product_id=%s AND kind='SDS'",(pid,))
            self.assertFalse(readiness(c)["publishable"])
