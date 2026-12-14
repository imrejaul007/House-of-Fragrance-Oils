"""Integration acceptance suite, disposable PostgreSQL only."""
import os, unittest, uuid, json, time, hashlib, hmac, tempfile
from datetime import date, timedelta
from pathlib import Path
from PIL import Image
from manage import attach_image
from unittest.mock import patch
import psycopg
from werkzeug.security import generate_password_hash
from app import app
from manage import migrate

@unittest.skipUnless(os.environ.get("RUN_DB_TESTS")=="1" and os.environ.get("PGDATABASE","").endswith("_test"),"requires disposable test database")
class OperationsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        migrate()
        app.config["TESTING"]=True
    def test_quote_lifecycle(self):
        key=uuid.uuid4().hex[:12]
        email=key+"@example.invalid"
        staff_email="staff-"+email
        password="CI-test-only-secret-123"
        with psycopg.connect() as c:
            staff=c.execute("INSERT INTO staff(email,password_hash) VALUES(%s,%s) RETURNING id",(staff_email,generate_password_hash(password))).fetchone()[0]
            co=c.execute("SELECT id FROM collections ORDER BY id LIMIT 1").fetchone()[0]
            product=c.execute("INSERT INTO products(slug,name,collection_id,state,description,fragrance_family) VALUES(%s,%s,%s,'approved','CI fixture','test-family') RETURNING id",(key,'Fixture '+key,co)).fetchone()[0]
            variant=c.execute("INSERT INTO variants(product_id,sku,pack_label,price_minor,currency,available_qty,active) VALUES(%s,%s,'100g',1000,'USD',10,true) RETURNING id",(product,key)).fetchone()[0]
            c.execute("INSERT INTO wholesale_tiers(variant_id,minimum_qty,unit_price_minor) VALUES(%s,2,800)",(variant,))
            doc=c.execute("INSERT INTO documents(product_id,kind,revision,issuer,storage_key,sha256,content) VALUES(%s,'TEST','1','CI fixture','test.pdf',%s,%s) RETURNING id",(product,'a'*64,b'%PDF-1.4 test')).fetchone()[0]
        buyer=app.test_client();admin=app.test_client();guest=app.test_client()
        def get(client,path):
            return client.get(path,base_url="https://localhost")
        def post(client,path,data,token=True):
            if token:
                with client.session_transaction() as s:data={**data,"csrf":s.get("ops_csrf","")}
            return client.post(path,data=data,base_url="https://localhost")
        self.assertEqual(get(guest,"/staff/").status_code,302)
        self.assertEqual(get(guest,f"/documents/{doc}/").status_code,404)
        self.assertEqual(get(buyer,f"/products/{key}/").status_code,200)
        self.assertIn(key.encode(),get(buyer,"/quick-order/?q="+key).data)
        self.assertEqual(post(buyer,"/basket/add/",{"variant_id":variant,"quantity":2},False).status_code,400)
        self.assertEqual(post(buyer,"/basket/add/",{"variant_id":variant,"quantity":2}).status_code,302)
        self.assertEqual(get(buyer,"/account/").status_code,200)
        self.assertEqual(post(buyer,"/account/",{"name":"Fixture Buyer","email":email,"password":password,"mode":"register"}).status_code,302)
        self.assertEqual(get(buyer,"/basket/").status_code,200)
        self.assertEqual(post(buyer,"/basket/request/",{"destination":"CI destination","notes":"CI test"}).status_code,200)
        with psycopg.connect() as c:
            eid=c.execute("SELECT id FROM enquiries WHERE email=%s",(email,)).fetchone()[0]
            cid=c.execute("SELECT id FROM customers WHERE email=%s",(email,)).fetchone()[0]
        get(admin,"/staff/login/")
        self.assertEqual(post(admin,"/staff/login/",{"email":staff_email,"password":password}).status_code,302)
        self.assertEqual(get(admin,"/staff/").status_code,200)
        self.assertEqual(get(admin,f"/staff/enquiry/{eid}/").status_code,200)
        self.assertEqual(post(admin,f"/staff/enquiry/{eid}/quote/",{"shipping_minor":100,"tax_minor":0,"currency":"USD","confirm":"yes"}).status_code,409)
        self.assertEqual(post(admin,f"/staff/customer/{cid}/verify/",{"reference":"CI independent check fixture","confirm":"yes"}).status_code,302)
        self.assertEqual(get(admin,f"/staff/document/{doc}/").status_code,200)
        self.assertEqual(post(admin,f"/staff/document/{doc}/verify/",{"confirm":"yes"}).status_code,302)
        self.assertEqual(get(guest,f"/documents/{doc}/").status_code,200)
        self.assertEqual(get(buyer,"/account/wholesale/").status_code,200)
        self.assertEqual(post(buyer,"/account/wholesale/",{"company":"CI company","application":"CI fixture"}).status_code,302)
        self.assertEqual(post(admin,f"/staff/wholesale/{cid}/",{"status":"approved","confirm":"yes"}).status_code,302)
        self.assertEqual(post(admin,f"/staff/enquiry/{eid}/freight/",{"carrier":"CI carrier","service":"Fixture","currency":"USD","amount_minor":100,"reference":"CI only","valid_until":(date.today()+timedelta(days=2)).isoformat(),"confirm":"yes"}).status_code,302)
        with psycopg.connect() as c:
            freight=c.execute("SELECT id FROM delivery_quotes WHERE enquiry_id=%s",(eid,)).fetchone()[0]
            co2=c.execute("SELECT co.id,d.slug,co.slug FROM collections co JOIN departments d ON d.id=co.department_id WHERE co.id<>%s ORDER BY co.id LIMIT 1",(co,)).fetchone()
        self.assertEqual(post(admin,f"/staff/product/{product}/collection/",{"collection_id":co2[0]}).status_code,302)
        self.assertIn(key.encode(),get(guest,f"/collections/{co2[1]}/{co2[2]}/").data)
        self.assertEqual(post(admin,f"/staff/product/{product}/spec/",{"label":"CI specification","value":"fixture only","document_id":doc}).status_code,302)
        self.assertIn(b"CI specification",get(guest,f"/products/{key}/").data)
        with tempfile.TemporaryDirectory() as tmp:
            photo=Path(tmp)/"fixture.png";Image.new('RGB',(32,32),(20,60,80)).save(photo)
            attach_image(key,"CI fixture image",str(photo))
        with psycopg.connect() as c:image_id=c.execute("SELECT id FROM product_images WHERE product_id=%s",(product,)).fetchone()[0]
        self.assertEqual(get(guest,f"/media/{image_id}.jpg").status_code,404)
        self.assertEqual(post(admin,f"/staff/image/{image_id}/",{"approve":"yes"}).status_code,302)
        self.assertEqual(get(guest,f"/media/{image_id}.jpg").status_code,200)
        self.assertEqual(post(admin,f"/staff/product/{product}/translation/",{"locale":"fr","name":"Parfum test","description":"Description de test"}).status_code,302)
        self.assertEqual(get(guest,f"/l/fr/products/{key}/").status_code,404)
        self.assertEqual(post(admin,f"/staff/product/{product}/translation/",{"locale":"fr","name":"Parfum test","description":"Description de test","reviewer":"CI fixture","confirm":"yes"}).status_code,302)
        self.assertIn(b"Parfum test",get(guest,"/l/fr/shop/").data)
        self.assertEqual(get(guest,f"/l/fr/products/{key}/").status_code,200)
        self.assertEqual(post(buyer,"/account/favorite/",{"product_id":product}).status_code,302)
        self.assertIn(key.encode(),get(buyer,"/account/favorites/").data)
        self.assertIn(key.encode(),get(guest,"/compare/?p="+key).data)
        self.assertEqual(post(admin,f"/staff/enquiry/{eid}/quote/",{"shipping_minor":100,"tax_minor":0,"currency":"USD","confirm":"yes","freight_id":freight}).status_code,302)
        with psycopg.connect() as c:
            oid=c.execute("SELECT id FROM orders WHERE enquiry_id=%s",(eid,)).fetchone()[0]
            item,price=c.execute("SELECT id,unit_price_minor FROM order_items WHERE order_id=%s",(oid,)).fetchone()
            self.assertEqual(price,800)
        self.assertEqual(get(guest,f"/account/order/{oid}/").status_code,302)
        self.assertIn(b"1700",get(buyer,f"/account/order/{oid}/").data)
        self.assertEqual(post(buyer,f"/account/order/{oid}/accept/",{}).status_code,302)
        self.assertEqual(post(admin,f"/staff/order/{oid}/state/",{"state":"confirmed"}).status_code,302)
        self.assertEqual(post(admin,f"/staff/order/{oid}/state/",{"state":"confirmed"}).status_code,409)
        with psycopg.connect() as c:self.assertEqual(c.execute("SELECT available_qty FROM variants WHERE id=%s",(variant,)).fetchone()[0],8)
        with patch.dict(os.environ,{"STRIPE_TEST_KEY":"sk_test_ci_fixture","STRIPE_WEBHOOK_SECRET":"whsec_ci_fixture","PUBLIC_ORIGIN":"https://staging.example.invalid"}),patch("payments.create_session") as provider:
            provider.return_value={"livemode":False,"id":"cs_test_"+key,"url":"https://checkout.stripe.com/c/pay/cs_test_"+key,"amount_total":1700,"currency":"usd"}
            self.assertEqual(post(buyer,f"/account/order/{oid}/test-checkout/",{}).status_code,303)
            self.assertEqual(post(buyer,f"/account/order/{oid}/test-checkout/",{}).status_code,303)
            self.assertEqual(provider.call_count,1)
            with psycopg.connect() as c:attempt=c.execute("SELECT attempt_key FROM sandbox_checkouts WHERE order_id=%s",(oid,)).fetchone()[0]
            obj={"livemode":False,"id":"cs_test_"+key,"amount_total":1700,"currency":"usd","payment_status":"paid","metadata":{"order_id":str(oid),"attempt_key":str(attempt)}}
            payload=json.dumps({"livemode":False,"id":"evt_"+key,"type":"checkout.session.completed","data":{"object":obj}}).encode()
            stamp=str(int(time.time()))
            signature=hmac.new(b'whsec_ci_fixture',stamp.encode()+b'.'+payload,hashlib.sha256).hexdigest()
            self.assertEqual(guest.post("/webhooks/stripe-test/",data=payload,headers={"Stripe-Signature":"bad"}).status_code,400)
            for _ in range(2):
                self.assertEqual(guest.post("/webhooks/stripe-test/",data=payload,headers={"Stripe-Signature":"t="+stamp+",v1="+signature}).status_code,200)
            with psycopg.connect() as c:
                self.assertEqual(c.execute("SELECT status FROM sandbox_checkouts WHERE order_id=%s",(oid,)).fetchone()[0],"paid_test")
                self.assertEqual(c.execute("SELECT status FROM orders WHERE id=%s",(oid,)).fetchone()[0],"confirmed")
                self.assertEqual(c.execute("SELECT count(*) FROM payment_events WHERE event_id=%s",("evt_"+key,)).fetchone()[0],1)
        self.assertEqual(post(admin,f"/staff/order/{oid}/state/",{"state":"paid","reference":"CI reconciled","confirm":"yes"}).status_code,302)
        self.assertEqual(post(admin,f"/staff/order/{oid}/shipment/",{"carrier":"CI carrier","service":"CI fixture","tracking_number":key,"dispatch_date":date.today().isoformat(),"confirm":"yes"}).status_code,302)
        self.assertEqual(post(admin,f"/staff/order/{oid}/refund-record/",{"amount_minor":100,"reference":key,"reason":"CI fixture","confirm":"yes"}).status_code,302)
        self.assertEqual(post(admin,f"/staff/order/{oid}/refund-record/",{"amount_minor":1700,"reference":key+"-over","reason":"CI over-refund","confirm":"yes"}).status_code,409)
        self.assertEqual(post(admin,f"/staff/order/{oid}/state/",{"state":"fulfilled","reference":"CI dispatch","confirm":"yes"}).status_code,302)
        self.assertEqual(post(buyer,f"/account/review/{item}/",{"rating":5,"body":"CI fixture only"}).status_code,302)
        self.assertNotIn(b"CI fixture only",get(guest,f"/products/{key}/").data)
        with psycopg.connect() as c:rid=c.execute("SELECT id FROM reviews WHERE order_item_id=%s",(item,)).fetchone()[0]
        self.assertEqual(post(admin,f"/staff/review/{rid}/",{"publish":"yes"}).status_code,302)
        self.assertIn(b"CI fixture only",get(guest,f"/products/{key}/").data)
        self.assertEqual(post(admin,f"/staff/order/{oid}/points/",{"points":5,"confirm":"yes"}).status_code,302)
        self.assertEqual(post(admin,f"/staff/order/{oid}/points/",{"points":5,"confirm":"yes"}).status_code,409)
        with psycopg.connect() as c:self.assertEqual(c.execute("SELECT sum(points) FROM loyalty_ledger WHERE order_id=%s",(oid,)).fetchone()[0],5)
        self.assertEqual(get(buyer,"/account/rewards/").status_code,200)
        self.assertEqual(post(buyer,"/account/rewards/",{"points":4,"description":"CI reward"}).status_code,302)
        self.assertEqual(post(buyer,"/account/rewards/",{"points":2,"description":"CI exceeds available"}).status_code,409)
        with psycopg.connect() as c:redemption=c.execute("SELECT id FROM redemption_requests WHERE customer_id=%s",(cid,)).fetchone()[0]
        self.assertEqual(post(admin,f"/staff/reward/{redemption}/",{"status":"fulfilled","confirm":"yes"}).status_code,302)
        self.assertEqual(post(admin,f"/staff/reward/{redemption}/",{"status":"fulfilled","confirm":"yes"}).status_code,409)
        with psycopg.connect() as c:
            self.assertEqual(c.execute("SELECT sum(points) FROM loyalty_ledger WHERE customer_id=%s",(cid,)).fetchone()[0],1)
            self.assertEqual(c.execute("SELECT count(*) FROM country_registry").fetchone()[0],249)
        self.assertEqual(get(admin,f"/staff/order/{oid}/").status_code,200)
        with patch.dict(os.environ,{"PUBLIC_ORIGIN":"https://staging.example.invalid"}):
            r=get(guest,"/sitemap.xml");self.assertEqual(r.status_code,200)
            self.assertIn(("/products/"+key+"/").encode(),r.data)
            self.assertIn(("/l/fr/products/"+key+"/").encode(),r.data)
            self.assertIn(b'hreflang="fr"',get(guest,f"/products/{key}/").data)
            self.assertIn(b'hreflang="en"',get(guest,f"/l/fr/products/{key}/").data)
            self.assertEqual(r.headers["X-Robots-Tag"],"noindex, nofollow")
        self.assertEqual(get(guest,"/knowledge/").status_code,200)
        self.assertEqual(get(guest,"/markets/").status_code,200)
