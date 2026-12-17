"""Limited self-service wholesale checkout, never enabled by default.

Only exact, approved single-SKU delivery offers are accepted. No inferred shipping,
tax or material compatibility. Reserving stock does not charge the customer.
"""
import os
import re
import uuid
from datetime import date,timedelta
from flask import abort,redirect,request,session,url_for
from operations import bp,db,guard,field,number,audit,view,customer_required,staff_required
import release
import live_checkout
from catalog import CURRENT

def enabled():
    return os.getenv("ENABLE_DIRECT_OFFERS")=="1" and live_checkout.enabled()

def postal(raw):
    if not re.fullmatch(r"[A-Za-z0-9 -]{1,20}",raw):abort(400)
    value=raw.replace(" ","").upper()
    if not value or not any(x.isalnum() for x in value):abort(400)
    return value

# Fragrance-only pilot. A current document of each type is required, but presence
# is not proof of regulatory suitability; staff must verify applicability.
EVIDENCE=""" AND dep.slug='fragrance-oils' AND p.origin_country IS NOT NULL
    AND EXISTS(SELECT 1 FROM product_images i WHERE i.product_id=p.id AND i.approved_at IS NOT NULL AND btrim(i.alt_text)<>'')
    AND (SELECT count(DISTINCT x.kind) FROM documents x WHERE x.product_id=p.id
        AND x.kind IN ('SDS','IFRA','ALLERGEN','SPEC') AND """+CURRENT+""")=4"""
BASE=""" FROM variants v JOIN products p ON p.id=v.product_id
    JOIN collections co ON co.id=p.collection_id JOIN departments dep ON dep.id=co.department_id """
PRICE="""coalesce((SELECT t.unit_price_minor FROM wholesale_tiers t WHERE t.variant_id=v.id
    AND t.minimum_qty<=o.quantity AND t.retired_at IS NULL ORDER BY t.minimum_qty DESC LIMIT 1),v.price_minor)"""
PUBLIC_WHERE="""o.retired_at IS NULL AND (o.valid_until+1)::timestamp AT TIME ZONE 'UTC'>now()+interval '2 hours'
    AND v.active AND v.currency='USD' AND v.price_minor IS NOT NULL AND v.available_qty>=o.quantity
    AND v.sku=o.sku_snapshot AND v.pack_label=o.pack_snapshot AND p.name=o.name_snapshot
    AND o.unit_price_minor="""+PRICE+""" AND """
PUBLIC_FIELDS="""o.id,o.quantity,o.pack_volume_ml,o.unit_price_minor,o.country_code,o.postal_code,
    o.shipping_minor,o.tax_minor,o.carrier,o.service,o.valid_until,p.slug,p.name,v.sku,v.pack_label,
    (o.unit_price_minor*o.quantity+o.shipping_minor+o.tax_minor) AS total"""

def offers(c,slug=None,oid=None,lock=False):
    where=PUBLIC_WHERE+release.product_condition()+EVIDENCE
    args=[]
    if slug is not None:
        where+=" AND p.slug=%s";args.append(slug)
    if oid is not None:
        where+=" AND o.id=%s";args.append(oid)
    # Offer row and variant lock serialize retire, stock and pricing updates.
    return c.execute("SELECT "+PUBLIC_FIELDS+",o.variant_id,o.approved_by,o.carrier_reference,o.terms_reference"
        +BASE+" JOIN direct_offers o ON o.variant_id=v.id WHERE "+where+
        " ORDER BY o.valid_until,o.id LIMIT 50"+(" FOR UPDATE OF o,v FOR SHARE OF p" if lock else ""),args).fetchall()

@bp.route("/staff/direct-offers/",methods=["GET","POST"])
@staff_required
def staff_direct_offers():
    if request.method=="POST":
        guard()
        sku=field("sku",100)
        quantity=number("quantity",1,10000)
        volume=number("pack_volume_ml",1,100000)
        shipping=number("shipping_minor",0,99999999)
        tax=number("tax_minor",0,99999999)
        country=field("country",2).upper()
        zone=postal(field("postal_code",20))
        try:expiry=date.fromisoformat(field("valid_until",10))
        except ValueError:abort(400)
        if (quantity*volume<100 or not re.fullmatch(r"[A-Z]{2}",country)
                or not date.today()<expiry<=date.today()+timedelta(days=30)
                or request.form.get("confirm")!="yes"):abort(400)
        carrier=field("carrier",100);service=field("service",100)
        ref=field("carrier_reference",200);terms=field("terms_reference",200)
        with db() as c:
            if not c.execute("SELECT 1 FROM country_registry WHERE code=%s",(country,)).fetchone():abort(400)
            pack=c.execute("""SELECT v.id,v.sku,v.pack_label,p.name,v.available_qty,
                coalesce((SELECT t.unit_price_minor FROM wholesale_tiers t WHERE t.variant_id=v.id
                    AND t.minimum_qty<=%s AND t.retired_at IS NULL ORDER BY t.minimum_qty DESC LIMIT 1),v.price_minor) AS price"""
                +BASE+" WHERE v.sku=%s AND v.active AND v.currency='USD' AND v.price_minor IS NOT NULL AND "
                +release.product_condition()+EVIDENCE+" FOR UPDATE OF v FOR SHARE OF p",(quantity,sku)).fetchone()
            if not pack or pack["available_qty"]<quantity or pack["price"] is None:abort(409)
            price=pack["price"]
            if price<=0 or quantity*price<30000 or quantity*price+shipping+tax>99999999:abort(409)
            oid=uuid.uuid4()
            c.execute("""INSERT INTO direct_offers(id,variant_id,sku_snapshot,name_snapshot,pack_snapshot,
                pack_volume_ml,quantity,unit_price_minor,country_code,postal_code,shipping_minor,tax_minor,carrier,
                service,carrier_reference,terms_reference,valid_until,approved_by)
                VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (oid,pack["id"],pack["sku"],pack["name"],pack["pack_label"],volume,quantity,price,country,zone,
                 shipping,tax,carrier,service,ref,terms,expiry,session["staff"]))
            audit(c,"approve","direct_offer",oid)
        return redirect(url_for("ops.staff_direct_offers"),303)
    n=release.offset_arg(100)
    with db() as c:
        rows=c.execute("""SELECT o.*, (o.unit_price_minor*o.quantity+o.shipping_minor+o.tax_minor) AS total
            FROM direct_offers o ORDER BY approved_at DESC,id LIMIT 101 OFFSET %s""",(n,)).fetchall()
        unpaid=c.execute("""SELECT a.order_id,o.quote_expires_at,l.status AS payment_status
            FROM direct_offer_claims a JOIN orders o ON o.id=a.order_id
            JOIN live_quote_checkouts l ON l.order_id=o.id
            WHERE o.status='confirmed' AND o.quote_expires_at<=now()
            ORDER BY o.quote_expires_at LIMIT 100""").fetchall()
    return view("Approved direct order offers",staff_direct_offers=True,direct_offer_rows=rows[:100],direct_active=enabled(),expired_direct_orders=unpaid,**release.paging(rows,n))

@bp.post("/staff/direct-offers/<uuid:oid>/retire/")
@staff_required
def retire_direct_offer(oid):
    guard()
    if request.form.get("confirm")!="yes":abort(400)
    with db() as c:
        if not c.execute("UPDATE direct_offers SET retired_at=now() WHERE id=%s AND retired_at IS NULL RETURNING id",(oid,)).fetchone():abort(409)
        audit(c,"retire","direct_offer",oid)
    return redirect(url_for("ops.staff_direct_offers"),303)

@bp.get("/direct-order/<slug>/")
def direct_order(slug):
    if not enabled():abort(404)
    with db() as c:
        rows=offers(c,slug=slug)
    if not rows:abort(404)
    return view("Fixed pack order options",direct_offer_rows=rows,direct_product=slug)

@bp.post("/account/direct-order/<uuid:oid>/")
@customer_required
def claim_direct_offer(oid):
    guard()
    if not enabled():abort(503)
    if request.form.get("confirm")!="yes":abort(400)
    zone=postal(field("postal_code",20));country=field("country",2).upper()
    address=field("address",600);receiver=field("receiver",150);phone=field("phone",80)
    cid=session["customer"]
    with db() as c:
        # Serialize a customer's retries before checking the existing claim.
        buyer=c.execute("SELECT id,email,name FROM customers WHERE id=%s AND verified_at IS NOT NULL FOR UPDATE",(cid,)).fetchone()
        if not buyer:abort(403)
        prior=c.execute("SELECT order_id FROM direct_offer_claims WHERE offer_id=%s AND customer_id=%s",(oid,cid)).fetchone()
        if prior:return redirect(url_for("ops.customer_order",oid=prior["order_id"]),303)
        rows=offers(c,oid=oid,lock=True)
        if len(rows)!=1:abort(409)
        row=rows[0]
        if country!=row["country_code"] or zone!=row["postal_code"]:abort(409)
        # Only the displayed exact total can be accepted. Integer minor units.
        if request.form.get("total_minor")!=str(row["total"]):abort(409)
        eid=uuid.uuid4();order=uuid.uuid4()
        message=f"Direct order; delivery recipient: {receiver}\nAddress: {address}\nPostal code: {zone}\nCountry: {country}\nTelephone: {phone}"
        c.execute("""INSERT INTO enquiries(id,name,email,country,request,status,product_id)
            VALUES(%s,%s,%s,%s,%s,'quoted',(SELECT product_id FROM variants WHERE id=%s))""",
            (eid,buyer["name"],buyer["email"],country,message,row["variant_id"]))
        c.execute("INSERT INTO enquiry_items(enquiry_id,variant_id,quantity) VALUES(%s,%s,%s)",(eid,row["variant_id"],row["quantity"]))
        freight=c.execute("""INSERT INTO delivery_quotes(enquiry_id,carrier,service,currency,amount_minor,reference,valid_until)
            VALUES(%s,%s,%s,'USD',%s,%s,%s) RETURNING id""",
            (eid,row["carrier"],row["service"],row["shipping_minor"],row["carrier_reference"],row["valid_until"])).fetchone()["id"]
        c.execute("""INSERT INTO orders(id,customer_id,currency,enquiry_id,status,destination,notes,
            shipping_minor,tax_minor,quote_expires_at,freight_quote_id,accepted_at)
            VALUES(%s,%s,'USD',%s,'confirmed',%s,'Fixed direct offer; no payment taken on reservation.',
            %s,%s,now()+interval '2 hours',%s,now())""",
            (order,cid,eid,country+" "+zone,row["shipping_minor"],row["tax_minor"],freight))
        c.execute("""INSERT INTO order_items(order_id,variant_id,sku_snapshot,unit_price_minor,quantity,name_snapshot,pack_snapshot)
            VALUES(%s,%s,%s,%s,%s,%s,%s)""",
            (order,row["variant_id"],row["sku"],row["unit_price_minor"],row["quantity"],row["name"],row["pack_label"]))
        if not c.execute("""UPDATE variants SET available_qty=available_qty-%s WHERE id=%s
            AND active AND available_qty>=%s RETURNING id""",(row["quantity"],row["variant_id"],row["quantity"])).fetchone():abort(409)
        c.execute("INSERT INTO direct_offer_claims(offer_id,customer_id,order_id) VALUES(%s,%s,%s)",(oid,cid,order))
        c.execute("""INSERT INTO live_quote_checkouts(order_id,attempt_key,amount_minor,currency,authorized_by)
            VALUES(%s,%s,%s,'USD',%s)""",(order,uuid.uuid4(),row["total"],row["approved_by"]))
    return redirect(url_for("ops.customer_order",oid=order),303)
