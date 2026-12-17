"""Opt-in hosted card payment for staff-authorized, accepted and reserved quotations.

No provider credentials are stored in the database or repository. A signed receipt is
not a shipment, refund or tax calculation. A failed/uncertain attempt is not retried
with a new key. Staff must independently reconcile provider receipts.
"""
import json
import os
import time
import urllib.parse
import urllib.request
import uuid
from flask import abort, jsonify, redirect, request, session, url_for
from operations import bp, db, guard, audit, staff_required, customer_required, view
from commerce import order_data
from payments import signed
import release

CURRENCIES = ("USD","EUR","GBP","AED","CAD","AUD")
ACTIVE = ("creating","open","received")

def enabled():
    return (release.live() and bool(release.origin()) and
            os.getenv("ENABLE_STRIPE_LIVE_CHECKOUT")=="1" and
            os.getenv("STRIPE_LIVE_KEY","").startswith("sk_live_") and
            os.getenv("STRIPE_LIVE_WEBHOOK_SECRET","").startswith("whsec_"))

def eligible(c, oid):
    return c.execute("""SELECT o.id FROM orders o
        JOIN customers u ON u.id=o.customer_id
        JOIN delivery_quotes d ON d.id=o.freight_quote_id AND d.enquiry_id=o.enquiry_id
        WHERE o.id=%s AND o.status='confirmed' AND o.accepted_at IS NOT NULL
        AND u.verified_at IS NOT NULL AND o.quote_expires_at>now()+interval '65 minutes'
        AND d.currency=o.currency AND d.amount_minor=o.shipping_minor
        AND (d.valid_until+1)::timestamp AT TIME ZONE 'UTC'>now()+interval '65 minutes'
        FOR UPDATE OF o""",(oid,)).fetchone()

def checkout_url(obj, row):
    url=urllib.parse.urlsplit(obj.get("url") or "")
    if (obj.get("livemode") is not True or obj.get("mode")!="payment"
            or obj.get("status")!="open" or not str(obj.get("id","")).startswith("cs_live_")
            or obj.get("amount_total")!=row["amount_minor"] or obj.get("currency")!=row["currency"].lower()
            or obj.get("expires_at")!=row["expires_unix"]
            or obj.get("metadata",{}).get("order_id")!=str(row["order_id"])
            or obj.get("metadata",{}).get("attempt_key")!=str(row["attempt_key"])
            or url.scheme!="https" or url.netloc!="checkout.stripe.com"):
        raise ValueError("Unexpected provider checkout response")
    return obj["url"]

def create_session(row):
    root=release.origin()
    oid=str(row["order_id"])
    data={
        "mode":"payment","payment_method_types[0]":"card",
        "line_items[0][price_data][currency]":row["currency"].lower(),
        "line_items[0][price_data][unit_amount]":str(row["amount_minor"]),
        "line_items[0][price_data][product_data][name]":"House of Fragrance Oils confirmed quotation "+oid,
        "line_items[0][quantity]":"1",
        "success_url":root+"/account/order/"+oid+"/",
        "cancel_url":root+"/account/order/"+oid+"/",
        "metadata[order_id]":oid,
        "metadata[attempt_key]":str(row["attempt_key"]),
        "expires_at":str(row["expires_unix"]),
        "adaptive_pricing[enabled]":"false"
    }
    req=urllib.request.Request("https://api.stripe.com/v1/checkout/sessions",
        data=urllib.parse.urlencode(data).encode(),
        headers={"Authorization":"Bearer "+os.environ["STRIPE_LIVE_KEY"],
                 "Idempotency-Key":str(row["attempt_key"]),
                 "Stripe-Version":"2025-02-24.acacia"})
    with urllib.request.urlopen(req,timeout=15) as r:
        return json.loads(r.read(131072))

@bp.post("/staff/order/<uuid:oid>/authorize-live-checkout/")
@staff_required
def authorize_live_checkout(oid):
    guard()
    if not enabled():abort(503)
    if request.form.get("confirm")!="yes":abort(400)
    with db() as c:
        if not eligible(c,oid):abort(409)
        o,items,total=order_data(c,oid)
        if not items or not 0<total<=99999999 or o["currency"] not in CURRENCIES:abort(409)
        if not c.execute("""INSERT INTO live_quote_checkouts(order_id,attempt_key,amount_minor,currency,authorized_by)
                VALUES(%s,%s,%s,%s,%s) ON CONFLICT(order_id) DO NOTHING RETURNING order_id""",
                (oid,uuid.uuid4(),total,o["currency"],session["staff"])).fetchone():abort(409)
        audit(c,"authorize_live_checkout","order",oid)
    return redirect(url_for("ops.staff_order",oid=oid))

@bp.post("/account/order/<uuid:oid>/live-checkout/")
@customer_required
def open_live_checkout(oid):
    guard()
    if not enabled():abort(503)
    if request.form.get("confirm")!="yes":abort(400)
    with db() as c:
        o=c.execute("""SELECT o.id,o.status FROM orders o JOIN customers u ON u.id=o.customer_id
            WHERE o.id=%s AND o.customer_id=%s AND u.verified_at IS NOT NULL FOR UPDATE OF o""",
            (oid,session["customer"])).fetchone()
        if not o or o["status"]!="confirmed":abort(409)
        row=c.execute("SELECT * FROM live_quote_checkouts WHERE order_id=%s FOR UPDATE",(oid,)).fetchone()
        if not row:abort(409)
        current,items,total=order_data(c,oid,session["customer"])
        if not items or total!=row["amount_minor"] or current["currency"]!=row["currency"]:abort(409)
        if row["status"]=="open":
            if not row["checkout_url"] or row["expires_unix"]<=int(time.time()):abort(409)
            return redirect(row["checkout_url"],303)
        if row["status"]=="authorized":
            if not eligible(c,oid):abort(409)
            row=c.execute("""UPDATE live_quote_checkouts SET status='creating',expires_unix=%s
                WHERE order_id=%s RETURNING *""",(int(time.time())+3600,oid)).fetchone()
        elif row["status"]!="creating" or row["expires_unix"]<=int(time.time())+1900:
            abort(409)
    # No database locks held across the external request. The order transition
    # guard prevents releasing inventory or taking a second manual payment.
    try:
        result=create_session(row)
        target=checkout_url(result,row)
    except (OSError,ValueError,RuntimeError,TypeError,AttributeError):
        return view("Online checkout unavailable",message="The payment session could not be verified. Do not pay a second time. Contact support if retry is unavailable."),503
    with db() as c:
        o=c.execute("SELECT status FROM orders WHERE id=%s FOR UPDATE",(oid,)).fetchone()
        current=c.execute("SELECT * FROM live_quote_checkouts WHERE order_id=%s FOR UPDATE",(oid,)).fetchone()
        if not o or not current or current["attempt_key"]!=row["attempt_key"]:abort(409)
        if current["status"]=="received":
            return redirect(url_for("ops.customer_order",oid=oid),303)
        if (o["status"]!="confirmed" or current["status"] not in ("creating","open")
                or (current["provider_session"] and current["provider_session"]!=result["id"])):abort(409)
        c.execute("""UPDATE live_quote_checkouts SET provider_session=%s,checkout_url=%s,status='open'
            WHERE order_id=%s""",(result["id"],target,oid))
    return redirect(target,303)

@bp.post("/webhooks/stripe-live/")
def stripe_live_webhook():
    # Continue processing genuine receipts even after the creation flag is off.
    secret=os.getenv("STRIPE_LIVE_WEBHOOK_SECRET","")
    if not secret.startswith("whsec_"):abort(503)
    body=request.get_data()
    if not signed(body,request.headers.get("Stripe-Signature",""),secret):abort(400)
    try:
        event=json.loads(body);kind=event["type"];obj=event["data"]["object"];eid=event["id"]
        if event.get("livemode") is not True or obj.get("livemode") is not True:abort(400)
        if kind not in ("checkout.session.completed","checkout.session.expired"):return jsonify(received=True)
        if not isinstance(eid,str) or not eid.startswith("evt_") or len(eid)>200:abort(400)
        oid=uuid.UUID(obj["metadata"]["order_id"]);attempt=uuid.UUID(obj["metadata"]["attempt_key"])
        provider=obj["id"]
        if not isinstance(provider,str) or not provider.startswith("cs_live_") or obj.get("mode")!="payment":abort(400)
    except (KeyError,ValueError,TypeError,AttributeError):abort(400)
    with db() as c:
        o=c.execute("SELECT status FROM orders WHERE id=%s FOR UPDATE",(oid,)).fetchone()
        row=c.execute("SELECT * FROM live_quote_checkouts WHERE order_id=%s FOR UPDATE",(oid,)).fetchone()
        if not o or not row or row["attempt_key"]!=attempt:abort(409)
        if (row["provider_session"] and row["provider_session"]!=provider
                or obj.get("amount_total")!=row["amount_minor"] or obj.get("currency")!=row["currency"].lower()
                or obj.get("expires_at")!=row["expires_unix"]):abort(409)
        if c.execute("SELECT 1 FROM live_quote_payment_events WHERE event_id=%s",(eid,)).fetchone():
            return jsonify(received=True)
        if kind=="checkout.session.completed" and obj.get("payment_status")=="paid":
            intent=obj.get("payment_intent")
            if not isinstance(intent,str) or not intent.startswith("pi_") or len(intent)>200:abort(400)
            if row["status"]=="received":
                if row["payment_intent"]!=intent:abort(409)
            elif row["status"] in ("creating","open") and o["status"]=="confirmed":
                c.execute("""UPDATE live_quote_checkouts SET status='received',provider_session=%s,
                    payment_intent=%s,received_at=now(),checkout_url=NULL WHERE order_id=%s""",(provider,intent,oid))
            else:abort(409)
        elif kind=="checkout.session.expired" and obj.get("payment_status")=="unpaid":
            if row["status"]=="received":return jsonify(received=True)
            if row["status"] not in ("creating","open","expired"):abort(409)
            c.execute("""UPDATE live_quote_checkouts SET status='expired',provider_session=%s,checkout_url=NULL
                WHERE order_id=%s""",(provider,oid))
        else: return jsonify(received=True)
        c.execute("INSERT INTO live_quote_payment_events(event_id,order_id,kind) VALUES(%s,%s,%s)",(eid,oid,kind))
    return jsonify(received=True)

def guard_transition(c,oid,old,new,reference):
    if old!="confirmed" or new not in ("paid","cancelled"):return
    row=c.execute("SELECT status,payment_intent FROM live_quote_checkouts WHERE order_id=%s FOR UPDATE",(oid,)).fetchone()
    if row and row["status"] in ACTIVE:
        if not (new=="paid" and row["status"]=="received" and reference==row["payment_intent"]):
            abort(409)
