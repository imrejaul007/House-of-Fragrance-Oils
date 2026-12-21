"""Collection discovery regression coverage on disposable PostgreSQL only."""
import hashlib
import io
import os
import unittest
import uuid
from urllib.parse import urlencode
from PIL import Image
from app import app
import catalog
import release


class CollectionURLs(unittest.TestCase):
    def test_explicit_name_sort_preserved_for_search(self):
        with app.test_request_context("/shop/"):
            self.assertEqual(release.page_url(100,q="rose",sort="name"),
                             "/shop/?q=rose&sort=name&offset=100")
            self.assertEqual(release.page_url(100,sort="name"),"/shop/?offset=100")

    def test_invalid_origin(self):
        self.assertEqual(app.test_client().get("/shop/?origin=123").status_code,400)


@unittest.skipUnless(os.getenv("RUN_DB_TESTS")=="1" and
    os.getenv("PGDATABASE","").endswith("_test"),"disposable database only")
class CollectionDiscovery(unittest.TestCase):
    def test_ranking_filters_counts_and_pagination(self):
        from manage import migrate
        from database import db
        migrate()
        key="Z"+uuid.uuid4().hex
        slugs=[key.lower()+"-"+s for s in ("exact","other","draft")]
        try:
            with db() as c:
                ids=[]
                for state,name,origin,product in [
                    ("approved",key,"AE",slugs[0]),
                    ("approved","A "+key+" additional","FR",slugs[1]),
                    ("draft",key+" draft","AE",slugs[2])]:
                    pid=c.execute("""INSERT INTO products(slug,name,state,origin_country,collection_id,description)
                        VALUES(%s,%s,%s,%s,(SELECT id FROM collections WHERE slug='floral' LIMIT 1),%s)
                        RETURNING id""",(product,name,state,origin,key+" fixture")).fetchone()["id"]
                    ids.append(pid)
                for i,pid in enumerate(ids):
                    c.execute("""INSERT INTO variants(product_id,sku,pack_label,active,available_qty)
                        VALUES(%s,%s,'100 ml',true,%s)""",(pid,key+"-"+str(i),int(i!=0)))
                c.execute("""INSERT INTO variants(product_id,sku,pack_label,active,available_qty)
                    VALUES(%s,%s,'1 L',true,5)""",(ids[0],key+"-large"))
                out=io.BytesIO()
                Image.new("RGB",(24,24),(255,255,255)).save(out,format="JPEG")
                data=out.getvalue()
                c.execute("""INSERT INTO product_images(product_id,alt_text,content,sha256,approved_at)
                    VALUES(%s,'Fixture photo',%s,%s,now())""",(ids[0],data,hashlib.sha256(data).hexdigest()))
                c.execute("""INSERT INTO product_images(product_id,alt_text,content,sha256)
                    VALUES(%s,'Unapproved fixture',%s,%s)""",(ids[1],data,hashlib.sha256(data).hexdigest()))
            with db() as c:
                def matches(**kw):
                    return catalog.search(c,q=key,**kw)
                rows=matches(sort="relevance",with_total=True,limit=1)
                self.assertEqual([r["slug"] for r in rows],slugs[:2])
                self.assertEqual([r["result_total"] for r in rows],[2,2])
                self.assertEqual(matches(sort="relevance",with_total=True,offset=1,limit=1)[0]["result_total"],2)
                self.assertEqual(matches(sort="name")[0]["slug"],slugs[1])
                self.assertNotIn("result_total",matches()[0])
                self.assertEqual(matches(sort="name_desc")[0]["slug"],slugs[0])
                self.assertEqual(matches(sort="stock",pack="100 ml")[0]["slug"],slugs[1])
                self.assertFalse(matches(sort="stock",pack="100 ml")[1]["has_stock"])
                self.assertEqual([r["slug"] for r in matches(origin="AE",photo=True)],slugs[:1])
                self.assertFalse(matches(origin="FR",photo=True))
                self.assertEqual([r["slug"] for r in matches(pack="100 ml",available=True)],slugs[1:2])
                self.assertIn("AE",catalog.facets(c,"fragrance-oils","floral")["origins"])
            client=app.test_client()
            response=client.get("/shop/?"+urlencode(dict(q=key,origin="ae",photo=1)))
            self.assertEqual(response.status_code,200)
            self.assertIn(b'data-total="1"',response.data)
            self.assertIn(b'Remove Recorded origin: AE',response.data)
            self.assertIn(b'Remove Approved photo',response.data)
            self.assertIn('noindex',response.headers["X-Robots-Tag"])
            response=client.get("/shop/?"+urlencode(dict(q=key,origin="FR",photo=1)))
            self.assertIn(b'data-total="0"',response.data)
            self.assertIn(b'No approved products match',response.data)
        finally:
            with db() as c:
                c.execute("DELETE FROM product_images WHERE product_id IN (SELECT id FROM products WHERE slug=ANY(%s))",(slugs,))
                c.execute("DELETE FROM inventory_movements WHERE variant_id IN (SELECT v.id FROM variants v JOIN products p ON p.id=v.product_id WHERE p.slug=ANY(%s))",(slugs,))
                c.execute("DELETE FROM variants WHERE product_id IN (SELECT id FROM products WHERE slug=ANY(%s))",(slugs,))
                c.execute("DELETE FROM products WHERE slug=ANY(%s)",(slugs,))
