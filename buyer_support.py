"""Customer follow-up. No charge, refund, reservation or dispatch occurs here."""
import uuid
from flask import abort, redirect, session, url_for
from operations import (bp, db, customer_required, staff_required, audit, field,
                        guard, view, limit_error)
import measurement
import release


def verified(c):
    profile = c.execute("SELECT id,email FROM customers WHERE id=%s AND verified_at IS NOT NULL",
                        (session['customer'],)).fetchone()
    if not profile:
        abort(403)
    return profile


@bp.get('/account/requests/')
@customer_required
def requests():
    offset = release.offset_arg(25)
    with db() as c:
        user = verified(c)
        rows = c.execute("""
            SELECT e.id,e.created_at,e.status,e.country,
                   (SELECT m.staff_id IS NOT NULL FROM sourcing_messages m WHERE m.enquiry_id=e.id ORDER BY id DESC LIMIT 1) AS replied,
                   o.id AS quote,o.status AS state,
                   o.quote_expires_at, o.quote_expires_at <= now() AS expired
            FROM enquiries e LEFT JOIN orders o ON o.enquiry_id=e.id
                AND o.customer_id=%s AND o.status<>'cancelled'
            WHERE e.email=%s ORDER BY e.created_at DESC,e.id DESC LIMIT 26 OFFSET %s
        """, (user['id'], user['email'], offset)).fetchall()
    return view('My sourcing requests', requests_list=rows[:25],
                **release.paging(rows, offset, 25))


@bp.post('/account/order/<uuid:oid>/reorder/')
@customer_required
def reorder(oid):
    guard()
    with db() as c:
        user = verified(c)
        rows = c.execute("""
            SELECT i.variant_id, i.quantity,
                (v.active AND v.sku=i.sku_snapshot AND v.pack_label=i.pack_snapshot AND p.name=i.name_snapshot AND """ + release.product_condition() + """) AS eligible
            FROM orders o JOIN order_items i ON i.order_id=o.id
            LEFT JOIN variants v ON v.id=i.variant_id LEFT JOIN products p ON p.id=v.product_id
            WHERE o.id=%s AND o.customer_id=%s AND o.status='fulfilled'
        """, (oid, user['id'])).fetchall()
    if not rows:
        abort(404)
    basket = dict(session.get('basket', {}))
    for item in rows:
        if not item['eligible']:
            return view('Pack unavailable', error='The original pack list has changed. Your basket is unchanged. Contact sourcing for alternatives.'), 409
        key = str(item['variant_id'])
        basket[key] = basket.get(key, 0) + item['quantity']
        if len(basket) > 30 or not 1 <= basket[key] <= 10000:
            return limit_error()
    session['basket'] = basket
    measurement.record('basket_bulk_add')
    return redirect(url_for('ops.basket'), 303)


@bp.get('/account/watches/')
@customer_required
def watches():
    offset = release.offset_arg(25)
    with db() as c:
        user = verified(c)
        rows = c.execute("""
            SELECT w.variant_id,w.sent_at, p.name,p.slug,v.sku,v.pack_label,
                   v.available_qty>0 AS stocked, (v.active AND """ + release.product_condition() + """) AS eligible
            FROM stock_watches w JOIN variants v ON v.id=w.variant_id
            JOIN products p ON p.id=v.product_id WHERE w.customer_id=%s AND w.active
            ORDER BY w.requested_at DESC,w.variant_id LIMIT 26 OFFSET %s
        """, (user['id'], offset)).fetchall()
    return view('Stock alerts', watch_list=rows[:25], **release.paging(rows, offset, 25))


@bp.post('/account/watch/<int:vid>/')
@customer_required
def watch(vid):
    guard()
    action = field('action', 12)
    with db() as c:
        user = verified(c)
        if action == 'stop':
            c.execute("UPDATE stock_watches SET active=false WHERE customer_id=%s AND variant_id=%s",
                      (user['id'], vid))
        elif action == 'start':
            if not c.execute("""SELECT v.id FROM variants v JOIN products p ON p.id=v.product_id
                    WHERE v.id=%s AND v.active AND v.available_qty=0 AND """ + release.product_condition(),
                    (vid,)).fetchone():
                return view('Stock alerts', error='The pack status changed. Please check the product again.'), 409
            c.execute("""INSERT INTO stock_watches(customer_id,variant_id) VALUES(%s,%s)
                ON CONFLICT(customer_id,variant_id) DO UPDATE
                SET active=true, requested_at=now(), sent_at=NULL
                WHERE NOT stock_watches.active OR stock_watches.sent_at IS NOT NULL""",
                (user['id'], vid))
        else:
            abort(400)
    return redirect(url_for('ops.watches'), 303)


@bp.post('/account/order/<uuid:oid>/return/')
@customer_required
def request_return(oid):
    guard()
    reason = field('reason', 1600)
    if chr(0) in reason:
        abort(400)
    with db() as c:
        user = verified(c)
        if not c.execute("""SELECT id FROM orders WHERE id=%s AND customer_id=%s
                             AND status='fulfilled' FOR UPDATE""", (oid, user['id'])).fetchone():
            abort(404)
        c.execute("""INSERT INTO return_requests(id,order_id,reason)
                     VALUES(%s,%s,%s) ON CONFLICT DO NOTHING""", (uuid.uuid4(), oid, reason))
    return redirect(url_for('ops.customer_order', oid=oid), 303)


TRANSITIONS = {'submitted': ('reviewing','declined'), 'reviewing': ('authorized','declined'),
               'authorized': ('closed',)}


@bp.get('/staff/returns/')
@staff_required
def returns_queue():
    offset = release.offset_arg(25)
    with db() as c:
        rows = c.execute("""SELECT id,order_id,created_at,status FROM return_requests
            WHERE status IN ('submitted','reviewing','authorized')
            ORDER BY created_at,id LIMIT 26 OFFSET %s""", (offset,)).fetchall()
    return view('Open return requests', cases=rows[:25], **release.paging(rows, offset, 25))


@bp.post('/staff/returns/<uuid:rid>/')
@staff_required
def respond(rid):
    guard()
    reply = field('reply', 1600)
    target = field('status', 16)
    if chr(0) in reply:
        abort(400)
    with db() as c:
        case = c.execute("SELECT order_id,status FROM return_requests WHERE id=%s FOR UPDATE",
                         (rid,)).fetchone()
        if not case:
            abort(404)
        if target not in TRANSITIONS.get(case['status'], ()):
            abort(409)
        c.execute("UPDATE return_requests SET status=%s,reply=%s,updated_at=now() WHERE id=%s",
                  (target, reply, rid))
        audit(c, target, 'return_request', rid)
    return redirect(url_for('ops.staff_order', oid=case['order_id']), 303)
