"""Staff-confirmed B2B quotes. No payment processing or unverified dispatch."""
import measurement
import release
import re, uuid
from flask import request, session, abort, redirect, url_for, render_template
from operations import bp, db, guard, field, number, audit, view, staff_required, customer_required

@bp.get('/staff/enquiry/<uuid:eid>/')
@staff_required
def enquiry_detail(eid):
    with db() as c:
        e=c.execute("SELECT e.*,p.slug AS requested_product FROM enquiries e LEFT JOIN products p ON p.id=e.product_id WHERE e.id=%s",(eid,)).fetchone()
        if not e:abort(404)
        items=c.execute("""SELECT i.quantity,v.id,v.sku,v.pack_label,v.currency,v.price_minor,v.available_qty,p.name
        FROM enquiry_items i JOIN variants v ON v.id=i.variant_id JOIN products p ON p.id=v.product_id WHERE i.enquiry_id=%s""",(eid,)).fetchall()
        customer=c.execute("SELECT id,email,verified_at FROM customers WHERE email=%s",(e['email'],)).fetchone()
        order=c.execute("SELECT id FROM orders WHERE enquiry_id=%s AND status<>'cancelled'",(eid,)).fetchone()
        quote_history=c.execute('SELECT id,status,created_at,quote_expires_at FROM orders WHERE enquiry_id=%s ORDER BY created_at DESC,id DESC',(eid,)).fetchall()
        freight_rows=c.execute('SELECT * FROM delivery_quotes WHERE enquiry_id=%s ORDER BY id DESC',(eid,)).fetchall()
    return view('Enquiry details',enquiry=e,items=items,verified_customer=customer,linked_order=order,freight_rows=freight_rows,quote_history=quote_history)

@bp.post('/staff/customer/<int:cid>/verify/')
@staff_required
def customer_verify(cid):
    guard();reference=field('reference',300)
    if request.form.get('confirm')!='yes':abort(400)
    with db() as c:
        if not c.execute("UPDATE customers SET verified_at=now() WHERE id=%s RETURNING id",(cid,)).fetchone():abort(404)
        c.execute("INSERT INTO customer_verification_events(customer_id,staff_id,reference) VALUES(%s,%s,%s)",(cid,session['staff'],reference))
        audit(c,'verify','customer',cid)
    return redirect(url_for('ops.admin'))

@bp.post('/staff/enquiry/<uuid:eid>/quote/')
@staff_required
def make_quote(eid):
    guard();shipping=number('shipping_minor');tax=number('tax_minor');currency=field('currency',3).upper()
    freight_id=request.form.get('freight_id','').strip()
    fid=None;freight_cutoff=None
    if not re.fullmatch('[A-Z]{3}',currency) or request.form.get('confirm')!='yes':abort(400)
    with db() as c:
        e=c.execute("SELECT * FROM enquiries WHERE id=%s FOR UPDATE",(eid,)).fetchone()
        if not e:abort(404)
        if e['status']=='closed':abort(409)
        if freight_id:
            try:fid=int(freight_id)
            except ValueError:abort(400)
            freight=c.execute("SELECT id,(valid_until+1)::timestamp AT TIME ZONE 'UTC' AS cutoff FROM delivery_quotes WHERE id=%s AND enquiry_id=%s AND currency=%s AND amount_minor=%s AND (valid_until+1)::timestamp AT TIME ZONE 'UTC'>now()",(fid,eid,currency,shipping)).fetchone()
            if not freight:abort(409)
            freight_cutoff=freight['cutoff']
        customer=c.execute("SELECT id FROM customers WHERE email=%s AND verified_at IS NOT NULL",(e['email'],)).fetchone()
        if not customer:abort(409)
        rows=c.execute("""SELECT i.quantity,v.id,v.sku,v.price_minor,v.currency,v.active,p.state,p.name,v.pack_label,
        (SELECT t.unit_price_minor FROM wholesale_tiers t WHERE t.variant_id=v.id AND t.retired_at IS NULL AND t.minimum_qty<=i.quantity ORDER BY t.minimum_qty DESC LIMIT 1) AS tier_price
        FROM enquiry_items i JOIN variants v ON v.id=i.variant_id JOIN products p ON p.id=v.product_id WHERE i.enquiry_id=%s
        ORDER BY v.id FOR SHARE OF v,p""",(eid,)).fetchall()
        if not rows or any(not r['name'].strip() or not r['pack_label'].strip() or not r['active'] or r['state']!='approved' or r['currency']!=currency or r['price_minor'] is None for r in rows):abort(409)
        oid=uuid.uuid4()
        if not c.execute("""INSERT INTO orders(id,customer_id,currency,enquiry_id,destination,notes,shipping_minor,tax_minor,quote_expires_at,freight_quote_id)
        VALUES(%s,%s,%s,%s,%s,%s,%s,%s,LEAST(now()+interval '7 days',COALESCE(%s::timestamptz,now()+interval '7 days')),%s) ON CONFLICT(enquiry_id) WHERE status<>'cancelled' DO NOTHING RETURNING id""",(oid,customer['id'],currency,eid,e['country'],field('notes',2000,False),shipping,tax,freight_cutoff,fid)).fetchone():abort(409)
        for r in rows:
            price=r['tier_price'] if r['tier_price'] is not None else r['price_minor']
            c.execute("INSERT INTO order_items(order_id,variant_id,sku_snapshot,unit_price_minor,quantity,name_snapshot,pack_snapshot) VALUES(%s,%s,%s,%s,%s,%s,%s)",(oid,r['id'],r['sku'],price,r['quantity'],r['name'],r['pack_label']))
        c.execute("UPDATE enquiries SET status='quoted' WHERE id=%s",(eid,));audit(c,'quote','order',oid)
    measurement.record('quote_issued')
    return redirect(url_for('ops.staff_order',oid=oid))

def price(amount,currency):
    """Format only supported exponents. Preserve raw amounts for other currencies."""
    code=currency.strip().upper()
    if code in ('USD','EUR','GBP','AED','INR','SAR','QAR','CAD','AUD','CHF','CNY','SGD'):scale=2
    elif code in ('BHD','KWD','OMR'):scale=3
    elif code in ('JPY','KRW'):scale=0
    else:return f'{amount} {code} minor units'
    units,fraction=divmod(abs(amount),10**scale)
    remainder=f'.{fraction:0{scale}d}' if scale else ''
    return f"{code} {'-' if amount<0 else ''}{units:,}{remainder}"

def matching_packs(c, oid, lock=False):
    # Use the quotation's agreed prices. Only check product identity and eligibility.
    rows=c.execute("""SELECT i.id,
            (v.active AND v.sku=i.sku_snapshot AND v.pack_label=i.pack_snapshot
             AND p.name=i.name_snapshot AND """+release.product_condition()+""") AS matches
        FROM order_items i JOIN variants v ON v.id=i.variant_id
        JOIN products p ON p.id=v.product_id WHERE i.order_id=%s
        ORDER BY v.id""" + (" FOR UPDATE OF v FOR SHARE OF p" if lock else ""), (oid,)).fetchall()
    return (bool(rows) and all(row['matches'] for row in rows)
            and len(rows)==c.execute("SELECT count(*) AS n FROM order_items WHERE order_id=%s",(oid,)).fetchone()['n'])


def order_data(c,oid,customer=None):
    o=c.execute("SELECT *,quote_expires_at<=now() AS expired FROM orders WHERE id=%s"+(" AND customer_id=%s" if customer else ""), (oid,customer) if customer else (oid,)).fetchone()
    if not o:abort(404)
    items=c.execute("SELECT id,sku_snapshot,name_snapshot,pack_snapshot,quantity,unit_price_minor FROM order_items WHERE order_id=%s ORDER BY id",(oid,)).fetchall()
    total=sum(i['quantity']*i['unit_price_minor'] for i in items)+o['shipping_minor']+o['tax_minor']
    o['changed_pack']=o['status']=='draft' and not matching_packs(c,oid)
    o['next_states']={'confirmed':['paid','cancelled'],'paid':['fulfilled']}.get(o['status'],[])
    if o['status']=='draft':
        o['next_states']=['cancelled']
        if o['accepted_at'] and not o['expired'] and not o['changed_pack']:o['next_states'].insert(0,'confirmed')
    return o,items,total
@bp.get('/staff/order/<uuid:oid>/')
@staff_required
def staff_order(oid):
    from payments import enabled
    with db() as c:
        o,items,total=order_data(c,oid)
        details=extra_order_data(c,oid)
    return view('Order administration',order=o,order_items=items,total=total,staff_order=True,sandbox_enabled=enabled(),**details)

def extra_order_data(c,oid):
    from live_checkout import enabled as live_checkout_enabled
    from buyer_support import TRANSITIONS
    from reconciliation import invoice_rows
    returns=c.execute("SELECT id,status,reason,reply,updated_at FROM return_requests WHERE order_id=%s ORDER BY created_at DESC",(oid,)).fetchall()
    freight=c.execute("""SELECT d.carrier,d.service,d.valid_until FROM orders o JOIN delivery_quotes d
        ON d.id=o.freight_quote_id AND d.enquiry_id=o.enquiry_id WHERE o.id=%s""",(oid,)).fetchone()
    return dict(live_checkout_enabled=live_checkout_enabled(),
        live_checkout=c.execute('SELECT status,payment_intent,received_at FROM live_quote_checkouts WHERE order_id=%s',(oid,)).fetchone(),
        invoices=invoice_rows(c,oid),quoted_freight=freight,return_rows=returns, transitions=TRANSITIONS, refunds=c.execute("SELECT amount_minor,reason FROM refund_records WHERE order_id=%s ORDER BY id",(oid,)).fetchall(),
        shipments=c.execute("SELECT carrier,tracking_number,service,dispatch_date FROM shipment_records WHERE order_id=%s ORDER BY id",(oid,)).fetchall(),
        sandbox=c.execute("SELECT status FROM sandbox_checkouts WHERE order_id=%s",(oid,)).fetchone())
@bp.get('/account/order/<uuid:oid>/')
@customer_required
def customer_order(oid):
    with db() as c:
        if not c.execute("SELECT id FROM customers WHERE id=%s AND verified_at IS NOT NULL",(session['customer'],)).fetchone():abort(403)
        o,items,total=order_data(c,oid,session['customer'])
        details=extra_order_data(c,oid)
    from payments import enabled
    return view('My quotation',order=o,order_items=items,total=total,sandbox_enabled=enabled(),**details)
@bp.post('/account/order/<uuid:oid>/accept/')
@customer_required
def accept(oid):
    guard()
    with db() as c:
        if not c.execute("SELECT id FROM orders WHERE id=%s AND customer_id=%s AND status='draft' FOR UPDATE",
                         (oid,session['customer'])).fetchone():abort(409)
        if not matching_packs(c,oid,lock=True):abort(409)
        if not c.execute("""UPDATE orders SET accepted_at=now() WHERE id=%s AND customer_id=%s AND status='draft' AND accepted_at IS NULL AND (quote_expires_at IS NULL OR quote_expires_at>now())
        AND EXISTS(SELECT 1 FROM customers WHERE id=%s AND verified_at IS NOT NULL) RETURNING id""",(oid,session['customer'],session['customer'])).fetchone():abort(409)
    measurement.record('quote_accepted')
    return redirect(url_for('ops.customer_order',oid=oid))
@bp.post('/staff/order/<uuid:oid>/state/')
@staff_required
def order_state(oid):
    guard();new=field('state',20)
    with db() as c:
        parent=c.execute("SELECT enquiry_id FROM orders WHERE id=%s",(oid,)).fetchone()
        if not parent:abort(404)
        # Consistent lock order with quotation creation and enquiry edits.
        if parent['enquiry_id']:
            c.execute("SELECT id FROM enquiries WHERE id=%s FOR UPDATE",(parent['enquiry_id'],))
        o=c.execute("SELECT * FROM orders WHERE id=%s FOR UPDATE",(oid,)).fetchone()
        if not o:abort(404)
        old=o['status']
        from live_checkout import guard_transition
        guard_transition(c,oid,old,new,request.form.get('reference','').strip())
        if new=='confirmed' and old=='draft' and o['accepted_at']:
            if not c.execute('SELECT id FROM orders WHERE id=%s AND (quote_expires_at IS NULL OR quote_expires_at>now())',(oid,)).fetchone():abort(409)
            if not matching_packs(c,oid,lock=True):abort(409)
            # Reserve the locked variants once.
            items=c.execute("SELECT variant_id,sum(quantity)::integer AS quantity FROM order_items WHERE order_id=%s GROUP BY variant_id ORDER BY variant_id",(oid,)).fetchall()
            if not items:abort(409)
            for i in items:
                if not c.execute("UPDATE variants SET available_qty=available_qty-%s WHERE id=%s AND active AND available_qty>=%s AND EXISTS(SELECT 1 FROM products WHERE id=variants.product_id AND state='approved') RETURNING id",(i['quantity'],i['variant_id'],i['quantity'])).fetchone():abort(409)
        elif new=='paid' and old=='confirmed':
            if request.form.get('confirm')!='yes':abort(400)
            c.execute("UPDATE orders SET payment_reference=%s WHERE id=%s",(field('reference',200),oid))
        elif new=='fulfilled' and old=='paid':
            if request.form.get('confirm')!='yes':abort(400)
            c.execute("UPDATE orders SET fulfillment_reference=%s WHERE id=%s",(field('reference',200),oid))
        elif new=='cancelled' and old in ('draft','confirmed'):
            if old=='confirmed':
                for i in c.execute("SELECT variant_id,sum(quantity)::integer AS quantity FROM order_items WHERE order_id=%s GROUP BY variant_id ORDER BY variant_id",(oid,)):
                    c.execute("UPDATE variants SET available_qty=available_qty+%s WHERE id=%s",(i['quantity'],i['variant_id']))
        else:abort(409)
        c.execute("UPDATE orders SET status=%s WHERE id=%s",(new,oid));audit(c,new,'order',oid)
        if new=='cancelled' and o['enquiry_id']:
            c.execute("UPDATE enquiries SET status='reviewed' WHERE id=%s AND status='quoted'",(o['enquiry_id'],))
    return redirect(url_for('ops.staff_order',oid=oid))
@bp.post('/staff/variant/tier/')
@staff_required
def tier():
    guard()
    vid=number('variant_id',1)
    qty=number('minimum_qty',1,10000)
    retire=request.form.get('retire')=='yes'
    with db() as c:
        pack=c.execute("SELECT product_id,currency,price_minor FROM variants WHERE id=%s FOR UPDATE",(vid,)).fetchone()
        if not pack:abort(404)
        current=c.execute("""SELECT id,xmin::text AS version FROM wholesale_tiers
            WHERE variant_id=%s AND minimum_qty=%s AND retired_at IS NULL FOR UPDATE""",(vid,qty)).fetchone()
        if field('version',20,False)!=(current['version'] if current else ''):abort(409)
        if retire:
            if not current:abort(409)
            c.execute("UPDATE wholesale_tiers SET retired_at=now() WHERE id=%s",(current['id'],))
            audit(c,'retire','tier',current['id'])
        else:
            if not pack['currency'] or pack['price_minor'] is None:abort(409)
            price=number('price_minor')
            t=c.execute("""INSERT INTO wholesale_tiers(variant_id,minimum_qty,unit_price_minor)
                VALUES(%s,%s,%s) ON CONFLICT(variant_id,minimum_qty) DO UPDATE
                SET unit_price_minor=excluded.unit_price_minor,retired_at=NULL RETURNING id""",
                (vid,qty,price)).fetchone()
            audit(c,'upsert','tier',t['id'])
    return redirect(url_for('ops.catalog_records',pid=pack['product_id']))

@bp.post('/staff/product/<int:pid>/evidence/')
@staff_required
def evidence(pid):
    guard()
    with db() as c:
        did=number('document_id',1)
        if not c.execute("SELECT id FROM documents WHERE id=%s AND product_id=%s AND kind='TEST' AND verified_at IS NOT NULL AND content IS NOT NULL AND (issued_on IS NULL OR issued_on<=current_date) AND (expires_on IS NULL OR expires_on>=current_date)",(did,pid)).fetchone():abort(409)
        outcome=field('outcome',20)
        if outcome not in ('passed','failed','inconclusive'):
            abort(400)
        substrate=field('substrate',200)
        t=c.execute("""INSERT INTO application_tests(product_id,application,method,result,
            evidence_document_id,approved_at,outcome,substrate)
            VALUES(%s,%s,%s,%s,%s,now(),%s,%s) RETURNING id""",
            (pid,field('application',100),field('method',2000),field('result',2000),did,outcome,substrate)).fetchone()
        audit(c,'approve','application_test',t['id'])
    return redirect(url_for('ops.admin'))
@bp.post('/staff/product/<int:pid>/details/')
@staff_required
def product_details(pid):
    guard();origin=field('origin',2,False).upper()
    if origin and not re.fullmatch('[A-Z]{2}',origin):abort(400)
    with db() as c:
        if not c.execute("UPDATE products SET description=%s,fragrance_family=%s,origin_country=%s,notes_top=%s,notes_middle=%s,notes_base=%s WHERE id=%s AND state='draft' RETURNING id",(field('description',4000),field('family',100,False) or None,origin or None,field('top',300,False),field('middle',300,False),field('base',300,False),pid)).fetchone():abort(409)
        audit(c,'edit_draft','product',pid)
    return redirect(url_for('ops.admin'))
@bp.post('/account/review/<int:item_id>/')
@customer_required
def review(item_id):
    guard()
    with db() as c:
        if not c.execute("SELECT i.id FROM order_items i JOIN orders o ON o.id=i.order_id WHERE i.id=%s AND o.customer_id=%s AND o.status='fulfilled'",(item_id,session['customer'])).fetchone():abort(403)
        if not c.execute("INSERT INTO reviews(order_item_id,rating,body) VALUES(%s,%s,%s) ON CONFLICT(order_item_id) DO NOTHING RETURNING id",(item_id,number('rating',1,5),field('body',2000))).fetchone():abort(409)
    return redirect(url_for('ops.account'))
@bp.post('/staff/review/<int:rid>/')
@staff_required
def moderate_review(rid):
    guard();publish=request.form.get('publish')=='yes'
    with db() as c:
        if not c.execute("UPDATE reviews SET published_at=CASE WHEN %s THEN now() ELSE NULL END WHERE id=%s RETURNING id",(publish,rid)).fetchone():abort(404)
        audit(c,'publish' if publish else 'hide','review',rid)
    return redirect(url_for('ops.admin'))

@bp.get('/staff/order/<uuid:oid>/print/')
@staff_required
def staff_order_print(oid):
    with db() as c:
        o,items,total=order_data(c,oid)
        details=extra_order_data(c,oid)
    return render_template('quote_print.html',staff_order=True,order=o,items=items,total=total,**details)
@bp.get('/account/order/<uuid:oid>/print/')
@customer_required
def customer_order_print(oid):
    with db() as c:
        if not c.execute("SELECT id FROM customers WHERE id=%s AND verified_at IS NOT NULL",(session['customer'],)).fetchone():abort(403)
        o,items,total=order_data(c,oid,session['customer'])
        details=extra_order_data(c,oid)
    return render_template('quote_print.html',order=o,items=items,total=total,**details)

def editable_enquiry(c,eid):
    e=c.execute("SELECT id,status FROM enquiries WHERE id=%s FOR UPDATE",(eid,)).fetchone()
    if not e:abort(404)
    if e['status']=='closed' or c.execute("SELECT id FROM orders WHERE enquiry_id=%s AND status<>'cancelled'",(eid,)).fetchone():abort(409)
    return e

@bp.post('/staff/enquiry/<uuid:eid>/line/')
@staff_required
def enquiry_line(eid):
    guard();sku=field('sku',100);quantity=number('quantity',1,10000)
    with db() as c:
        editable_enquiry(c,eid)
        v=c.execute("SELECT v.id FROM variants v JOIN products p ON p.id=v.product_id WHERE v.sku=%s AND v.active AND p.state='approved'",(sku,)).fetchone()
        if not v:abort(404)
        count=c.execute("SELECT count(*) AS n FROM enquiry_items WHERE enquiry_id=%s",(eid,)).fetchone()['n']
        if count>=30 and not c.execute("SELECT id FROM enquiry_items WHERE enquiry_id=%s AND variant_id=%s",(eid,v['id'])).fetchone():abort(400)
        c.execute("INSERT INTO enquiry_items(enquiry_id,variant_id,quantity) VALUES(%s,%s,%s) ON CONFLICT(enquiry_id,variant_id) DO UPDATE SET quantity=excluded.quantity",(eid,v['id'],quantity))
        audit(c,'upsert_line','enquiry',eid)
    return redirect(url_for('ops.enquiry_detail',eid=eid))

@bp.post('/staff/enquiry/<uuid:eid>/line/remove/')
@staff_required
def enquiry_line_remove(eid):
    guard();vid=number('variant_id',1)
    with db() as c:
        editable_enquiry(c,eid)
        if not c.execute("DELETE FROM enquiry_items WHERE enquiry_id=%s AND variant_id=%s RETURNING id",(eid,vid)).fetchone():abort(404)
        audit(c,'remove_line','enquiry',eid)
    return redirect(url_for('ops.enquiry_detail',eid=eid))
