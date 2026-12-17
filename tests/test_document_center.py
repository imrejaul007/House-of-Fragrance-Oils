import os
import unittest
import uuid
from unittest.mock import patch,MagicMock
from app import app
from document_center import search

class DocumentFinder(unittest.TestCase):
    def test_route_and_invalid_filters(self):
        with patch("document_center.search",return_value=[]),patch("app.db"):
            # The registered route holds the original db function; test validation
            # before accessing it, then exercise the template with a mock context.
            client=app.test_client()
            for suffix in ("?kind=BAD","?offset=1","?offset=-30","?q="+"x"*121):
                self.assertEqual(client.get("/documents/"+suffix).status_code,400)

    @unittest.skipUnless(os.environ.get("RUN_DB_TESTS")=="1" and os.environ.get("PGDATABASE","").endswith("_test"),"disposable database only")
    def test_approved_current_document_filter(self):
        from manage import migrate
        from database import db
        migrate()
        key=uuid.uuid4().hex
        with db() as c:
            try:
                pid=c.execute("""INSERT INTO products(slug,name,collection_id,state,description)
                    VALUES(%s,%s,(SELECT id FROM collections WHERE slug='floral' LIMIT 1),'approved','Fixture')
                    RETURNING id""",(key,key)).fetchone()["id"]
                c.execute("INSERT INTO variants(product_id,sku,pack_label,active) VALUES(%s,%s,'100 ml',true)",(pid,key+"-SKU"))
                did=c.execute("""INSERT INTO documents(product_id,kind,revision,issuer,storage_key,sha256,content,verified_at)
                    VALUES(%s,'COA','1','Fixture','fixture.pdf',%s,%s,now()) RETURNING id""",(pid,"a"*64,b"%PDF-1.4 test")).fetchone()["id"]
                c.execute("INSERT INTO batches(product_id,batch_code,coa_document_id) VALUES(%s,%s,%s)",(pid,key,did))
                self.assertEqual([r["id"] for r in search(c,key+"-SKU","COA",key)],[did])
                self.assertEqual(search(c,key,"SDS"),[])
                c.execute("UPDATE documents SET expires_on=current_date-1 WHERE id=%s",(did,))
                self.assertEqual(search(c,key),[])
            finally:
                c.rollback()
