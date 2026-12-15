"""Documented candle combinations only; not a wick prescription or safety guarantee."""
from flask import request,abort,redirect,url_for,session
from operations import bp,db,guard,field,number,audit,staff_required
from maker import view,decimal_value
# Restrict publicly displayed results to approved, active products and same-system evidence.
BASE="""FROM candle_combinations x JOIN variants wv ON wv.id=x.wax_variant_id JOIN products w ON w.id=wv.product_id
JOIN variants kv ON kv.id=x.wick_variant_id JOIN products k ON k.id=kv.product_id
JOIN variants vv ON vv.id=x.vessel_variant_id JOIN products v ON v.id=vv.product_id
LEFT JOIN variants fv ON fv.id=x.fragrance_variant_id LEFT JOIN products f ON f.id=fv.product_id
JOIN documents d ON d.id=x.test_document_id AND d.product_id IN (w.id,k.id,v.id,f.id)
WHERE x.revoked_at IS NULL AND d.kind='TEST' AND d.verified_at IS NOT NULL
AND d.content IS NOT NULL AND (d.issued_on IS NULL OR d.issued_on<=current_date) AND (d.expires_on IS NULL OR d.expires_on>=current_date) AND w.state='approved' AND k.state='approved' AND v.state='approved'
AND wv.active AND kv.active AND vv.active AND (x.fragrance_variant_id IS NULL OR (f.state='approved' AND fv.active))"""
def department_variant(c,vid,dept):
    return c.execute("""SELECT v.id,v.product_id FROM variants v JOIN products p ON p.id=v.product_id JOIN collections co ON co.id=p.collection_id JOIN departments d ON d.id=co.department_id
    WHERE v.id=%s AND (d.slug=%s OR EXISTS(SELECT 1 FROM product_collections pc JOIN collections cc ON cc.id=pc.collection_id JOIN departments dd ON dd.id=cc.department_id WHERE pc.product_id=p.id AND dd.slug=%s))""",(vid,dept,dept)).fetchone()
@bp.get('/staff/candle-combinations/')
@staff_required
def candle_admin():
    with db() as c:
        variants=c.execute("SELECT v.id,v.sku,p.name FROM variants v JOIN products p ON p.id=v.product_id ORDER BY v.sku LIMIT 500").fetchall()
        docs=c.execute("SELECT d.id,d.revision,p.name FROM documents d JOIN products p ON p.id=d.product_id WHERE d.kind='TEST' AND d.verified_at IS NOT NULL AND d.content IS NOT NULL AND (d.issued_on IS NULL OR d.issued_on<=current_date) AND (d.expires_on IS NULL OR d.expires_on>=current_date) ORDER BY d.id DESC LIMIT 300").fetchall()
        rows=c.execute("SELECT x.id,x.vessel_diameter_mm,x.revoked_at,w.sku AS wax,k.sku AS wick,v.sku AS vessel FROM candle_combinations x JOIN variants w ON w.id=x.wax_variant_id JOIN variants k ON k.id=x.wick_variant_id JOIN variants v ON v.id=x.vessel_variant_id ORDER BY x.id DESC LIMIT 200").fetchall()
    return view('Documented candle combinations',candle_admin=True,variants=variants,docs=docs,combinations=rows)
@bp.post('/staff/candle-combinations/')
@staff_required
def candle_save():
    guard();wax=number('wax_id',1);wick=number('wick_id',1);vessel=number('vessel_id',1);fid=number('fragrance_id',0);did=number('document_id',1)
    dia=decimal_value(field('diameter',30),1,10000);pct=decimal_value(field('percentage',30),0,100)
    if dia.as_tuple().exponent < -3 or (not fid and pct!=0) or request.form.get('confirm')!='yes':abort(400)
    with db() as c:
        rows=[department_variant(c,wax,'wax'),department_variant(c,wick,'wicks-and-tools'),department_variant(c,vessel,'containers')]
        if fid:rows.append(department_variant(c,fid,'fragrance-oils'))
        if not all(rows):abort(409)
        if not c.execute("SELECT id FROM documents WHERE id=%s AND product_id=ANY(%s) AND kind='TEST' AND verified_at IS NOT NULL AND content IS NOT NULL AND (issued_on IS NULL OR issued_on<=current_date) AND (expires_on IS NULL OR expires_on>=current_date)",(did,[r['product_id'] for r in rows])).fetchone():abort(409)
        r=c.execute("""INSERT INTO candle_combinations(wax_variant_id,wick_variant_id,vessel_variant_id,fragrance_variant_id,vessel_diameter_mm,fragrance_finished_pct,test_document_id,method,observations,reviewed_by) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",(wax,wick,vessel,fid or None,dia,pct,did,field('method',2000),field('observations',2000),session['staff'])).fetchone()
        audit(c,'record','candle_combination',r['id'])
    return redirect(url_for('ops.candle_admin'))
@bp.post('/staff/candle-combinations/<int:rid>/revoke/')
@staff_required
def candle_revoke(rid):
    guard()
    with db() as c:
        if not c.execute('UPDATE candle_combinations SET revoked_at=now() WHERE id=%s AND revoked_at IS NULL RETURNING id',(rid,)).fetchone():abort(409)
        audit(c,'revoke','candle_combination',rid)
    return redirect(url_for('ops.candle_admin'))
@bp.get('/tools/wick-selector/')
def wick_selector():
    import release
    q=request.args.get('q','').strip()[:100]
    n=release.offset_arg()
    key=request.args.get('wax','').strip()[:100]
    diameter=request.args.get('diameter','').strip()[:30]
    eligible = BASE + ' AND ' + ' AND '.join(release.product_condition(a) for a in ('w','k','v'))
    eligible += ' AND (x.fragrance_variant_id IS NULL OR ('+release.product_condition('f')+'))'
    with db() as c:
        waxes=c.execute('SELECT DISTINCT wv.sku,w.name '+eligible+' AND (w.name ILIKE %s OR wv.sku ILIKE %s) ORDER BY w.name,wv.sku LIMIT 101 OFFSET %s',('%'+q+'%','%'+q+'%',n)).fetchall()
        results=[]
        if key and diameter:
            dia=decimal_value(diameter,1,10000)
            results=c.execute("""SELECT w.name AS wax,wv.sku AS wax_sku,k.name AS wick,kv.sku AS wick_sku,v.name AS vessel,vv.sku AS vessel_sku,f.name AS fragrance,fv.sku AS fragrance_sku,x.fragrance_finished_pct,x.vessel_diameter_mm,x.method,x.observations,d.id AS document_id,d.revision """+eligible+' AND wv.sku=%s AND x.vessel_diameter_mm=%s ORDER BY x.id DESC LIMIT 100',(key,dia)).fetchall()
    return view('Documented wick and wax finder',wick_selector=True,waxes=waxes[:100],q=q,**release.paging(waxes,n,q=q),key=key,diameter=diameter,results=results,searched=bool(key and diameter))
