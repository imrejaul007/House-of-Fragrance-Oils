from datetime import date
import uuid
from flask import request,session,abort,redirect,url_for
from operations import bp,db,guard,field,number,audit,view,staff_required,customer_required
@bp.post('/staff/enquiry/<uuid:eid>/freight/')
@staff_required
def freight(eid):
    guard()
    try:expiry=date.fromisoformat(field('valid_until',10))
    except ValueError:abort(400)
    if expiry<date.today() or request.form.get('confirm')!='yes':abort(400)
    currency=field('currency',3).upper()
    if not currency.isascii() or not currency.isalpha() or len(currency)!=3:abort(400)
    with db() as c:
        if not c.execute("SELECT id FROM enquiries WHERE id=%s",(eid,)).fetchone():abort(404)
        r=c.execute("INSERT INTO delivery_quotes(enquiry_id,carrier,service,currency,amount_minor,reference,valid_until) VALUES(%s,%s,%s,%s,%s,%s,%s) RETURNING id",(eid,field('carrier',100),field('service',100),currency,number('amount_minor'),field('reference',200),expiry)).fetchone()
        audit(c,'record','freight_quote',r['id'])
    return redirect(url_for('ops.enquiry_detail',eid=eid))

@bp.route('/account/wholesale/',methods=['GET','POST'])
@customer_required
def wholesale_apply():
    with db() as c:
        u=c.execute('SELECT verified_at FROM customers WHERE id=%s',(session['customer'],)).fetchone()
        if not u or not u['verified_at']:abort(403)
        if request.method=='POST':
            guard()
            if not c.execute("""INSERT INTO wholesale_accounts(customer_id,company,registration_reference,website,application)
              VALUES(%s,%s,%s,%s,%s) ON CONFLICT(customer_id) DO UPDATE SET company=excluded.company,registration_reference=excluded.registration_reference,website=excluded.website,application=excluded.application,status='pending',reviewed_by=NULL,reviewed_at=NULL WHERE wholesale_accounts.status!='approved' RETURNING customer_id""",(session['customer'],field('company',200),field('registration',200,False),field('website',250,False),field('application',2000))).fetchone():abort(409)
            return redirect(url_for('ops.wholesale_apply'))
        row=c.execute("SELECT * FROM wholesale_accounts WHERE customer_id=%s",(session['customer'],)).fetchone()
    return view('Wholesale account',wholesale_form=True,wholesale_status=row)
@bp.post('/staff/wholesale/<int:cid>/')
@staff_required
def wholesale_review(cid):
    guard();status=field('status',20)
    if status not in ('approved','rejected') or request.form.get('confirm')!='yes':abort(400)
    with db() as c:
        if not c.execute("UPDATE wholesale_accounts SET status=%s,reviewed_by=%s,reviewed_at=now() WHERE customer_id=%s RETURNING customer_id",(status,session['staff'],cid)).fetchone():abort(404)
        audit(c,status,'wholesale_account',cid)
    return redirect(url_for('ops.admin'))
@bp.route('/account/rewards/',methods=['GET','POST'])
@customer_required
def redeem():
    with db() as c:
        u=c.execute("SELECT id,verified_at FROM customers WHERE id=%s FOR UPDATE",(session['customer'],)).fetchone()
        if not u or not u['verified_at']:abort(403)
        balance=c.execute("SELECT coalesce(sum(points),0) AS total FROM loyalty_ledger WHERE customer_id=%s",(u['id'],)).fetchone()['total']
        held=c.execute("SELECT coalesce(sum(points),0) AS total FROM redemption_requests WHERE customer_id=%s AND status='requested'",(u['id'],)).fetchone()['total']
        if request.method=='POST':
            guard();points=number('points',1,100000)
            if points>balance-held:abort(409)
            c.execute("INSERT INTO redemption_requests(id,customer_id,points,description) VALUES(%s,%s,%s,%s)",(uuid.uuid4(),u['id'],points,field('description',500)))
            return redirect(url_for('ops.redeem'))
        rows=c.execute("SELECT id,points,description,status FROM redemption_requests WHERE customer_id=%s ORDER BY created_at DESC LIMIT 100",(u['id'],)).fetchall()
    return view('Rewards requests',redeem_form=True,balance=balance,available=balance-held,redemptions=rows)
@bp.post('/account/rewards/<uuid:rid>/cancel/')
@customer_required
def redeem_cancel(rid):
    guard()
    with db() as c:
        c.execute("SELECT id FROM customers WHERE id=%s FOR UPDATE",(session['customer'],))
        if not c.execute("UPDATE redemption_requests SET status='cancelled',resolved_at=now() WHERE id=%s AND customer_id=%s AND status='requested' RETURNING id",(rid,session['customer'])).fetchone():abort(409)
    return redirect(url_for('ops.redeem'))
@bp.post('/staff/reward/<uuid:rid>/')
@staff_required
def redeem_review(rid):
    guard();status=field('status',20)
    if status not in ('fulfilled','rejected') or request.form.get('confirm')!='yes':abort(400)
    with db() as c:
        preliminary=c.execute("SELECT customer_id FROM redemption_requests WHERE id=%s",(rid,)).fetchone()
        if not preliminary:abort(404)
        c.execute("SELECT id FROM customers WHERE id=%s FOR UPDATE",(preliminary['customer_id'],))
        r=c.execute("SELECT * FROM redemption_requests WHERE id=%s FOR UPDATE",(rid,)).fetchone()
        if r['status']!='requested':abort(409)
        if status=='fulfilled':
            balance=c.execute("SELECT coalesce(sum(points),0) AS total FROM loyalty_ledger WHERE customer_id=%s",(r['customer_id'],)).fetchone()['total']
            if balance<r['points']:abort(409)
            c.execute("INSERT INTO loyalty_ledger(customer_id,points,reason,redemption_id) VALUES(%s,%s,'staff-confirmed reward',%s)",(r['customer_id'],-r['points'],rid))
        c.execute("UPDATE redemption_requests SET status=%s,resolved_at=now(),staff_id=%s WHERE id=%s",(status,session['staff'],rid));audit(c,status,'redemption',rid)
    return redirect(url_for('ops.admin'))
