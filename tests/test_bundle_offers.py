import os,uuid,unittest
from datetime import date,timedelta
from unittest.mock import patch
from werkzeug.exceptions import BadRequest
from app import app
from bundle_offers import basket_key,requested_lines,valid_totals

class BundleValidation(unittest.TestCase):
    def test_exact_key_and_minimum(self):
        self.assertEqual(basket_key([(2,1),(1,2)]),basket_key([(1,2),(2,1)]))
        self.assertNotEqual(basket_key([(2,1),(1,2)]),basket_key([(1,1),(2,2)]))
        for raw in ("SKU|1|100","SKU|1|100\nSKU|2|100","A|1|100\nB|-2|100"):
            with self.assertRaises(BadRequest):requested_lines(raw)
        self.assertEqual(requested_lines("A|1|100\nB|2|50"),{"A":(1,100),"B":(2,50)})
        lines=[dict(product_id=1,quantity=1,pack_volume_ml=50,unit_price_minor=15000),
               dict(product_id=1,quantity=1,pack_volume_ml=50,unit_price_minor=15000)]
        self.assertEqual(valid_totals(lines),30000)
        self.assertIsNone(valid_totals([lines[0],dict(lines[1],product_id=2)]))

@unittest.skipUnless(os.getenv("RUN_DB_TESTS")=="1" and os.getenv("PGDATABASE","").endswith("_test"),"disposable DB only")
class BundleWorkflow(unittest.TestCase):
    def test_exact_basket_and_reservation(self):
        from manage import migrate
        from database import db
        migrate()
        key=uuid.uuid4().hex
        ids=[];pids=[];skus=[]
        with db() as c:
            sid=c.execute("INSERT INTO staff(email,password_hash) VALUES(%s,'fixture') RETURNING id",(key+"@example.invalid",)).fetchone()["id"]
            cid=c.execute("INSERT INTO customers(email,name,verified_at) VALUES(%s,'Fixture buyer',now()) RETURNING id",(key+"-buyer@example.invalid",)).fetchone()["id"]
            for suffix in ("a","b"):
                sku=key+"-"+suffix;skus.append(sku)
                pid=c.execute("""INSERT INTO products(slug,name,description,origin_country,state,collection_id)
                    VALUES(%s,'Bundle fixture','Fixture','AE','approved',(SELECT id FROM collections WHERE slug='floral' LIMIT 1)) RETURNING id""",(sku,)).fetchone()["id"]
                pids.append(pid)
                ids.append(c.execute("INSERT INTO variants(product_id,sku,pack_label,price_minor,currency,available_qty,active) VALUES(%s,%s,'100 ml',15000,'USD',5,true) RETURNING id",(pid,sku)).fetchone()["id"])
                c.execute("INSERT INTO product_images(product_id,alt_text,content,sha256,approved_at) VALUES(%s,'Fixture image',%s,%s,now())",(pid,b"fixture","a"*64))
                for kind in ("SDS","IFRA","ALLERGEN","SPEC"):
                    c.execute("""INSERT INTO documents(product_id,kind,revision,issuer,storage_key,sha256,content,verified_at)
                        VALUES(%s,%s,'1','Fixture','fixture.pdf',%s,%s,now())""",(pid,kind,"b"*64,b"%PDF-1.4 fixture"))
        staff=app.test_client();buyer=app.test_client()
        with staff.session_transaction() as s:s.update(staff=sid,ops_csrf="staff-token")
        with buyer.session_transaction() as s:s.update(customer=cid,auth_version=1,ops_csrf="buyer-token",basket={str(i):1 for i in ids})
        payload=dict(csrf="staff-token",lines="\n".join(s+"|1|100" for s in skus),country="US",postal_code="12345",
             shipping_minor=1000,tax_minor=500,carrier="Fixture carrier",service="Fixture service",
             carrier_reference="private-carrier",terms_reference="private-terms",delivery_terms="Fixture charges only",
             valid_until=(date.today()+timedelta(days=2)).isoformat(),confirm="yes")
        self.assertEqual(staff.post("/staff/bundle-offers/",data=payload,base_url="https://localhost").status_code,303)
        with db() as c:
            oid=c.execute("SELECT id FROM bundle_offers WHERE basket_key=%s",(basket_key([(i,1) for i in ids]),)).fetchone()["id"]
        self.assertEqual(buyer.get("/basket/fixed-offers/",base_url="https://localhost").status_code,404)
        with patch("bundle_offers.enabled",return_value=True):
            html=buyer.get("/basket/fixed-offers/",base_url="https://localhost")
            self.assertEqual(html.status_code,200)
            self.assertIn(b"USD 315.00",html.data);self.assertNotIn(b"private-carrier",html.data)
            path=f"/account/bundle-order/{oid}/"
            claim=dict(csrf="buyer-token",country="US",postal_code="12345",address="Fixture address",receiver="Fixture",phone="000",total_minor="31500",confirm="yes")
            self.assertEqual(buyer.post(path,data=dict(claim,total_minor="1"),base_url="https://localhost").status_code,409)
            self.assertEqual(buyer.post(path,data=dict(claim,postal_code="12346"),base_url="https://localhost").status_code,409)
            with db() as c:c.execute("UPDATE variants SET price_minor=16000 WHERE id=%s",(ids[0],))
            self.assertEqual(buyer.post(path,data=claim,base_url="https://localhost").status_code,409)
            with db() as c:c.execute("UPDATE variants SET price_minor=15000 WHERE id=%s",(ids[0],))
            with buyer.session_transaction() as s:s["basket"]={str(ids[0]):2,str(ids[1]):1}
            self.assertEqual(buyer.post(path,data=claim,base_url="https://localhost").status_code,409)
            with buyer.session_transaction() as s:s["basket"]={str(i):1 for i in ids}
            r=buyer.post(path,data=claim,base_url="https://localhost")
            self.assertEqual(r.status_code,303)
            self.assertEqual(buyer.post(path,data=claim,base_url="https://localhost").location,r.location)
        with db() as c:
            self.assertEqual([r["available_qty"] for r in c.execute("SELECT available_qty FROM variants WHERE id=ANY(%s) ORDER BY id",(ids,))],[4,4])
            row=c.execute("""SELECT o.id,o.status,l.status AS payment,l.amount_minor FROM bundle_offer_claims a
                JOIN orders o ON o.id=a.order_id JOIN live_quote_checkouts l ON l.order_id=o.id WHERE a.offer_id=%s""",(oid,)).fetchone()
            self.assertEqual((row["status"],row["payment"],row["amount_minor"]),("confirmed","authorized",31500))
            self.assertEqual(c.execute("SELECT count(*) AS n FROM order_items WHERE order_id=%s",(row["id"],)).fetchone()["n"],2)
            order=row["id"]
        self.assertEqual(staff.post(f"/staff/order/{order}/state/",data=dict(csrf="staff-token",state="cancelled"),base_url="https://localhost").status_code,302)
        self.assertEqual(staff.post(f"/staff/bundle-offers/{oid}/retire/",data=dict(csrf="staff-token",confirm="yes"),base_url="https://localhost").status_code,303)
        with db() as c:
            self.assertEqual([r["available_qty"] for r in c.execute("SELECT available_qty FROM variants WHERE id=ANY(%s) ORDER BY id",(ids,))],[5,5])
            c.execute("UPDATE product_images SET approved_at=NULL WHERE product_id=ANY(%s)",(pids,))
            c.execute("UPDATE products SET state='archived' WHERE id=ANY(%s)",(pids,))
