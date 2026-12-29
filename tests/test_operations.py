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
        import re
        review=get(buyer,"/basket/")
        self.assertEqual(review.status_code,200)
        snapshot=re.search(r'name="snapshot" value="([a-f0-9]+)"',review.get_data(as_text=True))[1]
        self.assertEqual(post(buyer,"/basket/request/",{"destination":"CI","snapshot":"wrong"}).status_code,409)
        with buyer.session_transaction() as s:before=dict(s)
        for attempt in range(2):
            if attempt:
                with buyer.session_transaction() as s:s.update(before)
            r=post(buyer,"/basket/request/",{"destination":"CI destination","notes":"CI test","snapshot":snapshot})
            self.assertEqual(r.status_code,303)
            self.assertIn(b'Enquiry recorded',get(buyer,r.location).data)
        with psycopg.connect() as c:
            self.assertEqual(c.execute("SELECT count(*) FROM enquiries WHERE email=%s",(email,)).fetchone()[0],1)
            eid=c.execute("SELECT id FROM enquiries WHERE email=%s",(email,)).fetchone()[0]
            cid=c.execute("SELECT id FROM customers WHERE email=%s",(email,)).fetchone()[0]
        get(admin,"/staff/login/")
        self.assertEqual(post(admin,"/staff/login/",{"email":staff_email,"password":password}).status_code,302)
        self.assertEqual(get(admin,"/staff/").status_code,200)
        self.assertEqual(get(admin,f"/staff/enquiry/{eid}/").status_code,200)
        self.assertEqual(post(admin,f"/staff/enquiry/{eid}/quote/",{"shipping_minor":100,"tax_minor":0,"currency":"USD","confirm":"yes"}).status_code,409)
        self.assertEqual(get(buyer,f"/account/requests/{eid}/").status_code,403)
        self.assertEqual(post(admin,f"/staff/customer/{cid}/verify/",{"reference":"CI independent check fixture","confirm":"yes"}).status_code,302)
        from notify_enquiries import deliver_message
        from datetime import datetime,timezone
        start=datetime.now(timezone.utc)-timedelta(seconds=1)
        thread=f"/account/requests/{eid}/"
        team=f"/staff/enquiry/{eid}/messages/"
        self.assertEqual(post(buyer,thread,{"body":"Missing token"},False).status_code,400)
        self.assertEqual(post(buyer,thread,{"body":"Check <packs>"}).status_code,303)
        self.assertIn(str(eid).encode(),get(admin,"/staff/inbox/").data)
        self.assertIn(b'Check &lt;packs&gt;',get(admin,team).data)
        self.assertEqual(post(admin,team,{"body":"Packs checked"}).status_code,303)
        self.assertNotIn(str(eid).encode(),get(admin,"/staff/inbox/").data)
        self.assertIn(b'Packs checked',get(buyer,thread).data)
        with patch.dict(os.environ,SOURCING_INBOX=staff_email), patch('notify_enquiries.send_email') as sent:
            sent.side_effect=OSError('test mail unavailable')
            with self.assertRaises(OSError):deliver_message(start)
            sent.reset_mock()
            sent.side_effect=None
            self.assertTrue(deliver_message(start))
            self.assertTrue(deliver_message(start))
            self.assertFalse(deliver_message(start))
            self.assertEqual([call.args[0] for call in sent.call_args_list],[staff_email,email])
            self.assertIn(thread,sent.call_args.args[2])
            self.assertNotIn('Packs checked',sent.call_args.args[2])
        self.assertIn(b'hours to first response',get(admin,"/staff/").data)
        self.assertEqual(get(guest,thread).status_code,302)
        with psycopg.connect() as c:
            foreign=uuid.uuid4()
            c.execute("INSERT INTO enquiries(id,name,email,country,request) VALUES(%s,'Other','other@example.invalid','CI','Private')",(foreign,))
        self.assertEqual(get(buyer,f"/account/requests/{foreign}/").status_code,404)
        self.assertEqual(post(buyer,f"/account/requests/{foreign}/",{"body":"Wrong account"}).status_code,404)
        self.assertEqual(get(guest,"/staff/catalog/").status_code,302)
        for section in ('packs','documents','images'):
            result=get(admin,f"/staff/catalog/?section={section}&q={key}")
            self.assertEqual(result.status_code,200)
            if section!='images':self.assertIn(('Fixture '+key).encode(),result.data)
        with psycopg.connect() as c:
            version=c.execute("SELECT xmin::text FROM variants WHERE id=%s",(variant,)).fetchone()[0]
        edit={"price_minor":1000,"active":"yes","stock":10,"version":version}
        self.assertEqual(post(admin,f"/staff/pack/{variant}/",{**edit,"price_minor":0}).status_code,400)
        self.assertEqual(post(admin,f"/staff/product/{product}/variant/",
                              {**edit,"sku":key,"pack_label":"100 ml","currency":"ZZZ"}).status_code,400)
        self.assertEqual(post(admin,f"/staff/product/{product}/variant/",{**edit,"sku":key,"pack_label":"other","currency":"EUR"}).status_code,409)
        self.assertEqual(post(admin,f"/staff/pack/{variant}/",{**edit,"stock":12}).status_code,400)
        self.assertEqual(post(admin,f"/staff/pack/{variant}/",edit).status_code,302)
        self.assertEqual(post(admin,f"/staff/pack/{variant}/",edit).status_code,409)
        self.assertEqual(get(admin,f"/staff/document/{doc}/").status_code,200)
        verify=f"/staff/document/{doc}/verify/"
        self.assertEqual(post(admin,verify,{"confirm":"yes","expires_on":"2000-01-01"}).status_code,400)
        self.assertEqual(post(admin,verify,{"confirm":"yes","issued_on":"2020-01-01"}).status_code,302)
        self.assertEqual(post(admin,verify,{"withdraw":"yes"}).status_code,302)
        self.assertEqual(get(guest,f"/documents/{doc}/").status_code,404)
        self.assertEqual(post(admin,f"/staff/document/{doc}/verify/",{"confirm":"yes"}).status_code,302)
        self.assertEqual(get(guest,f"/documents/{doc}/").status_code,200)
        with psycopg.connect() as c:
            c.execute("UPDATE documents SET issued_on=current_date+1 WHERE id=%s",(doc,))
        self.assertEqual(get(guest,f"/documents/{doc}/").status_code,404)
        self.assertNotIn(f"/documents/{doc}/".encode(),get(guest,f"/compare/?p={key}").data)
        with psycopg.connect() as c:
            c.execute("UPDATE documents SET issued_on=current_date WHERE id=%s",(doc,))
        self.assertIn(f"/documents/{doc}/".encode(),get(guest,f"/compare/?p={key}").data)
        self.assertEqual(get(buyer,"/account/wholesale/").status_code,200)
        self.assertEqual(post(buyer,"/account/wholesale/",{"company":"CI company","application":"CI fixture"}).status_code,302)
        self.assertEqual(post(admin,f"/staff/wholesale/{cid}/",{"status":"approved","confirm":"yes"}).status_code,302)
        self.assertEqual(post(admin,f"/staff/enquiry/{eid}/freight/",{"carrier":"CI carrier","service":"Fixture","currency":"USD","amount_minor":100,"reference":"CI only","valid_until":(date.today()+timedelta(days=2)).isoformat(),"confirm":"yes"}).status_code,302)
        with psycopg.connect() as c:
            freight=c.execute("SELECT id FROM delivery_quotes WHERE enquiry_id=%s",(eid,)).fetchone()[0]
            co2=c.execute("SELECT co.id,d.slug,co.slug FROM collections co JOIN departments d ON d.id=co.department_id WHERE co.id<>%s ORDER BY co.id LIMIT 1",(co,)).fetchone()
        self.assertEqual(post(admin,f"/staff/product/{product}/collection/",{"collection_id":co2[0]}).status_code,302)
        self.assertIn(key.encode(),get(guest,f"/collections/{co2[1]}/{co2[2]}/").data)
        review_url=f"/staff/product/{product}/review/"
        self.assertEqual(get(guest,review_url).status_code,302)
        for section in ("packs","documents","images","specs"):
            screen=get(admin,review_url+"?section="+section)
            self.assertEqual(screen.status_code,200)
            self.assertIn(b"Primary collection",screen.data)
            self.assertIn(b"Remove from",screen.data)
        with psycopg.connect() as c:
            member_version=c.execute("SELECT xmin::text FROM product_collections WHERE product_id=%s AND collection_id=%s",(product,co2[0])).fetchone()[0]
        unlink=f"/staff/product/{product}/collection/{co2[0]}/remove/"
        self.assertEqual(post(admin,f"/staff/product/{product}/collection/{co}/remove/",{"version":member_version}).status_code,409)
        self.assertEqual(post(admin,unlink,{"version":member_version},False).status_code,400)
        self.assertEqual(post(admin,unlink,{"version":member_version}).status_code,303)
        self.assertNotIn(b"Remove from",get(admin,review_url).data)
        self.assertEqual(post(admin,f"/staff/product/{product}/collection/",{"collection_id":co2[0]}).status_code,302)
        self.assertEqual(post(admin,unlink,{"version":member_version}).status_code,409)
        spec_url=f"/staff/product/{product}/spec/"
        spec_args={"label":"CI specification","value":"fixture only","document_id":doc}
        self.assertEqual(post(admin,spec_url,spec_args).status_code,400)
        self.assertEqual(post(admin,spec_url,{**spec_args,"confirm":"yes"}).status_code,302)
        self.assertEqual(post(admin,spec_url,{**spec_args,"confirm":"yes"}).status_code,409)
        self.assertIn(b"CI specification",get(guest,f"/products/{key}/").data)
        with psycopg.connect() as c:
            sid,version,reviewer=c.execute("SELECT id,xmin::text,reviewed_by FROM product_specs WHERE product_id=%s",(product,)).fetchone()
        self.assertEqual(reviewer,staff)
        spec_review=f"{spec_url}{sid}/review/"
        self.assertEqual(post(guest,spec_review,{"action":"withdraw","version":version}).status_code,302)
        self.assertEqual(post(admin,spec_review,{"action":"withdraw","version":version}).status_code,303)
        self.assertEqual(post(admin,spec_review,{"action":"approve","version":version,"confirm":"yes"}).status_code,409)
        self.assertNotIn(b"CI specification",get(guest,f"/products/{key}/").data)
        with psycopg.connect() as c:
            version=c.execute("SELECT xmin::text FROM product_specs WHERE id=%s",(sid,)).fetchone()[0]
            c.execute("UPDATE documents SET issued_on=current_date-2,expires_on=current_date-1 WHERE id=%s",(doc,))
        self.assertEqual(post(admin,spec_review,{"action":"approve","version":version,"confirm":"yes"}).status_code,409)
        document_queue=review_url+"?section=documents&validity="
        self.assertIn(b"Expired",get(admin,document_queue+"expired").data)
        with psycopg.connect() as c:c.execute("UPDATE documents SET expires_on=current_date+10 WHERE id=%s",(doc,))
        self.assertIn(b"Due within 30 days",get(admin,document_queue+"expiring").data)
        self.assertIn(b"No matching records",get(admin,document_queue+"expired").data)
        self.assertEqual(get(admin,document_queue+"invalid").status_code,400)
        self.assertEqual(post(admin,spec_review,{"action":"approve","version":version,"confirm":"yes"}).status_code,303)
        self.assertIn(b"CI specification",get(guest,f"/products/{key}/").data)
        with psycopg.connect() as c:
            c.execute("UPDATE documents SET issued_on=current_date-2,expires_on=current_date-1 WHERE id=%s",(doc,))
        self.assertNotIn(b"CI specification",get(guest,f"/products/{key}/").data)
        with psycopg.connect() as c:c.execute("UPDATE documents SET expires_on=NULL WHERE id=%s",(doc,))
        with tempfile.TemporaryDirectory() as tmp:
            photo=Path(tmp)/"fixture.png";Image.new('RGB',(32,32),(20,60,80)).save(photo)
            attach_image(key,"CI fixture image",str(photo))
        with psycopg.connect() as c:image_id=c.execute("SELECT id FROM product_images WHERE product_id=%s",(product,)).fetchone()[0]
        self.assertEqual(get(guest,f"/media/{image_id}.jpg").status_code,404)
        def current_version():
            with psycopg.connect() as c:
                return c.execute("SELECT xmin::text FROM product_images WHERE id=%s",(image_id,)).fetchone()[0]
        original=current_version()
        self.assertEqual(get(admin,f"/staff/image/{image_id}/?thumbnail=1").status_code,200)
        self.assertIn(b"Photo description",get(admin,review_url+"?section=images").data)
        photo_url=f"/staff/product/{product}/photo/{image_id}/"
        photo_args=dict(alt_text="Updated pack image",sort_order=5,version=original,confirm="yes")
        self.assertEqual(post(admin,photo_url,photo_args).status_code,303)
        self.assertEqual(post(admin,photo_url,photo_args).status_code,409)
        self.assertEqual(get(guest,f"/media/{image_id}.jpg").status_code,404)
        self.assertEqual(post(admin,f"/staff/image/{image_id}/",{"approve":"yes","version":original}).status_code,409)
        self.assertEqual(post(admin,f"/staff/image/{image_id}/",{"approve":"yes","version":current_version()}).status_code,302)
        self.assertIn(b"Updated pack image",get(guest,f"/products/{key}/").data)
        self.assertEqual(get(guest,f"/media/{image_id}.jpg").status_code,200)
        for size in [96,320,640,1200]:
            target=f"/media/{image_id}/{size}.jpg"
            pic=get(guest,target)
            self.assertEqual(pic.status_code,200)
            self.assertTrue(pic.data.startswith(b'\xff\xd8'))
            self.assertEqual(guest.get(target,headers={'If-None-Match':pic.headers['ETag']}).status_code,304)
        self.assertEqual(get(guest,f"/media/{image_id}/888.jpg").status_code,404)
        translation_url=f"/staff/product/{product}/translation/"
        editor=f"/staff/product/{product}/translations/?lang=fr"
        self.assertEqual(get(guest,editor).status_code,302)
        queue=f"/staff/readiness/translations/?lang=fr&q={key}"
        self.assertEqual(get(guest,queue).status_code,302)
        self.assertEqual(get(admin,queue.replace('lang=fr','lang=xx')).status_code,404)
        self.assertIn(b'Translation missing',get(admin,queue).data)
        def translation_form():
            result=get(admin,editor)
            self.assertEqual(result.status_code,200)
            return re.search(r'name="revision" value="([^"]+)"',result.get_data(as_text=True))[1]
        data=dict(locale="fr",name="Parfum test",description="Description de test",revision=translation_form())
        self.assertEqual(post(admin,translation_url,data).status_code,302)
        self.assertEqual(get(guest,f"/l/fr/products/{key}/").status_code,404)
        self.assertIn(b'Translation draft',get(admin,queue).data)
        self.assertEqual(post(admin,translation_url,data).status_code,409)
        data.update(revision=translation_form(),confirm='yes')
        self.assertEqual(post(admin,translation_url,data).status_code,400)
        data['reviewer']='CI fixture'
        self.assertEqual(post(admin,translation_url,data).status_code,302)
        self.assertIn(b'No products match',get(admin,queue).data)
        self.assertIn(b'Translation reviewed',get(admin,queue+'&state=reviewed').data)
        self.assertIn(b'1 of 19 translations reviewed',get(admin,editor).data)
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
            tier_version=c.execute("SELECT xmin::text FROM wholesale_tiers WHERE variant_id=%s AND minimum_qty=2",(variant,)).fetchone()[0]
        tiers='/staff/variant/tier/'
        update={"variant_id":variant,"minimum_qty":2,"price_minor":800}
        self.assertIn(b'Retire price',get(admin,f'/staff/catalog/?q={key}').data)
        self.assertEqual(post(admin,tiers,update).status_code,409)
        self.assertEqual(post(admin,tiers,{**update,'version':tier_version,'retire':'yes'}).status_code,302)
        self.assertEqual(post(admin,tiers,{**update,'version':tier_version}).status_code,409)
        self.assertNotIn(b'Retire price',get(admin,f'/staff/catalog/?q={key}').data)
        self.assertEqual(post(admin,tiers,update).status_code,302)
        with psycopg.connect() as c:
            c.execute("UPDATE variants SET pack_label='changed size' WHERE id=%s",(variant,))
        from notify_enquiries import deliver_quote,drain
        with patch('notify_enquiries.send_email') as mail:
            self.assertFalse(deliver_quote(start))
            mail.assert_not_called()
        blocked=get(buyer,f"/account/order/{oid}/")
        self.assertIn(b"replacement quotation",blocked.data)
        self.assertNotIn(b"Accept quotation",blocked.data)
        self.assertIn(b"100g",get(buyer,f"/account/order/{oid}/print/").data)
        self.assertEqual(post(buyer,f"/account/order/{oid}/accept/",{}).status_code,409)
        with psycopg.connect() as c:c.execute("UPDATE variants SET pack_label='100g' WHERE id=%s",(variant,))
        self.assertEqual(get(guest,f"/account/order/{oid}/").status_code,302)
        with patch('notify_enquiries.send_email') as mail:
            mail.side_effect=OSError('offline')
            later=[]
            self.assertEqual(drain([('quotes',deliver_quote),('next',lambda *args:later.append(True))],start),1)
            self.assertEqual(later,[True])
            self.assertEqual(mail.call_count,1)
            mail.side_effect=None
            self.assertTrue(deliver_quote(start))
            self.assertFalse(deliver_quote(start))
            self.assertEqual(mail.call_args.args[0],email)
            self.assertIn(f"/account/order/{oid}/",mail.call_args.args[2])
            self.assertNotIn(key,mail.call_args.args[2])
        self.assertIn(b"USD 17.00",get(buyer,f"/account/order/{oid}/").data)
        self.assertIn(b"1700",get(buyer,f"/account/order/{oid}/").data)
        with psycopg.connect() as c:
            c.execute("UPDATE orders SET quote_expires_at=now()-interval '1 minute' WHERE id=%s",(oid,))
        expired=get(buyer,f"/account/order/{oid}/")
        self.assertIn(b'quotation has expired',expired.data)
        self.assertNotIn(b'Accept quotation',expired.data)
        self.assertEqual(post(buyer,f"/account/order/{oid}/accept/",{}).status_code,409)
        with psycopg.connect() as c:
            c.execute("UPDATE orders SET quote_expires_at=now()+interval '1 day' WHERE id=%s",(oid,))
        self.assertEqual(post(buyer,f"/account/order/{oid}/accept/",{}).status_code,302)
        self.assertEqual(post(admin,f"/staff/order/{oid}/state/",{"state":"confirmed"}).status_code,302)
        self.assertEqual(post(admin,f"/staff/order/{oid}/state/",{"state":"confirmed"}).status_code,409)
        with psycopg.connect() as c:self.assertEqual(c.execute("SELECT available_qty FROM variants WHERE id=%s",(variant,)).fetchone()[0],8)
        with patch.dict(os.environ,{"STRIPE_TEST_KEY":"sk_test_ci_fixture","STRIPE_WEBHOOK_SECRET":"whsec_ci_fixture","PUBLIC_ORIGIN":"https://staging.example.invalid"}),patch("payments.create_session") as provider:
            self.assertEqual(post(buyer,f"/account/order/{oid}/test-checkout/",{}).status_code,503)
            provider.assert_not_called()
            self.assertEqual(guest.post("/webhooks/stripe-test/",data=b'{}').status_code,503)
            with psycopg.connect() as c:
                self.assertEqual(c.execute("SELECT count(*) FROM sandbox_checkouts WHERE order_id=%s",(oid,)).fetchone()[0],0)
                self.assertEqual(c.execute("SELECT status FROM orders WHERE id=%s",(oid,)).fetchone()[0],"confirmed")
            # Isolated replay coverage, with a fake provider and no network calls.
            with patch("payments.enabled",return_value=True):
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
        invoice_path=f"/staff/order/{oid}/invoice/"
        invoice=dict(reference="INV-"+key,issued_on=date.today().isoformat(),currency="USD",
                     tax_minor=0,total_minor=1700,action="record",confirm="yes")
        self.assertEqual(post(buyer,invoice_path,invoice).status_code,302)
        self.assertEqual(post(admin,invoice_path,{**invoice,"total_minor":1701}).status_code,409)
        self.assertEqual(post(admin,invoice_path,{**invoice,"tax_minor":1}).status_code,409)
        self.assertEqual(post(admin,invoice_path,invoice).status_code,303)
        self.assertEqual(post(admin,invoice_path,invoice).status_code,409)
        self.assertIn(invoice["reference"].encode(),get(buyer,f"/account/order/{oid}/print/").data)
        with psycopg.connect() as c:
            iid=c.execute("SELECT id FROM invoice_records WHERE order_id=%s",(oid,)).fetchone()[0]
        void=dict(action="void",invoice_id=iid,reference="CANCEL-"+key,confirm="yes")
        self.assertEqual(post(admin,invoice_path,void).status_code,303)
        self.assertEqual(post(admin,invoice_path,void).status_code,409)
        self.assertEqual(post(admin,invoice_path,{**invoice,"reference":"NEW-"+key}).status_code,303)
        self.assertEqual(post(admin,f"/staff/order/{oid}/shipment/",{"carrier":"CI carrier","service":"CI fixture","tracking_number":key,"dispatch_date":date.today().isoformat(),"confirm":"yes"}).status_code,302)
        self.assertEqual(post(admin,f"/staff/order/{oid}/refund-record/",{"amount_minor":100,"reference":key,"reason":"CI fixture","confirm":"yes"}).status_code,302)
        self.assertEqual(get(buyer,"/staff/reconciliation/").status_code,302)
        self.assertIn(b"USD 16.00",get(admin,"/staff/reconciliation/").data)
        export=get(admin,"/staff/reconciliation/?format=json")
        self.assertEqual(export.headers['Cache-Control'],'no-store')
        record=next(r for r in export.json["records"] if r["id"]==str(oid))
        self.assertEqual((record["invoice"],int(record["net"]),record["shipment_count"]),("NEW-"+key,1600,1))
        self.assertNotIn(email.encode(),export.data)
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

        # Procurement: real-world actions are fixture records in the disposable DB.
        self.assertEqual(get(guest,"/staff/procurement/").status_code,302)
        self.assertEqual(get(admin,"/staff/procurement/").status_code,200)
        self.assertEqual(post(admin,"/staff/supplier/",{"name":"CI supplier","reference":key,"country":"US","role":"manufacturer"}).status_code,302)
        with psycopg.connect() as c:supplier_id=c.execute("SELECT id FROM suppliers WHERE reference=%s",(key,)).fetchone()[0]
        self.assertEqual(post(admin,f"/staff/supplier/{supplier_id}/review/",{"state":"approved","notes":"CI identity fixture","confirm":"yes"}).status_code,302)
        self.assertEqual(post(admin,"/staff/supplier/offer/",{"supplier_id":supplier_id,"variant_id":variant,"supplier_sku":key,"currency":"USD","cost":300,"minimum":3,"lead_days":5,"valid_until":(date.today()+timedelta(days=2)).isoformat()}).status_code,302)
        with psycopg.connect() as c:offer_id=c.execute("SELECT id FROM supplier_offers WHERE supplier_id=%s",(supplier_id,)).fetchone()[0]
        self.assertEqual(post(admin,"/staff/purchase/",{"supplier_id":supplier_id,"currency":"USD"}).status_code,302)
        with psycopg.connect() as c:po=c.execute("SELECT id FROM purchase_orders WHERE supplier_id=%s",(supplier_id,)).fetchone()[0]
        self.assertEqual(get(admin,f"/staff/purchase/{po}/").status_code,200)
        self.assertEqual(post(admin,f"/staff/purchase/{po}/line/",{"offer_id":offer_id,"quantity":2}).status_code,409)
        self.assertEqual(post(admin,f"/staff/purchase/{po}/line/",{"offer_id":offer_id,"quantity":5}).status_code,302)
        issue={"state":"issued","reference":"CI external PO","confirm":"yes"}
        with psycopg.connect() as c:
            self.assertEqual(c.execute("SELECT source_offer_id FROM purchase_items WHERE po_id=%s",(po,)).fetchone()[0],offer_id)
            c.execute("UPDATE supplier_offers SET unit_cost_minor=301 WHERE id=%s",(offer_id,))
        self.assertEqual(post(admin,f"/staff/purchase/{po}/state/",issue).status_code,409)
        with psycopg.connect() as c:
            c.execute("UPDATE supplier_offers SET unit_cost_minor=300,valid_until=current_date-1 WHERE id=%s",(offer_id,))
        self.assertEqual(post(admin,f"/staff/purchase/{po}/state/",issue).status_code,409)
        with psycopg.connect() as c:
            c.execute("UPDATE supplier_offers SET valid_until=current_date+1 WHERE id=%s",(offer_id,))
            c.execute("UPDATE purchase_items SET source_offer_id=NULL WHERE po_id=%s",(po,))
        self.assertEqual(post(admin,f"/staff/purchase/{po}/state/",issue).status_code,409)
        self.assertEqual(post(admin,f"/staff/purchase/{po}/line/",{"offer_id":offer_id,"quantity":5}).status_code,302)
        self.assertEqual(post(admin,f"/staff/purchase/{po}/state/",issue).status_code,302)
        with psycopg.connect() as c:
            pi=c.execute("SELECT id FROM purchase_items WHERE po_id=%s",(po,)).fetchone()[0]
            before=c.execute("SELECT available_qty FROM variants WHERE id=%s",(variant,)).fetchone()[0]
        receipt={"item_id":pi,"quantity":2,"lot":"CI lot","receipt_reference":key+"-receipt","confirm":"yes"}
        self.assertEqual(post(admin,f"/staff/purchase/{po}/receive/",receipt).status_code,302)
        self.assertEqual(post(admin,f"/staff/purchase/{po}/receive/",receipt).status_code,409)
        self.assertEqual(post(admin,f"/staff/purchase/{po}/receive/",dict(receipt,quantity=4,receipt_reference=key+"-over")).status_code,409)
        self.assertEqual(post(admin,f"/staff/purchase/{po}/receive/",dict(receipt,quantity=3,receipt_reference=key+"-final")).status_code,302)
        with psycopg.connect() as c:
            self.assertEqual(c.execute("SELECT available_qty FROM variants WHERE id=%s",(variant,)).fetchone()[0],before+5)
            self.assertEqual(c.execute("SELECT status FROM purchase_orders WHERE id=%s",(po,)).fetchone()[0],"received")
            self.assertEqual(c.execute("SELECT count(*) FROM inventory_movements WHERE variant_id=%s AND reason='purchase_receipt'",(variant,)).fetchone()[0],2)
        # Private formula access, revisions and deterministic scaling.
        self.assertEqual(get(buyer,"/account/formulas/").status_code,200)
        self.assertEqual(post(buyer,"/account/formulas/",{"title":"CI formula","application":"Fixture","components":"Alpha | 25\nBeta | 75"}).status_code,302)
        with psycopg.connect() as c:formula=c.execute("SELECT id FROM formulas WHERE customer_id=%s",(cid,)).fetchone()[0]
        self.assertIn(b"50.000000",get(buyer,f"/account/formula/{formula}/?target=200").data)
        self.assertEqual(get(guest,f"/account/formula/{formula}/").status_code,302)
        outsider=app.test_client();get(outsider,"/account/")
        self.assertEqual(post(outsider,"/account/",{"mode":"register","name":"CI outsider","email":"other-"+email,"password":password}).status_code,302)
        self.assertEqual(get(outsider,f"/account/formula/{formula}/").status_code,404)
        self.assertEqual(post(buyer,f"/account/formula/{formula}/",{"components":"Alpha | 30\nBeta | 70"}).status_code,302)
        self.assertIn(b"Version 2",get(buyer,f"/account/formula/{formula}/").data)
        # IFRA document comparison: fixture limits only, never production values.
        with psycopg.connect() as c:
            ifra_doc=c.execute("INSERT INTO documents(product_id,kind,revision,issuer,storage_key,sha256,content,verified_at) VALUES(%s,'IFRA','CI','CI fixture','ci.pdf',%s,%s,now()) RETURNING id",(product,'b'*64,b'%PDF-1.4 CI only')).fetchone()[0]
        self.assertEqual(get(admin,"/staff/ifra/").status_code,200)
        self.assertEqual(post(admin,"/staff/ifra/",{"document_id":ifra_doc,"category":"5A","amendment":"CI fixture","maximum":"2.5","confirm":"yes"}).status_code,302)
        self.assertIn(b"Above the recorded",get(guest,"/tools/ifra-check/?product="+key+"&category=5A&proposed=3").data)
        self.assertIn(b"not a safety or compliance approval",get(guest,"/tools/ifra-check/?product="+key+"&category=5A&proposed=1").data)
        self.assertIn(b"No unambiguous",get(guest,"/tools/ifra-check/?product="+key+"&category=4&proposed=1").data)
        # Exact tested combination retrieval; no approximation for a different diameter.
        with psycopg.connect() as c:
            vs=[]
            for dept,suffix in [('wax','wax'),('wicks-and-tools','wick'),('containers','vessel')]:
                collection=c.execute("SELECT co.id FROM collections co JOIN departments d ON d.id=co.department_id WHERE d.slug=%s ORDER BY co.id LIMIT 1",(dept,)).fetchone()[0]
                p=c.execute("INSERT INTO products(slug,name,collection_id,state) VALUES(%s,%s,%s,'approved') RETURNING id",(key+'-'+suffix,'CI '+suffix,collection)).fetchone()[0]
                vs.append(c.execute("INSERT INTO variants(product_id,sku,pack_label,active) VALUES(%s,%s,'CI pack',true) RETURNING id",(p,key+'-'+suffix)).fetchone()[0])
            evidence=c.execute("INSERT INTO documents(product_id,kind,revision,issuer,storage_key,sha256,content,verified_at) SELECT product_id,'TEST','CI','CI fixture','ci.pdf',%s,%s,now() FROM variants WHERE id=%s RETURNING id",('c'*64,b'%PDF-1.4 CI only',vs[0])).fetchone()[0]
        with psycopg.connect() as c:
            c.execute("UPDATE variants SET currency=NULL,price_minor=NULL WHERE id=%s",(vs[0],))
            initial=c.execute("SELECT xmin::text FROM variants WHERE id=%s",(vs[0],)).fetchone()[0]
        first={"version":initial,"stock":0,"active":"yes","price_minor":123,"currency":"aed"}
        self.assertEqual(post(admin,f"/staff/pack/{vs[0]}/",first).status_code,302)
        with psycopg.connect() as c:
            self.assertEqual(c.execute("SELECT currency FROM variants WHERE id=%s",(vs[0],)).fetchone()[0],'AED')
        self.assertEqual(get(admin,"/staff/candle-combinations/").status_code,200)
        self.assertEqual(post(admin,"/staff/candle-combinations/",{"wax_id":vs[0],"wick_id":vs[1],"vessel_id":vs[2],"fragrance_id":0,"diameter":"70","percentage":"0","document_id":evidence,"method":"CI method","observations":"CI combination fixture","confirm":"yes"}).status_code,302)
        self.assertIn(b"CI combination fixture",get(guest,"/tools/wick-selector/?wax="+key+"-wax&diameter=70").data)
        self.assertNotIn(b"CI combination fixture",get(guest,"/tools/wick-selector/?wax="+key+"-wax&diameter=71").data)

        with psycopg.connect() as c:
            c.execute("UPDATE documents SET issued_on=current_date+1 WHERE id IN (%s,%s)",(ifra_doc,evidence))
        self.assertNotIn(b"CI combination fixture",get(guest,"/tools/wick-selector/?wax="+key+"-wax&diameter=70").data)
        self.assertIn(b"No unambiguous",get(guest,"/tools/ifra-check/?product="+key+"&category=5A&proposed=3").data)
        with psycopg.connect() as c:
            c.execute("UPDATE documents SET issued_on=current_date WHERE id IN (%s,%s)",(ifra_doc,evidence))
        # Discovery filters use current approved inventory and evidence, not synthetic suitability.
        self.assertIn(key.encode(),get(guest,"/finder/?q="+key+"&available=1&evidence=1").data)
        self.assertNotIn(("/products/"+key+"/").encode(),get(guest,"/finder/?q="+key+"&application=not-a-tested-application").data)

        self.assertEqual(get(buyer,f"/account/order/{oid}/print/").status_code,200)
        self.assertIn(b"Not a tax invoice",get(admin,f"/staff/order/{oid}/print/").data)
        self.assertEqual(get(outsider,f"/account/order/{oid}/print/").status_code,403)
        self.assertEqual(get(outsider,f"/account/formula/{formula}/export/").status_code,404)
        export=get(buyer,f"/account/formula/{formula}/export/")
        self.assertEqual(export.status_code,200)
        self.assertEqual(len(export.json['versions']),2)
        self.assertIn('no-store',export.headers['Cache-Control'])
        get(outsider,"/account/formulas/")
        get(buyer,f"/account/formula/{formula}/")
        self.assertEqual(post(outsider,f"/account/formula/{formula}/delete/",{"confirm":"yes"}).status_code,404)
        self.assertEqual(post(buyer,f"/account/formula/{formula}/delete/",{"confirm":"no"}).status_code,400)
        self.assertEqual(post(buyer,f"/account/formula/{formula}/",{"action":"archive"}).status_code,302)
        self.assertIn(b"CI formula",get(buyer,"/account/formulas/?archived=1").data)
        self.assertEqual(get(buyer,f"/account/formula/{formula}/export/").status_code,200)
        self.assertEqual(post(buyer,f"/account/formula/{formula}/",{"components":"Alpha | 50"}).status_code,409)
        self.assertEqual(post(buyer,f"/account/formula/{formula}/",{"action":"restore"}).status_code,302)
        self.assertEqual(post(buyer,f"/account/formula/{formula}/delete/",{"confirm":"yes"}).status_code,303)
        self.assertEqual(get(buyer,f"/account/formula/{formula}/export/").status_code,404)
        with psycopg.connect() as c:
            self.assertEqual(c.execute("SELECT count(*) FROM formula_versions WHERE formula_id=%s",(formula,)).fetchone()[0],0)
            self.assertEqual(c.execute("SELECT count(*) FROM formulas WHERE id=%s",(formula,)).fetchone()[0],0)


        # Bulk SKU ordering is atomic; invalid lines do not change existing basket.
        get(buyer,"/quick-order/")
        self.assertEqual(post(buyer,"/basket/bulk/",{"lines":key+" | 2\nunknown-ci-sku | 1"}).status_code,409)
        with buyer.session_transaction() as sess:self.assertFalse(sess.get("basket"))
        self.assertEqual(post(buyer,"/basket/bulk/",{"lines":key+" | 2\n"+key+" | 3"}).status_code,302)
        with buyer.session_transaction() as sess:self.assertEqual(sess["basket"][str(variant)],5)
        self.assertEqual(post(buyer,"/basket/update/",{"variant_id":variant,"quantity":4}).status_code,302)
        self.assertIn(b"Quotation summary",get(buyer,"/basket/").data)
        with psycopg.connect() as c:c.execute("UPDATE variants SET active=false WHERE id=%s",(variant,))
        self.assertIn(b"no longer available",get(buyer,"/basket/").data)
        self.assertEqual(post(buyer,"/basket/clear-unavailable/",{}).status_code,302)
        with buyer.session_transaction() as sess:self.assertEqual(sess["basket"],{})
        with psycopg.connect() as c:c.execute("UPDATE variants SET active=true WHERE id=%s",(variant,))
        self.assertIn(b"Email verified",get(buyer,"/account/").data)

        # General enquiry can be populated and quoted; cancellation preserves historical price snapshots.
        contact=app.test_client();get(contact,"/contact/")
        with contact.session_transaction() as sess:contact_token=sess["enquiry_tokens"][-1]
        r=contact.post("/contact/",data={"csrf":contact_token,"name":"CI buyer","email":email.upper(),"country":"CI destination","request":"Additional sourcing request"},base_url="https://localhost")
        self.assertEqual(r.status_code,303)
        self.assertIn(b"Enquiry recorded",get(contact,r.location).data)
        with psycopg.connect() as c:
            eid2=c.execute("SELECT id FROM enquiries WHERE email=%s AND id<>%s ORDER BY created_at DESC LIMIT 1",(email,eid)).fetchone()[0]
        self.assertEqual(get(admin,f"/staff/enquiry/{eid2}/").status_code,200)
        self.assertEqual(post(admin,f"/staff/enquiry/{eid2}/line/",{"sku":key,"quantity":3}).status_code,302)
        self.assertEqual(post(admin,f"/staff/enquiry/{eid2}/line/remove/",{"variant_id":variant}).status_code,302)
        self.assertEqual(post(admin,f"/staff/enquiry/{eid2}/line/",{"sku":key,"quantity":2}).status_code,302)
        self.assertEqual(post(admin,f"/staff/enquiry/{eid2}/freight/",{"carrier":"CI carrier","service":"Fixture","currency":"USD","amount_minor":100,"reference":"CI expiry","valid_until":(date.today()+timedelta(days=1)).isoformat(),"confirm":"yes"}).status_code,302)
        with psycopg.connect() as c:freight2=c.execute("SELECT id FROM delivery_quotes WHERE enquiry_id=%s",(eid2,)).fetchone()[0]
        quote_args={"shipping_minor":100,"tax_minor":0,"currency":"USD","confirm":"yes","freight_id":freight2}
        self.assertEqual(post(admin,f"/staff/enquiry/{eid2}/quote/",quote_args).status_code,302)
        with psycopg.connect() as c:
            old=c.execute("SELECT id FROM orders WHERE enquiry_id=%s AND freight_quote_id=%s AND quote_expires_at<=now()+interval '2 days'",(eid2,freight2)).fetchone()[0]
        self.assertEqual(post(admin,f"/staff/enquiry/{eid2}/line/",{"sku":key,"quantity":3}).status_code,409)
        self.assertEqual(post(admin,f"/staff/enquiry/{eid2}/quote/",quote_args).status_code,409)
        self.assertEqual(post(admin,f"/staff/order/{old}/state/",{"state":"cancelled"}).status_code,302)
        self.assertEqual(post(admin,f"/staff/enquiry/{eid2}/line/",{"sku":key,"quantity":3}).status_code,302)
        self.assertEqual(post(admin,f"/staff/enquiry/{eid2}/quote/",quote_args).status_code,302)
        with psycopg.connect() as c:
            self.assertEqual(c.execute("SELECT count(*) FROM orders WHERE enquiry_id=%s",(eid2,)).fetchone()[0],2)
            self.assertEqual(c.execute("SELECT quantity FROM order_items WHERE order_id=%s",(old,)).fetchone()[0],2)
            self.assertEqual(c.execute("SELECT i.quantity FROM order_items i JOIN orders o ON o.id=i.order_id WHERE o.enquiry_id=%s AND o.status='draft'",(eid2,)).fetchone()[0],3)
        self.assertIn(str(old).encode(),get(admin,f"/staff/enquiry/{eid2}/").data)

        self.assertEqual(get(guest,"/staff/readiness/").status_code,302)
        self.assertIn(b"Product review",get(admin,"/staff/readiness/").data)
        self.assertIn(key.encode(),get(admin,"/staff/readiness/?q="+key).data)
        for export in ("packs.json","editorial.csv"):
            url="/staff/readiness/"+export
            self.assertEqual(get(guest,url).status_code,302)
            result=get(admin,url)
            self.assertEqual(result.status_code,200)
            self.assertIn("no-store",result.headers["Cache-Control"])
            if export=="packs.json":
                self.assertLessEqual(len(result.json["items"]),100)
                self.assertIn("failed_applications",result.json["items"][0])
                self.assertEqual(get(admin,url+"?offset=2").status_code,404)
            else:
                self.assertIn(b"/market-guides/sg/",result.data)
                self.assertIn(b"sha256",result.data)
        # A verified buyer can follow guest and basket enquiries without a public lookup.
        self.assertIn(str(eid2).encode(),get(buyer,"/account/requests/").data)
        self.assertEqual(get(outsider,"/account/requests/").status_code,403)
        self.assertEqual(get(guest,"/contact/received/").status_code,404)
        self.assertEqual(post(buyer,f"/account/order/{oid}/reorder/",{}).status_code,303)
        with buyer.session_transaction() as s:self.assertEqual(s["basket"][str(variant)],2)
        self.assertEqual(post(buyer,f"/account/order/{oid}/return/",{"reason":"Damaged pack"}).status_code,303)
        self.assertEqual(post(buyer,f"/account/order/{oid}/return/",{"reason":"Duplicate"}).status_code,303)
        with psycopg.connect() as c:
            cases=c.execute("SELECT id FROM return_requests WHERE order_id=%s",(oid,)).fetchall()
            self.assertEqual(len(cases),1)
            c.execute("UPDATE variants SET available_qty=0 WHERE id=%s",(variant,))
        self.assertIn(str(oid).encode(),get(admin,"/staff/returns/").data)
        path=f"/staff/returns/{cases[0][0]}/"
        self.assertEqual(post(admin,path,{"status":"closed","reply":"Too soon"}).status_code,409)
        self.assertEqual(post(admin,path,{"status":"reviewing","reply":"Please confirm batch"}).status_code,303)
        self.assertIn(b"Please confirm batch",get(buyer,f"/account/order/{oid}/").data)
        self.assertEqual(post(buyer,f"/account/watch/{variant}/",{"action":"start"}).status_code,303)
        self.assertIn(key.encode(),get(buyer,"/account/watches/").data)
        from notify_enquiries import deliver_stock
        with patch("notify_enquiries.send_email") as mail:
            self.assertFalse(deliver_stock(date.today()-timedelta(days=1)))
            with psycopg.connect() as c:c.execute("UPDATE variants SET available_qty=1 WHERE id=%s",(variant,))
            self.assertTrue(deliver_stock(date.today()-timedelta(days=1)))
            self.assertFalse(deliver_stock(date.today()-timedelta(days=1)))
            mail.assert_called_once()
        self.assertEqual(post(buyer,f"/account/watch/{variant}/",{"action":"stop"}).status_code,303)
        self.assertNotIn(key.encode(),get(buyer,"/account/watches/").data)
