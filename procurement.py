"""Private procurement, receiving and inventory history. No external PO transmission."""
import uuid,re
from datetime import date
from flask import abort,request,session,redirect,url_for,render_template
from operations import bp,db,guard,field,number,audit,staff_required,csrf
def view(title,**kw):return render_template('procurement.html',title=title,csrf=csrf(),**kw)
@bp.get('/staff/procurement/')
@staff_required
def procurement():
    with db() as c:
        suppliers=c.execute('SELECT * FROM suppliers ORDER BY id DESC LIMIT 200').fetchall()
        offers=c.execute("SELECT o.*,s.legal_name,v.sku FROM supplier_offers o JOIN suppliers s ON s.id=o.supplier_id JOIN variants v ON v.id=o.variant_id ORDER BY o.id DESC LIMIT 200").fetchall()
        variants=c.execute('SELECT id,sku,available_qty FROM variants ORDER BY sku LIMIT 500').fetchall()
        orders=c.execute('SELECT p.*,s.legal_name FROM purchase_orders p JOIN suppliers s ON s.id=p.supplier_id ORDER BY created_at DESC LIMIT 100').fetchall()
        movements=c.execute('SELECT m.*,v.sku FROM inventory_movements m JOIN variants v ON v.id=m.variant_id ORDER BY m.id DESC LIMIT 200').fetchall()
    return view('Procurement and inventory',suppliers=suppliers,offers=offers,variants=variants,orders=orders,movements=movements)
@bp.post('/staff/supplier/')
@staff_required
def supplier():
    guard();role=field('role',20);code=field('country',2,False).upper()
    if role not in ('manufacturer','distributor','wholesaler','other'):abort(400)
    with db() as c:
        if code and not c.execute('SELECT code FROM country_registry WHERE code=%s',(code,)).fetchone():abort(400)
        r=c.execute("INSERT INTO suppliers(legal_name,reference,country_code,contact_email,role) VALUES(%s,%s,%s,%s,%s) ON CONFLICT(reference) DO NOTHING RETURNING id",(field('name',200),field('reference',100),code or None,field('email',254,False),role)).fetchone()
        if not r:abort(409)
        audit(c,'create','supplier',r['id'])
    return redirect(url_for('ops.procurement'))
@bp.post('/staff/supplier/<int:sid>/review/')
@staff_required
def supplier_review(sid):
    guard();state=field('state',20)
    if state not in ('approved','suspended') or request.form.get('confirm')!='yes':abort(400)
    with db() as c:
        if not c.execute('UPDATE suppliers SET status=%s,review_notes=%s WHERE id=%s RETURNING id',(state,field('notes',2000),sid)).fetchone():abort(404)
        audit(c,state,'supplier',sid)
    return redirect(url_for('ops.procurement'))
@bp.post('/staff/supplier/offer/')
@staff_required
def offer():
    guard();sid=number('supplier_id',1);vid=number('variant_id',1);currency=field('currency',3).upper()
    try:valid=date.fromisoformat(field('valid_until',10))
    except ValueError:abort(400)
    if valid<date.today() or not re.fullmatch('[A-Z]{3}',currency):abort(400)
    with db() as c:
        if not c.execute("SELECT id FROM suppliers WHERE id=%s AND status='approved'",(sid,)).fetchone():abort(409)
        r=c.execute("""INSERT INTO supplier_offers(supplier_id,variant_id,supplier_sku,currency,unit_cost_minor,minimum_qty,lead_days,valid_until) VALUES(%s,%s,%s,%s,%s,%s,%s,%s)
        ON CONFLICT(supplier_id,variant_id,supplier_sku) DO UPDATE SET currency=excluded.currency,unit_cost_minor=excluded.unit_cost_minor,minimum_qty=excluded.minimum_qty,lead_days=excluded.lead_days,valid_until=excluded.valid_until RETURNING id""",(sid,vid,field('supplier_sku',100),currency,number('cost'),number('minimum',1),number('lead_days',0,3650),valid)).fetchone()
        audit(c,'record','supplier_offer',r['id'])
    return redirect(url_for('ops.procurement'))
@bp.post('/staff/purchase/')
@staff_required
def purchase_create():
    guard();sid=number('supplier_id',1);currency=field('currency',3).upper()
    if not re.fullmatch('[A-Z]{3}',currency):abort(400)
    oid=uuid.uuid4()
    with db() as c:
        if not c.execute("SELECT id FROM suppliers WHERE id=%s AND status='approved'",(sid,)).fetchone():abort(409)
        c.execute("INSERT INTO purchase_orders(id,supplier_id,currency,created_by) VALUES(%s,%s,%s,%s)",(oid,sid,currency,session['staff']))
        audit(c,'create','purchase_order',oid)
    return redirect(url_for('ops.purchase_detail',oid=oid))
@bp.get('/staff/purchase/<uuid:oid>/')
@staff_required
def purchase_detail(oid):
    with db() as c:
        o=c.execute('SELECT p.*,s.legal_name FROM purchase_orders p JOIN suppliers s ON s.id=p.supplier_id WHERE p.id=%s',(oid,)).fetchone()
        if not o:abort(404)
        items=c.execute('SELECT i.*,v.sku FROM purchase_items i JOIN variants v ON v.id=i.variant_id WHERE po_id=%s ORDER BY i.id',(oid,)).fetchall()
        offers=c.execute("SELECT o.*,v.sku FROM supplier_offers o JOIN variants v ON v.id=o.variant_id WHERE o.supplier_id=%s AND o.currency=%s AND o.valid_until>=current_date ORDER BY v.sku",(o['supplier_id'],o['currency'])).fetchall()
    return view('Purchase order',order=o,items=items,offers=offers,total=sum(i['quantity']*i['unit_cost_minor'] for i in items))
@bp.post('/staff/purchase/<uuid:oid>/line/')
@staff_required
def purchase_line(oid):
    guard();offer_id=number('offer_id',1);qty=number('quantity',1,100000000)
    with db() as c:
        o=c.execute("SELECT * FROM purchase_orders WHERE id=%s AND status='draft' FOR UPDATE",(oid,)).fetchone()
        if not o:abort(409)
        r=c.execute("SELECT * FROM supplier_offers WHERE id=%s AND supplier_id=%s AND currency=%s AND valid_until>=current_date FOR SHARE",(offer_id,o['supplier_id'],o['currency'])).fetchone()
        if not r or qty<r['minimum_qty']:abort(409)
        c.execute("INSERT INTO purchase_items(po_id,variant_id,quantity,unit_cost_minor,source_offer_id) VALUES(%s,%s,%s,%s,%s) ON CONFLICT(po_id,variant_id) DO UPDATE SET quantity=excluded.quantity,unit_cost_minor=excluded.unit_cost_minor,source_offer_id=excluded.source_offer_id",(oid,r['variant_id'],qty,r['unit_cost_minor'],r['id']))
        audit(c,'line','purchase_order',oid)
    return redirect(url_for('ops.purchase_detail',oid=oid))
@bp.post('/staff/purchase/<uuid:oid>/state/')
@staff_required
def purchase_state(oid):
    guard();state=field('state',20)
    if state not in ('issued','cancelled') or request.form.get('confirm')!='yes':abort(400)
    with db() as c:
        o=c.execute("SELECT * FROM purchase_orders WHERE id=%s FOR UPDATE",(oid,)).fetchone()
        if not o or o['status']!='draft':abort(409)
        ref=field('reference',200,False)
        if state=='issued':
            if not ref or not c.execute("SELECT id FROM suppliers WHERE id=%s AND status='approved' FOR SHARE",(o['supplier_id'],)).fetchone():abort(409)
            lines=c.execute("SELECT * FROM purchase_items WHERE po_id=%s ORDER BY id FOR UPDATE",(oid,)).fetchall()
            if not lines:abort(409)
            # Revalidate the exact offer at issue time; a stale draft must be
            # re-selected, never silently repriced or inferred from another offer.
            for line in lines:
                offer=c.execute("SELECT * FROM supplier_offers WHERE id=%s AND supplier_id=%s AND variant_id=%s AND currency=%s AND valid_until>=current_date FOR SHARE",(line['source_offer_id'],o['supplier_id'],line['variant_id'],o['currency'])).fetchone()
                if not offer or offer['unit_cost_minor']!=line['unit_cost_minor'] or offer['minimum_qty']>line['quantity']:abort(409)
        c.execute('UPDATE purchase_orders SET status=%s,reference=%s WHERE id=%s',(state,ref,oid))
        audit(c,state,'purchase_order',oid)
    return redirect(url_for('ops.purchase_detail',oid=oid))
@bp.post('/staff/purchase/<uuid:oid>/receive/')
@staff_required
def receive(oid):
    guard();item=number('item_id',1);qty=number('quantity',1,100000000);ref=field('receipt_reference',200)
    if request.form.get('confirm')!='yes':abort(400)
    with db() as c:
        o=c.execute("SELECT id FROM purchase_orders WHERE id=%s AND status='issued' FOR UPDATE",(oid,)).fetchone()
        if not o:abort(409)
        line=c.execute("SELECT * FROM purchase_items WHERE id=%s AND po_id=%s FOR UPDATE",(item,oid)).fetchone()
        if not line or qty>line['quantity']-line['received_qty']:abort(409)
        r=c.execute("INSERT INTO purchase_receipts(item_id,quantity,lot_reference,receipt_reference,staff_id) VALUES(%s,%s,%s,%s,%s) ON CONFLICT(receipt_reference) DO NOTHING RETURNING id",(item,qty,field('lot',200),ref,session['staff'])).fetchone()
        if not r:abort(409)
        c.execute("SELECT set_config('hfo.inventory_reason','purchase_receipt',true),set_config('hfo.inventory_reference',%s,true)",(ref,))
        c.execute('UPDATE variants SET available_qty=available_qty+%s WHERE id=%s',(qty,line['variant_id']))
        c.execute('UPDATE purchase_items SET received_qty=received_qty+%s WHERE id=%s',(qty,item))
        if not c.execute('SELECT id FROM purchase_items WHERE po_id=%s AND received_qty<quantity LIMIT 1',(oid,)).fetchone():c.execute("UPDATE purchase_orders SET status='received' WHERE id=%s",(oid,))
        audit(c,'receive','purchase_receipt',r['id'])
    return redirect(url_for('ops.purchase_detail',oid=oid))
