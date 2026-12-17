import os,uuid,unittest
from datetime import date,timedelta
from unittest.mock import patch
from app import app
import direct_offers

class DirectOfferFlag(unittest.TestCase):
    def test_disabled(self):
        with patch.dict(os.environ,ENABLE_DIRECT_OFFERS="0"):
            self.assertFalse(direct_offers.enabled())

@unittest.skipUnless(os.getenv("RUN_DB_TESTS")=="1" and os.getenv("PGDATABASE","").endswith("_test"),"disposable DB only")
class DirectOfferWorkflow(unittest.TestCase):
    def test_fixed_offer_reservation(self):
        from manage import migrate
        from database import db
        migrate()
        key=uuid.uuid4().hex
        with db() as c:
            sid=c.execute("INSERT INTO staff(email,password_hash) VALUES(%s,'fixture') RETURNING id",(key+"@example.invalid",)).fetchone()["id"]
            cid=c.execute("INSERT INTO customers(email,name,verified_at) VALUES(%s,'Fixture buyer',now()) RETURNING id",(key+"-buyer@example.invalid",)).fetchone()["id"]
            pid=c.execute("""INSERT INTO products(slug,name,description,origin_country,state,collection_id)
                VALUES(%s,'Fixture oil','Fixture','AE','approved',(SELECT id FROM collections WHERE slug='floral' LIMIT 1)) RETURNING id""",(key,)).fetchone()["id"]
            vid=c.execute("INSERT INTO variants(product_id,sku,pack_label,price_minor,currency,available_qty,active) VALUES(%s,%s,'100 ml',15000,'USD',5,true) RETURNING id",(pid,key)).fetchone()["id"]
            c.execute("INSERT INTO product_images(product_id,alt_text,content,sha256,approved_at) VALUES(%s,'Fixture image',%s,%s,now())",(pid,b"fixture","a"*64))
            for kind in ("SDS","IFRA","ALLERGEN","SPEC"):
                c.execute("""INSERT INTO documents(product_id,kind,revision,issuer,storage_key,sha256,content,verified_at)
                    VALUES(%s,%s,'1','Fixture','fixture.pdf',%s,%s,now())""",(pid,kind,"b"*64,b"%PDF-1.4 fixture"))
        staff=app.test_client();buyer=app.test_client()
        with staff.session_transaction() as s:s.update(staff=sid,ops_csrf="staff-token")
        with buyer.session_transaction() as s:s.update(customer=cid,auth_version=1,ops_csrf="buyer-token")
        payload=dict(csrf="staff-token",sku=key,pack_volume_ml=100,quantity=2,country="US",postal_code="12345",
             shipping_minor=1000,tax_minor=500,carrier="Fixture carrier",service="Fixture service",
             carrier_reference="fixture",terms_reference="fixture",valid_until=(date.today()+timedelta(days=2)).isoformat(),confirm="yes")
        self.assertEqual(staff.post("/staff/direct-offers/",data=dict(payload,quantity=1),base_url="https://localhost").status_code,409)
        self.assertEqual(staff.post("/staff/direct-offers/",data=payload,base_url="https://localhost").status_code,303)
        with db() as c:
            offer=c.execute("SELECT id FROM direct_offers WHERE variant_id=%s",(vid,)).fetchone()["id"]
        self.assertEqual(buyer.get("/direct-order/"+key+"/",base_url="https://localhost").status_code,404)
        with patch("direct_offers.enabled",return_value=True):
            self.assertEqual(buyer.get("/direct-order/"+key+"/",base_url="https://localhost").status_code,200)
            path=f"/account/direct-order/{offer}/"
            claim=dict(csrf="buyer-token",country="US",postal_code="12345",address="Fixture address",receiver="Fixture",phone="000",total_minor="31500",confirm="yes")
            self.assertEqual(buyer.post(path,data=dict(claim,postal_code="12346"),base_url="https://localhost").status_code,409)
            self.assertEqual(buyer.post(path,data=dict(claim,total_minor="1"),base_url="https://localhost").status_code,409)
            r=buyer.post(path,data=claim,base_url="https://localhost")
            self.assertEqual(r.status_code,303)
            self.assertEqual(buyer.post(path,data=claim,base_url="https://localhost").location,r.location)
        with db() as c:
            self.assertEqual(c.execute("SELECT available_qty FROM variants WHERE id=%s",(vid,)).fetchone()["available_qty"],3)
            rec=c.execute("""SELECT o.status,l.status AS payment,o.accepted_at FROM direct_offer_claims a
                JOIN orders o ON o.id=a.order_id JOIN live_quote_checkouts l ON l.order_id=o.id WHERE a.offer_id=%s""",(offer,)).fetchone()
            self.assertEqual(rec["status"],"confirmed")
            self.assertEqual(rec["payment"],"authorized")
            self.assertIsNotNone(rec["accepted_at"])
        self.assertEqual(staff.post(f"/staff/direct-offers/{offer}/retire/",data=dict(csrf="staff-token",confirm="yes"),base_url="https://localhost").status_code,303)
        with patch("direct_offers.enabled",return_value=True):
            self.assertEqual(buyer.get("/direct-order/"+key+"/",base_url="https://localhost").status_code,404)
        # Test data remains in disposable DB; hide the invalid placeholder photograph from browser checks.
        with db() as c:
            c.execute("UPDATE product_images SET approved_at=NULL WHERE product_id=%s",(pid,))
            c.execute("UPDATE products SET state='archived' WHERE id=%s",(pid,))
