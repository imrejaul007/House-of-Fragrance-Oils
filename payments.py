"""Hosted Stripe sandbox only. No live charge or fulfillment on test payment."""
import os, json, time, hmac, hashlib, uuid, urllib.parse, urllib.request
from datetime import date
from flask import request,session,abort,redirect,url_for,jsonify
from operations import bp,db,guard,field,number,audit,view,staff_required,customer_required
from commerce import order_data
from publishing import origin

def enabled():
    return os.getenv('STRIPE_TEST_KEY','').startswith('sk_test_') and os.getenv('STRIPE_WEBHOOK_SECRET','').startswith('whsec_') and bool(origin())

def create_session(oid,attempt,amount,currency):
    root=origin()
    data={
        'mode':'payment','payment_method_types[0]':'card',
        'line_items[0][price_data][currency]':currency.lower(),
        'line_items[0][price_data][unit_amount]':str(amount),
        'line_items[0][price_data][product_data][name]':'House of Fragrance Oils TEST order '+str(oid),
        'line_items[0][quantity]':'1',
        'success_url':root+'/account/order/'+str(oid)+'/',
        'cancel_url':root+'/account/order/'+str(oid)+'/',
        'metadata[order_id]':str(oid),'metadata[attempt_key]':str(attempt),
        'adaptive_pricing[enabled]':'false'
    }
    req=urllib.request.Request('https://api.stripe.com/v1/checkout/sessions',data=urllib.parse.urlencode(data).encode(),
        headers={'Authorization':'Bearer '+os.environ['STRIPE_TEST_KEY'],'Idempotency-Key':str(attempt),'Content-Type':'application/x-www-form-urlencoded'})
    with urllib.request.urlopen(req,timeout=15) as r:
        return json.loads(r.read(65536))

def signed(payload,header,secret,now=None):
    try:
        values=[v.split('=',1) for v in header.split(',') if '=' in v]
        stamp=int(next(v for k,v in values if k=='t'))
        if abs((time.time() if now is None else now)-stamp)>300:return False
        expected=hmac.new(secret.encode(),str(stamp).encode()+b'.'+payload,hashlib.sha256).hexdigest()
        return any(hmac.compare_digest(v,expected) for k,v in values if k=='v1')
    except (StopIteration,ValueError,TypeError):return False

@bp.post('/account/order/<uuid:oid>/test-checkout/')
@customer_required
def test_checkout(oid):
    guard()
    if not enabled():abort(503)
    with db() as c:
        o=c.execute("""SELECT o.id,o.currency,o.status FROM orders o JOIN customers u ON u.id=o.customer_id
          WHERE o.id=%s AND o.customer_id=%s AND u.verified_at IS NOT NULL FOR UPDATE OF o""",(oid,session['customer'])).fetchone()
        if not o or o['status']!='confirmed':abort(409)
        _,_,amount=order_data(c,oid,session['customer'])
        if amount<=0 or o['currency'] not in ('USD','EUR','GBP','AED','CAD','AUD'):abort(400)
        row=c.execute("SELECT * FROM sandbox_checkouts WHERE order_id=%s",(oid,)).fetchone()
        if not row:
            row=c.execute("INSERT INTO sandbox_checkouts(order_id,attempt_key,amount_minor,currency) VALUES(%s,%s,%s,%s) RETURNING *",(oid,uuid.uuid4(),amount,o['currency'])).fetchone()
        if row['status'] not in ('creating','open') or row['amount_minor']!=amount or row['currency']!=o['currency']:abort(409)
    # Durable idempotency key survives a failed network response or worker restart.
    if row['status']=='open' and row['checkout_url']:return redirect(row['checkout_url'],303)
    try:result=create_session(oid,row['attempt_key'],amount,o['currency'])
    except (OSError,ValueError,RuntimeError):return view('Test checkout unavailable',message='No live payment was attempted. Retry later.'),503
    u=urllib.parse.urlsplit(result.get('url',''))
    if result.get('livemode') is not False or not result.get('id','').startswith('cs_test_') or u.scheme!='https' or u.hostname!='checkout.stripe.com' or u.username or u.password or result.get('amount_total')!=amount or result.get('currency')!=o['currency'].lower():abort(502)
    with db() as c:
        current=c.execute("SELECT status,provider_session FROM sandbox_checkouts WHERE order_id=%s FOR UPDATE",(oid,)).fetchone()
        if current['status'] not in ('creating','open') or (current['provider_session'] and current['provider_session']!=result['id']):abort(409)
        c.execute("UPDATE sandbox_checkouts SET provider_session=%s,checkout_url=%s,status='open' WHERE order_id=%s",(result['id'],result['url'],oid))
    return redirect(result['url'],303)

@bp.post('/webhooks/stripe-test/')
def stripe_test_webhook():
    if not enabled():abort(503)
    payload=request.get_data()
    if not signed(payload,request.headers.get('Stripe-Signature',''),os.environ['STRIPE_WEBHOOK_SECRET']):abort(400)
    try:
        event=json.loads(payload);kind=event['type'];obj=event['data']['object'];eid=event['id']
        if event.get('livemode') is not False or obj.get('livemode') is not False:abort(400)
        if kind not in ('checkout.session.completed','checkout.session.expired'):return jsonify(received=True)
        oid=uuid.UUID(obj['metadata']['order_id']);attempt=uuid.UUID(obj['metadata']['attempt_key'])
    except (KeyError,ValueError,TypeError,AttributeError):abort(400)
    with db() as c:
        row=c.execute("SELECT * FROM sandbox_checkouts WHERE order_id=%s FOR UPDATE",(oid,)).fetchone()
        if not row or row['attempt_key']!=attempt or not row['provider_session'] or obj.get('id')!=row['provider_session'] or obj.get('amount_total')!=row['amount_minor'] or obj.get('currency')!=row['currency'].lower():abort(409)
        if c.execute("SELECT 1 FROM payment_events WHERE event_id=%s",(eid,)).fetchone():return jsonify(received=True)
        if kind=='checkout.session.completed' and obj.get('payment_status')=='paid':
            c.execute("UPDATE sandbox_checkouts SET status='paid_test' WHERE order_id=%s",(oid,))
        elif kind=='checkout.session.expired' and row['status']!='paid_test':
            c.execute("UPDATE sandbox_checkouts SET status='expired' WHERE order_id=%s",(oid,))
        else:return jsonify(received=True)
        c.execute("INSERT INTO payment_events(event_id,order_id,kind) VALUES(%s,%s,%s)",(eid,oid,kind))
    # Sandbox never updates the commercial order or inventory.
    return jsonify(received=True)

@bp.post('/staff/order/<uuid:oid>/refund-record/')
@staff_required
def refund_record(oid):
    guard();amount=number('amount_minor',1);reference=field('reference',200)
    if request.form.get('confirm')!='yes':abort(400)
    with db() as c:
        o=c.execute("SELECT status FROM orders WHERE id=%s FOR UPDATE",(oid,)).fetchone()
        if not o or o['status'] not in ('paid','fulfilled'):abort(409)
        _,_,total=order_data(c,oid)
        previous=c.execute("SELECT coalesce(sum(amount_minor),0) AS total FROM refund_records WHERE order_id=%s",(oid,)).fetchone()['total']
        if previous+amount>total:abort(409)
        r=c.execute("INSERT INTO refund_records(order_id,amount_minor,reference,reason,staff_id) VALUES(%s,%s,%s,%s,%s) ON CONFLICT(reference) DO NOTHING RETURNING id",(oid,amount,reference,field('reason',1000),session['staff'])).fetchone()
        if not r:abort(409)
        audit(c,'record_reconciled','refund',r['id'])
    return redirect(url_for('ops.staff_order',oid=oid))

@bp.post('/staff/order/<uuid:oid>/shipment/')
@staff_required
def shipment(oid):
    guard()
    if request.form.get('confirm')!='yes':abort(400)
    try:day=date.fromisoformat(field('dispatch_date',10))
    except ValueError:abort(400)
    if day>date.today():abort(400)
    with db() as c:
        o=c.execute("SELECT status FROM orders WHERE id=%s FOR UPDATE",(oid,)).fetchone()
        if not o or o['status'] not in ('paid','fulfilled'):abort(409)
        r=c.execute("INSERT INTO shipment_records(order_id,carrier,tracking_number,service,dispatch_date,staff_id) VALUES(%s,%s,%s,%s,%s,%s) ON CONFLICT(carrier,tracking_number) DO NOTHING RETURNING id",(oid,field('carrier',100),field('tracking_number',150),field('service',100),day,session['staff'])).fetchone()
        if not r:abort(409)
        audit(c,'record_dispatch','shipment',r['id'])
    return redirect(url_for('ops.staff_order',oid=oid))
