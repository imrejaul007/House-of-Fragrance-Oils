"""Record independently reconciled invoice references. Never issue invoices or move funds."""
from datetime import date
from flask import abort, request, redirect, session, url_for, jsonify
from operations import bp, db, staff_required, guard, field, number, audit, view
from commerce import order_data
import release


def invoice_rows(c,oid):
    return c.execute("""SELECT id,reference,issued_on,currency,total_minor,tax_minor,voided_at
                        FROM invoice_records WHERE order_id=%s ORDER BY id DESC""",(oid,)).fetchall()


@bp.post('/staff/order/<uuid:oid>/invoice/')
@staff_required
def reconcile_invoice(oid):
    guard()
    if request.form.get('confirm')!='yes':abort(400)
    reference=field('reference',120)
    if any(ord(ch)<32 for ch in reference):abort(400)
    action=field('action',10)
    with db() as c:
        locked=c.execute("SELECT status FROM orders WHERE id=%s FOR UPDATE",(oid,)).fetchone()
        if not locked:abort(404)
        if locked['status'] not in ('paid','fulfilled'):abort(409)
        if action=='record':
            try:issued=date.fromisoformat(field('issued_on',10))
            except ValueError:abort(400)
            if issued>date.today():abort(400)
            currency=field('currency',3).upper()
            total=number('total_minor',0,2**63-1)
            tax=number('tax_minor',0,total)
            order,_,expected=order_data(c,oid)
            if (total,tax,currency)!=(expected,order['tax_minor'],order['currency']):
                return view('Invoice mismatch',error='Check the invoice currency, tax and original total against the order before recording it.'),409
            row=c.execute("""INSERT INTO invoice_records(order_id,reference,issued_on,currency,total_minor,tax_minor,staff_id)
                VALUES(%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING id""",
                (oid,reference,issued,currency,total,tax,session['staff'])).fetchone()
        elif action=='void':
            row=c.execute("""UPDATE invoice_records SET voided_at=now(),voided_by=%s,void_reference=%s
                WHERE id=%s AND order_id=%s AND voided_at IS NULL RETURNING id""",
                (session['staff'],reference,number('invoice_id',1,2**63-1),oid)).fetchone()
        else:abort(400)
        if not row:abort(409)
        audit(c,action,'invoice_record',row['id'])
    return redirect(url_for('ops.staff_order',oid=oid),303)


LEDGER="""
SELECT o.id,o.created_at,o.currency,o.status,o.tax_minor,o.shipping_minor,
       o.payment_reference,i.reference AS invoice,i.issued_on,
       lines.subtotal+o.shipping_minor+o.tax_minor AS gross,
       refunds.amount AS refunded,lines.subtotal+o.shipping_minor+o.tax_minor-refunds.amount AS net,
       shipments.n AS shipment_count
FROM orders o
LEFT JOIN invoice_records i ON i.order_id=o.id AND i.voided_at IS NULL
CROSS JOIN LATERAL (SELECT coalesce(sum(quantity*unit_price_minor::numeric),0) AS subtotal
    FROM order_items WHERE order_id=o.id) lines
CROSS JOIN LATERAL (SELECT coalesce(sum(amount_minor),0) AS amount FROM refund_records WHERE order_id=o.id) refunds
CROSS JOIN LATERAL (SELECT count(*) AS n FROM shipment_records WHERE order_id=o.id) shipments
WHERE o.status IN ('paid','fulfilled')
ORDER BY o.created_at DESC,o.id DESC LIMIT 51 OFFSET %s
"""


@bp.get('/staff/reconciliation/')
@staff_required
def reconciliation():
    offset=release.offset_arg(50)
    with db() as c:
        rows=c.execute(LEDGER,(offset,)).fetchall()
    pagination=release.paging(rows,offset,50)
    if request.args.get('format')=='json':
        response=jsonify(records=rows[:50],amount_unit='minor',next_offset=offset+50 if len(rows)>50 else None)
        response.headers['Content-Disposition']='attachment; filename="reconciliation-'+str(offset)+'.json"'
        return response
    return view('Payment and invoice reconciliation',ledger=rows[:50],ledger_offset=offset,**pagination)
