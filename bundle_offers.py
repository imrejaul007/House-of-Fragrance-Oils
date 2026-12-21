"""Exact-basket wholesale ordering; no inferred delivery, tax or compliance."""
import hashlib
import os
import re
import uuid
from collections import defaultdict
from datetime import date,timedelta
from flask import abort,redirect,request,session,url_for
from operations import bp,db,guard,field,number,audit,view,customer_required,staff_required
from direct_offers import BASE,EVIDENCE,postal
import live_checkout
import release

def enabled():
    return os.getenv("ENABLE_BUNDLE_OFFERS")=="1" and live_checkout.enabled()

def basket_key(pairs):
    return hashlib.sha256(";".join(f"{int(v)}:{int(q)}" for v,q in sorted(pairs,key=lambda p:int(p[0]))).encode()).hexdigest()

def current_basket_key():
    b=session.get("basket",{})
    if not 2<=len(b)<=15:return None
    return basket_key(b.items())

def requested_lines(raw):
    rows={}
    for line in raw.splitlines():
        if not line.strip():continue
        fields=[s.strip() for s in line.split("|")]
        if len(fields)!=3:abort(400)
        sku,q,ml=fields
        if (not sku or len(sku)>100 or sku in rows or not re.fullmatch(r"[0-9]{1,5}",q)
                or not re.fullmatch(r"[0-9]{1,6}",ml) or not 1<=int(q)<=10000
                or not 1<=int(ml)<=100000):abort(400)
        rows[sku]=(int(q),int(ml))
    if not 2<=len(rows)<=15:abort(400)
    return rows

def quantity_price(c,vid,quantity):
    return c.execute("""SELECT coalesce((SELECT t.unit_price_minor FROM wholesale_tiers t
        WHERE t.variant_id=v.id AND t.minimum_qty<=%s AND t.retired_at IS NULL
        ORDER BY t.minimum_qty DESC LIMIT 1),v.price_minor) AS price
        FROM variants v WHERE v.id=%s""",(quantity,vid)).fetchone()["price"]

def valid_totals(lines):
    volumes=defaultdict(int)
    amount=0
    for line in lines:
        volumes[line["product_id"]]+=line["quantity"]*line["pack_volume_ml"]
        amount+=line["quantity"]*line["unit_price_minor"]
    return amount if volumes and min(volumes.values())>=100 and 30000<=amount<=99999999 else None

def eligible_lines(c,header,lock=False):
    # Header lock is acquired first during claim. Variant locks are ordered to
    # match the existing quotation reservation/cancellation workflow.
    rows=c.execute("""SELECT v.id AS variant_id,p.id AS product_id,v.sku,p.name,v.pack_label,
        v.available_qty,l.sku_snapshot,l.name_snapshot,l.pack_snapshot,l.quantity,l.pack_volume_ml,
        l.unit_price_minor,l.product_id AS original_product_id"""+BASE+
        """ JOIN bundle_offer_lines l ON l.variant_id=v.id WHERE l.offer_id=%s
        AND v.active AND v.currency='USD' AND v.price_minor IS NOT NULL AND """+
        release.product_condition()+EVIDENCE+" ORDER BY v.id"+
        (" FOR UPDATE OF v FOR SHARE OF p" if lock else ""),(header["id"],)).fetchall()
    if len(rows)!=header["line_count"]:return None
    if basket_key((r["variant_id"],r["quantity"]) for r in rows)!=header["basket_key"]:return None
    for r in rows:
        if (r["product_id"]!=r["original_product_id"] or r["sku"]!=r["sku_snapshot"]
                or r["name"]!=r["name_snapshot"] or r["pack_label"]!=r["pack_snapshot"]
                or r["available_qty"]<r["quantity"]
                or quantity_price(c,r["variant_id"],r["quantity"])!=r["unit_price_minor"]):
            return None
    if valid_totals(rows)!=header["merchandise_minor"]:return None
    return rows

@bp.route("/staff/bundle-offers/",methods=["GET","POST"])
@staff_required
def staff_bundle_offers():
    if request.method=="POST":
        guard()
        wanted=requested_lines(field("lines",4000))
        country=field("country",2).upper()
        zone=postal(field("postal_code",20))
        try:expiry=date.fromisoformat(field("valid_until",10))
        except ValueError:abort(400)
        if (not re.fullmatch(r"[A-Z]{2}",country) or not date.today()<expiry<=date.today()+timedelta(days=30)
                or request.form.get("confirm")!="yes"):abort(400)
        shipping=number("shipping_minor",0,99999999);tax=number("tax_minor",0,99999999)
        carrier=field("carrier",100);service=field("service",100)
        ref=field("carrier_reference",200);terms=field("terms_reference",200)
        delivery=field("delivery_terms",1000)
        with db() as c:
            if not c.execute("SELECT 1 FROM country_registry WHERE code=%s",(country,)).fetchone():abort(400)
            rows=c.execute("""SELECT v.id AS variant_id,p.id AS product_id,v.sku,p.name,v.pack_label,
                v.available_qty"""+BASE+" WHERE v.sku=ANY(%s) AND v.active AND v.currency='USD' AND v.price_minor IS NOT NULL AND "+
                release.product_condition()+EVIDENCE+" ORDER BY v.id FOR UPDATE OF v FOR SHARE OF p",(list(wanted),)).fetchall()
            if len(rows)!=len(wanted):abort(409)
            for r in rows:
                q,ml=wanted[r["sku"]];price=quantity_price(c,r["variant_id"],q)
                if not price or not 0<price<=99999999 or r["available_qty"]<q:abort(409)
                r.update(quantity=q,pack_volume_ml=ml,unit_price_minor=price)
            subtotal=valid_totals(rows)
            if subtotal is None or subtotal+shipping+tax>99999999:abort(409)
            oid=uuid.uuid4()
            key=basket_key((r["variant_id"],r["quantity"]) for r in rows)
            c.execute("""INSERT INTO bundle_offers(id,basket_key,line_count,merchandise_minor,shipping_minor,tax_minor,
                country_code,postal_code,carrier,service,carrier_reference,terms_reference,delivery_terms,valid_until,approved_by)
                VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (oid,key,len(rows),subtotal,shipping,tax,country,zone,carrier,service,ref,terms,delivery,expiry,session["staff"]))
            for r in rows:
                c.execute("""INSERT INTO bundle_offer_lines(offer_id,variant_id,product_id,sku_snapshot,name_snapshot,
                    pack_snapshot,pack_volume_ml,quantity,unit_price_minor) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (oid,r["variant_id"],r["product_id"],r["sku"],r["name"],r["pack_label"],r["pack_volume_ml"],r["quantity"],r["unit_price_minor"]))
            audit(c,"approve","bundle_offer",oid)
        return redirect(url_for("ops.staff_bundle_offers"),303)
    n=release.offset_arg(100)
    with db() as c:
        rows=c.execute("""SELECT *,merchandise_minor+shipping_minor+tax_minor AS total FROM bundle_offers
            ORDER BY approved_at DESC,id LIMIT 101 OFFSET %s""",(n,)).fetchall()
        for r in rows[:100]:
            r["lines"]=c.execute("""SELECT sku_snapshot AS sku,name_snapshot AS name,pack_snapshot AS pack_label,
                quantity,unit_price_minor,pack_volume_ml FROM bundle_offer_lines WHERE offer_id=%s ORDER BY variant_id""",(r["id"],)).fetchall()
        unpaid=c.execute("""SELECT a.order_id,o.quote_expires_at,l.status AS payment_status
            FROM bundle_offer_claims a JOIN orders o ON o.id=a.order_id JOIN live_quote_checkouts l ON l.order_id=o.id
            WHERE o.status='confirmed' AND o.quote_expires_at<=now() ORDER BY o.quote_expires_at LIMIT 100""").fetchall()
    return view("Fixed multi-SKU offers",bundle_staff=True,bundle_rows=rows[:100],bundle_active=enabled(),
                bundle_expired=unpaid,**release.paging(rows,n))

@bp.post("/staff/bundle-offers/<uuid:oid>/retire/")
@staff_required
def retire_bundle_offer(oid):
    guard()
    if request.form.get("confirm")!="yes":abort(400)
    with db() as c:
        if not c.execute("UPDATE bundle_offers SET retired_at=now() WHERE id=%s AND retired_at IS NULL RETURNING id",(oid,)).fetchone():abort(409)
        audit(c,"retire","bundle_offer",oid)
    return redirect(url_for("ops.staff_bundle_offers"),303)

def matching_headers(c,key):
    return c.execute("""SELECT *,merchandise_minor+shipping_minor+tax_minor AS total FROM bundle_offers
        WHERE basket_key=%s AND retired_at IS NULL
        AND (valid_until+1)::timestamp AT TIME ZONE 'UTC'>now()+interval '2 hours'
        ORDER BY country_code,postal_code,valid_until,id LIMIT 30""",(key,)).fetchall()

@bp.get("/basket/fixed-offers/")
def basket_fixed_offers():
    if not enabled():abort(404)
    key=current_basket_key()
    results=[]
    if key:
        with db() as c:
            for h in matching_headers(c,key):
                lines=eligible_lines(c,h)
                if lines:
                    # Internal approval and carrier references are never rendered.
                    h["lines"]=lines
                    results.append(h)
    return view("Approved offers for your basket",bundle_buyer=True,bundle_rows=results)

@bp.post("/account/bundle-order/<uuid:oid>/")
@customer_required
def claim_bundle_offer(oid):
    guard()
    if not enabled():abort(503)
    if request.form.get("confirm")!="yes":abort(400)
    zone=postal(field("postal_code",20));country=field("country",2).upper()
    address=field("address",600);receiver=field("receiver",150);phone=field("phone",80)
    cid=session["customer"]
    with db() as c:
        buyer=c.execute("SELECT id,email,name FROM customers WHERE id=%s AND verified_at IS NOT NULL FOR UPDATE",(cid,)).fetchone()
        if not buyer:abort(403)
        prior=c.execute("SELECT order_id FROM bundle_offer_claims WHERE offer_id=%s AND customer_id=%s",(oid,cid)).fetchone()
        if prior:return redirect(url_for("ops.customer_order",oid=prior["order_id"]),303)
        h=c.execute("""SELECT *,merchandise_minor+shipping_minor+tax_minor AS total FROM bundle_offers
            WHERE id=%s AND retired_at IS NULL AND (valid_until+1)::timestamp AT TIME ZONE 'UTC'>now()+interval '2 hours'
            FOR UPDATE""",(oid,)).fetchone()
        if (not h or current_basket_key()!=h["basket_key"] or country!=h["country_code"]
                or zone!=h["postal_code"] or request.form.get("total_minor")!=str(h["total"])):abort(409)
        lines=eligible_lines(c,h,lock=True)
        if not lines:abort(409)
        eid=uuid.uuid4();order=uuid.uuid4()
        message=f"Fixed basket order; delivery recipient: {receiver}\nAddress: {address}\nPostal code: {zone}\nCountry: {country}\nTelephone: {phone}"
        c.execute("""INSERT INTO enquiries(id,name,email,country,request,status) VALUES(%s,%s,%s,%s,%s,'quoted')""",
            (eid,buyer["name"],buyer["email"],country,message))
        for r in lines:
            c.execute("INSERT INTO enquiry_items(enquiry_id,variant_id,quantity) VALUES(%s,%s,%s)",(eid,r["variant_id"],r["quantity"]))
        freight=c.execute("""INSERT INTO delivery_quotes(enquiry_id,carrier,service,currency,amount_minor,reference,valid_until)
            VALUES(%s,%s,%s,'USD',%s,%s,%s) RETURNING id""",
            (eid,h["carrier"],h["service"],h["shipping_minor"],h["carrier_reference"],h["valid_until"])).fetchone()["id"]
        c.execute("""INSERT INTO orders(id,customer_id,currency,enquiry_id,status,destination,notes,
            shipping_minor,tax_minor,quote_expires_at,freight_quote_id,accepted_at)
            VALUES(%s,%s,'USD',%s,'confirmed',%s,%s,%s,%s,now()+interval '2 hours',%s,now())""",
            (order,cid,eid,country+" "+zone,"Fixed basket offer. No payment taken on reservation. "+h["delivery_terms"],
            h["shipping_minor"],h["tax_minor"],freight))
        for r in lines:
            c.execute("""INSERT INTO order_items(order_id,variant_id,sku_snapshot,unit_price_minor,quantity,name_snapshot,pack_snapshot)
                VALUES(%s,%s,%s,%s,%s,%s,%s)""",(order,r["variant_id"],r["sku"],r["unit_price_minor"],r["quantity"],r["name"],r["pack_label"]))
            if not c.execute("""UPDATE variants SET available_qty=available_qty-%s WHERE id=%s
                AND active AND available_qty>=%s RETURNING id""",(r["quantity"],r["variant_id"],r["quantity"])).fetchone():abort(409)
        c.execute("INSERT INTO bundle_offer_claims(offer_id,customer_id,order_id) VALUES(%s,%s,%s)",(oid,cid,order))
        c.execute("""INSERT INTO live_quote_checkouts(order_id,attempt_key,amount_minor,currency,authorized_by)
            VALUES(%s,%s,%s,'USD',%s)""",(order,uuid.uuid4(),h["total"],h["approved_by"]))
    session.pop("basket",None);session.pop("basket_nonce",None)
    return redirect(url_for("ops.customer_order",oid=order),303)
