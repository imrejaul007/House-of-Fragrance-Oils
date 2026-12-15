"""Private, append-only correspondence for a verified sourcing request."""
from flask import abort, redirect, request, session, url_for
from operations import bp, db, customer_required, staff_required, audit, field, guard, view
from buyer_support import verified
import release


@bp.get('/staff/inbox/')
@staff_required
def inbox():
    offset=release.offset_arg(25)
    with db() as c:
        rows=c.execute("""
            SELECT e.id,e.country,m.created_at
            FROM sourcing_messages m JOIN enquiries e ON e.id=m.enquiry_id
            WHERE m.customer_id IS NOT NULL AND e.status<>'closed'
              AND NOT EXISTS (SELECT 1 FROM sourcing_messages newer
                              WHERE newer.enquiry_id=m.enquiry_id AND newer.id>m.id)
            ORDER BY m.id DESC LIMIT 26 OFFSET %s""",(offset,)).fetchall()
    return view('Buyer messages awaiting reply',inbox=rows[:25],**release.paging(rows,offset,25))


@bp.route('/staff/enquiry/<uuid:eid>/messages/',methods=['GET','POST'])
@staff_required
def staff_messages(eid):
    return thread(eid,True)


@bp.route('/account/requests/<uuid:eid>/',methods=['GET','POST'])
@customer_required
def customer_messages(eid):
    return thread(eid,False)


def thread(eid,staff):
    posting=request.method=='POST'
    if posting:
        guard()
        body=field('body',2000)
        if chr(0) in body:abort(400)
    with db() as c:
        recipient=None if staff else verified(c)
        sql='SELECT id,email,country,request,status,created_at FROM enquiries WHERE id=%s'
        if not staff:sql+=' AND email=%s'
        if posting:sql+=' FOR UPDATE'
        row=c.execute(sql,(eid,) if staff else (eid,recipient['email'])).fetchone()
        if not row:abort(404)
        if posting:
            if row['status']=='closed':abort(409)
            saved=c.execute("""
                INSERT INTO sourcing_messages(enquiry_id,staff_id,customer_id,body)
                VALUES(%s,%s,%s,%s) RETURNING id""",
                (eid,session['staff'] if staff else None,None if staff else recipient['id'],body)).fetchone()
            if staff:
                audit(c,'reply','sourcing_message',saved['id'])
                c.execute("UPDATE enquiries SET status='reviewed' WHERE id=%s AND status='new'",(eid,))
            return redirect(url_for(request.endpoint,eid=eid),303)
        offset=release.offset_arg(25)
        messages=c.execute("""
            SELECT staff_id IS NOT NULL AS from_team,body,created_at FROM sourcing_messages
            WHERE enquiry_id=%s ORDER BY id DESC LIMIT 26 OFFSET %s""",(eid,offset)).fetchall()
        packs=c.execute("""SELECT v.sku,i.quantity FROM enquiry_items i
            JOIN variants v ON v.id=i.variant_id WHERE i.enquiry_id=%s ORDER BY i.id""",(eid,)).fetchall()
    return view('Sourcing conversation',conversation=row,team_view=staff,thread_packs=packs,
                messages=messages[:25],**release.paging(messages,offset,25))
