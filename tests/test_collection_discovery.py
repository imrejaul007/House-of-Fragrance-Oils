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
                    pid=c.execute("""INSERT INTO products(slug,name,state,origin_country,collection_id,description,fragrance_family)
                        VALUES(%s,%s,%s,%s,(SELECT id FROM collections WHERE slug='floral' LIMIT 1),%s,%s)
                        RETURNING id""",(product,name,state,origin,key+" fixture",key)).fetchone()["id"]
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
                same_pack=matches(sort="relevance",pack="100ml")
                catalog.card_facts(c,same_pack,pack="100ml")
                self.assertEqual(same_pack[0]["pack_sku"],key+"-0")
                self.assertEqual(same_pack[0]["pack_count"],2)
                self.assertFalse(same_pack[0]["pack_has_stock"])
                variant_id=same_pack[0]["pack_id"]
                related=c.execute("SELECT id,fragrance_family FROM products WHERE slug=%s",(slugs[0],)).fetchone()
                related.update(dept="fragrance-oils",collection="floral")
                related_slugs=[r["slug"] for r in catalog.related_cards(c,related)]
                self.assertIn(slugs[1],related_slugs)
                self.assertNotIn(slugs[0],related_slugs)
                self.assertNotIn(slugs[2],related_slugs)
            client=app.test_client()
            response=client.get("/shop/?"+urlencode(dict(q=key,origin="ae",photo=1)))
            self.assertEqual(response.status_code,200)
            self.assertIn(b'data-total="1"',response.data)
            self.assertIn(b'Remove Recorded origin: AE',response.data)
            self.assertIn(b'Remove Approved photo',response.data)
            self.assertIn('noindex',response.headers["X-Robots-Tag"])
            self.assertIn('no-store',response.headers["Cache-Control"])
            self.assertIn(b'class="card-quote-form"',response.data)
            with client.session_transaction() as sess:
                token=sess["ops_csrf"]
            self.assertEqual(client.post("/basket/add/",data=dict(variant_id=variant_id,quantity=1)).status_code,400)
            self.assertEqual(client.post("/basket/add/",data=dict(csrf=token,variant_id=variant_id,quantity=1,
                card_product=slugs[0],card_sku=key+"-0",card_pack="wrong")).status_code,409)
            self.assertIn(client.post("/basket/add/",data=dict(csrf=token,variant_id=variant_id,quantity=1,
                card_product=slugs[0],card_sku=key+"-0",card_pack="100 ml")).status_code,(302,303))
            with client.session_transaction() as sess:
                self.assertEqual(sess["basket"],{str(variant_id):1})
            with db() as c:
                self.assertEqual(c.execute("SELECT available_qty FROM variants WHERE id=%s",(variant_id,)).fetchone()["available_qty"],0)
            response=client.get("/shop/?"+urlencode(dict(q=key,origin="FR",photo=1)))
            self.assertIn(b'data-total="0"',response.data)
            self.assertIn(b'No approved products match',response.data)
        finally:
            with db() as c:
                c.execute("DELETE FROM product_images WHERE product_id IN (SELECT id FROM products WHERE slug=ANY(%s))",(slugs,))
                c.execute("DELETE FROM inventory_movements WHERE variant_id IN (SELECT v.id FROM variants v JOIN products p ON p.id=v.product_id WHERE p.slug=ANY(%s))",(slugs,))
                c.execute("DELETE FROM variants WHERE product_id IN (SELECT id FROM products WHERE slug=ANY(%s))",(slugs,))
                c.execute("DELETE FROM products WHERE slug=ANY(%s)",(slugs,))
