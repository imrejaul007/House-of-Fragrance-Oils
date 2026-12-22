"""Collection discovery regression coverage on disposable PostgreSQL only."""
import hashlib
import io
import os
import unittest
import uuid
from urllib.parse import urlencode,parse_qs,urlsplit
from unittest.mock import patch
from html import unescape
import re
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
        client=app.test_client()
        for suffix in ("origin=123","origin=AE&origin=123","family="+"&family=".join(str(i) for i in range(13)),
                       "q=one&q=two"):
            self.assertEqual(client.get("/shop/?"+suffix).status_code,400)

    def test_multiple_parameters_preserved_and_price_validation(self):
        with app.test_request_context("/shop/"):
            query=parse_qs(urlsplit(release.page_url(100,origin=["AE","FR"],pack=["100 ml","1 L"])).query)
            self.assertEqual(query,{"origin":["AE","FR"],"pack":["100 ml","1 L"],"offset":["100"]})
        client=app.test_client()
        with patch.dict(os.environ,SHOW_REFERENCE_PRICES="0"):
            self.assertEqual(client.get("/shop/?price_currency=USD").status_code,400)
            self.assertEqual(client.get("/shop/?sort=price_asc").status_code,400)
        with patch.dict(os.environ,SHOW_REFERENCE_PRICES="1"):
            for suffix in ("price_min=10","price_currency=ZZZ","price_currency=USD&price_min=0.001",
                           "price_currency=JPY&price_max=1.5","price_currency=USD&price_min=20&price_max=10",
                           "price_currency=USD&price_min=1e3","sort=price_desc"):
                self.assertEqual(client.get("/shop/?"+suffix).status_code,400)
        redirect=client.get("/shop/?origin=AE&origin=FR&offset=0")
        self.assertEqual(redirect.status_code,308)
        self.assertEqual(parse_qs(urlsplit(redirect.location).query),{"origin":["AE","FR"]})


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
                    c.execute("""INSERT INTO variants(product_id,sku,pack_label,active,available_qty,price_minor,currency)
                        VALUES(%s,%s,'100 ml',true,%s,%s,'USD')""",(pid,key+"-"+str(i),int(i!=0),[1200,2000,700][i]))
                c.execute("""INSERT INTO variants(product_id,sku,pack_label,active,available_qty,price_minor,currency)
                    VALUES(%s,%s,'1 L',true,5,3000,'USD')""",(ids[0],key+"-large"))
                c.execute("""INSERT INTO variants(product_id,sku,pack_label,active,available_qty,price_minor,currency)
                    VALUES(%s,%s,'1 L',true,8,500,'EUR')""",(ids[1],key+"-euro"))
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
                self.assertEqual({r["slug"] for r in matches(origin=["AE","FR"],family=[key,"Other"])},set(slugs[:2]))
                self.assertEqual({r["slug"] for r in matches(pack=["100 ml","1 L"],origin=["AE","FR"],available=True)},set(slugs[:2]))
                # In-stock 1 L does not make the cheaper out-of-stock 100 ml pack qualify.
                self.assertFalse(matches(price_currency="USD",max_price=1500,available=True))
                # EUR 1 L cannot satisfy the selected currency or price range.
                self.assertFalse(matches(pack=["1 L"],price_currency="USD",max_price=2000))
                self.assertEqual([r["slug"] for r in matches(price_currency="EUR")],slugs[1:2])
                self.assertEqual([r["slug"] for r in matches(price_currency="USD",sort="price_asc")],slugs[:2])
                expensive=matches(price_currency="USD",sort="price_desc")
                self.assertEqual([r["slug"] for r in expensive],slugs[:2])
                catalog.card_facts(c,expensive,price_currency="USD",sort="price_desc")
                self.assertEqual(expensive[0]["pack_sku"],key+"-large")
                economy=matches(price_currency="USD",sort="price_asc",available=True)
                self.assertEqual([r["slug"] for r in economy],[slugs[1],slugs[0]])
                catalog.card_facts(c,economy,price_currency="USD",sort="price_asc",available=True)
                self.assertEqual(economy[0]["pack_sku"],key+"-1")
                self.assertEqual(economy[1]["pack_sku"],key+"-large")
                self.assertEqual(catalog.facets(c,"fragrance-oils","floral")["currencies"],[])
                self.assertTrue({"USD","EUR"}.issubset(catalog.facets(c,"fragrance-oils","floral",include_prices=True)["currencies"]))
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
            with patch.dict(os.environ,SHOW_REFERENCE_PRICES="1"):
                query=urlencode([("q",key),("origin","AE"),("origin","FR"),("pack","1 L"),("price_currency","USD"),
                                 ("price_min","29.50"),("price_max","30"),("sort","price_asc")])
                priced=client.get("/shop/?"+query)
                self.assertEqual(priced.status_code,200)
                html=priced.get_data(as_text=True)
                self.assertIn('data-total="1"',html)
                self.assertIn(key+"-large",html)
                self.assertIn("USD 30.00",html)
                self.assertNotIn(key+"-euro",html)
                self.assertIn('Remove Minimum reference price: USD 29.50',html)
                self.assertIn('noindex',priced.headers["X-Robots-Tag"])
                remove=re.search(r'<a href="([^"]+)" aria-label="Remove Recorded origin: AE"',html)
                self.assertIsNotNone(remove)
                kept=parse_qs(urlsplit(unescape(remove.group(1))).query)
                self.assertEqual(kept["origin"],["FR"])
                self.assertEqual(kept["price_currency"],["USD"])
                remove_currency=re.search(r'<a href="([^"]+)" aria-label="Remove Reference currency: USD"',html)
                currency_removed=parse_qs(urlsplit(unescape(remove_currency.group(1))).query)
                for field in ("price_currency","price_min","price_max"):self.assertNotIn(field,currency_removed)
                self.assertNotIn("price_asc",currency_removed.get("sort",[]))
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
