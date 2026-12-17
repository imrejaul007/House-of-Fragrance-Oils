import os
import uuid
import unittest
from unittest.mock import patch
from werkzeug.exceptions import Conflict
from app import app
import live_checkout as lc

class LiveCheckout(unittest.TestCase):
    def test_disabled_without_public_mode(self):
        with patch.dict(os.environ,PUBLIC_SITE="0",ENABLE_STRIPE_LIVE_CHECKOUT="1",STRIPE_LIVE_KEY="sk_live_fixture",STRIPE_LIVE_WEBHOOK_SECRET="whsec_fixture",PUBLIC_ORIGIN="https://localhost"):
            self.assertFalse(lc.enabled())

    def test_provider_response_boundary(self):
        row=dict(order_id=uuid.uuid4(),attempt_key=uuid.uuid4(),amount_minor=30000,currency="USD",expires_unix=10000)
        obj=dict(livemode=True,mode="payment",status="open",id="cs_live_fixture",amount_total=30000,currency="usd",expires_at=10000,
                 metadata=dict(order_id=str(row["order_id"]),attempt_key=str(row["attempt_key"])),url="https://checkout.stripe.com/c/pay/fixture")
        self.assertEqual(lc.checkout_url(obj,row),obj["url"])
        for change in (dict(livemode=False),dict(amount_total=30001),dict(currency="eur"),dict(url="https://checkout.stripe.com.example.invalid"),dict(url="https://user@checkout.stripe.com/"),dict(expires_at=0),dict(metadata={})):
            with self.assertRaises(ValueError):lc.checkout_url(dict(obj,**change),row)

    def test_transition_guard(self):
        from unittest.mock import MagicMock
        c=MagicMock()
        c.execute.return_value.fetchone.return_value=dict(status="open",payment_intent=None)
        with app.test_request_context():
            for action in ("cancelled","paid"):
                with self.assertRaises(Conflict):lc.guard_transition(c,uuid.uuid4(),"confirmed",action,"pi_any")
            c.execute.return_value.fetchone.return_value=dict(status="received",payment_intent="pi_fixture")
            lc.guard_transition(c,uuid.uuid4(),"confirmed","paid","pi_fixture")
            with self.assertRaises(Conflict):lc.guard_transition(c,uuid.uuid4(),"confirmed","paid","pi_wrong")
            with self.assertRaises(Conflict):lc.guard_transition(c,uuid.uuid4(),"confirmed","cancelled","")

    @unittest.skipUnless(os.getenv("RUN_DB_TESTS")=="1" and os.getenv("PGDATABASE","").endswith("_test"),"disposable PostgreSQL only")
    def test_signed_receipt_replay_does_not_fulfill(self):
        from manage import migrate
        from database import db
        import json,time,hmac,hashlib
        migrate()
        oid=uuid.uuid4();attempt=uuid.uuid4();key=uuid.uuid4().hex;deadline=int(time.time())+3600
        with db() as c:
            staff=c.execute("INSERT INTO staff(email,password_hash) VALUES(%s,'fixture') RETURNING id",(key+"@example.invalid",)).fetchone()["id"]
            cid=c.execute("INSERT INTO customers(email,name,verified_at) VALUES(%s,'Fixture',now()) RETURNING id",("buyer-"+key+"@example.invalid",)).fetchone()["id"]
            c.execute("INSERT INTO orders(id,customer_id,currency,status) VALUES(%s,%s,'USD','confirmed')",(oid,cid))
            c.execute("""INSERT INTO live_quote_checkouts(order_id,attempt_key,amount_minor,currency,authorized_by,status,expires_unix)
                VALUES(%s,%s,30000,'USD',%s,'creating',%s)""",(oid,attempt,staff,deadline))
        obj=dict(livemode=True,mode="payment",id="cs_live_"+key,amount_total=30000,currency="usd",expires_at=deadline,
            metadata=dict(order_id=str(oid),attempt_key=str(attempt)),payment_status="paid",payment_intent="pi_"+key)
        event=dict(livemode=True,id="evt_"+key,type="checkout.session.completed",data=dict(object=obj))
        client=app.test_client()
        def send(e):
            payload=json.dumps(e).encode();stamp=int(time.time())
            sig=hmac.new(b"whsec_fixture",str(stamp).encode()+b"."+payload,hashlib.sha256).hexdigest()
            return client.post("/webhooks/stripe-live/",data=payload,headers={"Stripe-Signature":f"t={stamp},v1={sig}","Content-Type":"application/json"})
        with patch.dict(os.environ,STRIPE_LIVE_WEBHOOK_SECRET="whsec_fixture",ENABLE_STRIPE_LIVE_CHECKOUT="0"):
            self.assertEqual(send(dict(event,data=dict(object=dict(obj,amount_total=1)))).status_code,409)
            self.assertEqual(send(event).status_code,200)
            self.assertEqual(send(event).status_code,200)
        with db() as c:
            self.assertEqual(c.execute("SELECT status FROM orders WHERE id=%s",(oid,)).fetchone()["status"],"confirmed")
            self.assertEqual(c.execute("SELECT status FROM live_quote_checkouts WHERE order_id=%s",(oid,)).fetchone()["status"],"received")
            self.assertEqual(c.execute("SELECT count(*) AS n FROM live_quote_payment_events WHERE order_id=%s",(oid,)).fetchone()["n"],1)
