from flask import request,abort,redirect,url_for,Response
from operations import bp,db,guard,field,number,audit,staff_required
@bp.post('/staff/product/<int:pid>/collection/')
@staff_required
def collection_add(pid):
    guard()
    cid=number('collection_id',1)
    with db() as c:
        product=c.execute('SELECT collection_id FROM products WHERE id=%s FOR UPDATE',(pid,)).fetchone()
        if not product or not c.execute('SELECT id FROM collections WHERE id=%s',(cid,)).fetchone():abort(404)
        if product['collection_id']==cid:abort(409)
        if c.execute("""INSERT INTO product_collections(product_id,collection_id)
                      VALUES(%s,%s) ON CONFLICT DO NOTHING RETURNING collection_id""",(pid,cid)).fetchone():
            audit(c,'assign','product_collection',f'{pid}/{cid}')
    if request.form.get('review')=='yes':return redirect(url_for('ops.catalog_records',pid=pid),303)
    return redirect(url_for('ops.admin'))


@bp.post('/staff/product/<int:pid>/collection/<int:cid>/remove/')
@staff_required
def remove_collection(pid,cid):
    guard()
    version=field('version',20)
    with db() as c:
        product=c.execute('SELECT collection_id FROM products WHERE id=%s FOR UPDATE',(pid,)).fetchone()
        if not product:abort(404)
        if product['collection_id']==cid:abort(409)
        if not c.execute("""DELETE FROM product_collections WHERE product_id=%s AND collection_id=%s
                AND xmin::text=%s RETURNING collection_id""",(pid,cid,version)).fetchone():abort(409)
        audit(c,'remove','product_collection',f'{pid}/{cid}')
    return redirect(url_for('ops.catalog_records',pid=pid),303)


@bp.post('/staff/product/<int:pid>/photo/<int:iid>/')
@staff_required
def photo_properties(pid,iid):
    guard()
    alt=field('alt_text',200)
    order=number('sort_order')
    version=field('version',20)
    if chr(0) in alt or request.form.get('confirm')!='yes':abort(400)
    with db() as c:
        if not c.execute("""UPDATE product_images SET alt_text=%s,sort_order=%s
                WHERE product_id=%s AND id=%s AND xmin::text=%s RETURNING id""",
                (alt,order,pid,iid,version)).fetchone():abort(409)
        audit(c,'edit_caption_and_position','image',iid)
    return redirect(url_for('ops.catalog_records',pid=pid,section='images'),303)


def product_context(c,pid):
    product=c.execute("""SELECT p.id,p.slug,p.name,p.state,p.collection_id,p.description,
        d.name || ' / ' || co.name AS primary_label,
        (SELECT count(*) FROM variants v WHERE v.product_id=p.id AND v.active) AS active,
        (SELECT count(*) FROM product_images i WHERE i.product_id=p.id AND i.approved_at IS NOT NULL) AS visible,
        (SELECT count(*) FROM documents d WHERE d.product_id=p.id AND d.verified_at IS NOT NULL
            AND d.content IS NOT NULL AND (d.issued_on IS NULL OR d.issued_on<=current_date)
            AND (d.expires_on IS NULL OR d.expires_on>=current_date)) AS verified
        FROM products p JOIN collections co ON co.id=p.collection_id JOIN departments d ON d.id=co.department_id
        WHERE p.id=%s""",(pid,)).fetchone()
    if not product:abort(404)
    memberships=c.execute("""SELECT co.id,d.name || ' / ' || co.name AS label,
        CASE WHEN pc.product_id IS NOT NULL THEN pc.xmin::text END AS version
        FROM collections co JOIN departments d ON d.id=co.department_id
        LEFT JOIN product_collections pc ON pc.collection_id=co.id AND pc.product_id=%s
        WHERE co.id<>%s ORDER BY label""",(pid,product['collection_id'])).fetchall()
    return dict(focus=product,memberships=memberships)


def current_source(c,pid,did):
    return c.execute("""SELECT id FROM documents WHERE id=%s AND product_id=%s
        AND verified_at IS NOT NULL AND content IS NOT NULL
        AND (issued_on IS NULL OR issued_on<=current_date)
        AND (expires_on IS NULL OR expires_on>=current_date) FOR SHARE""",(did,pid)).fetchone()


@bp.post('/staff/product/<int:pid>/spec/')
@staff_required
def spec_save(pid):
    guard()
    from flask import session
    if request.form.get('confirm')!='yes':abort(400)
    label,value=field('label',100),field('value',500)
    did=number('document_id',1)
    version=request.form.get('version','')
    if '\x00' in label or '\x00' in value or len(version)>20:abort(400)
    with db() as c:
        if not current_source(c,pid,did):abort(409)
        if version:
            row=c.execute("""UPDATE product_specs SET value=%s,document_id=%s,approved_at=now(),reviewed_by=%s
                WHERE product_id=%s AND label=%s AND xmin::text=%s RETURNING id""",
                (value,did,session['staff'],pid,label,version)).fetchone()
        else:
            row=c.execute("""INSERT INTO product_specs(product_id,label,value,document_id,approved_at,reviewed_by)
                VALUES(%s,%s,%s,%s,now(),%s) ON CONFLICT(product_id,label) DO NOTHING RETURNING id""",
                (pid,label,value,did,session['staff'])).fetchone()
        if not row:abort(409)
        audit(c,'approve','spec',row['id'])
    return redirect(url_for('ops.catalog_records',pid=pid,section='specs'))


@bp.post('/staff/product/<int:pid>/spec/<int:sid>/review/')
@staff_required
def spec_review(pid,sid):
    guard()
    from flask import session
    action=field('action',10)
    version=field('version',20)
    if action not in ('approve','withdraw') or (action=='approve' and request.form.get('confirm')!='yes'):
        abort(400)
    with db() as c:
        row=c.execute("""SELECT id,document_id,xmin::text AS version FROM product_specs
            WHERE id=%s AND product_id=%s""",(sid,pid)).fetchone()
        if not row:abort(404)
        if row['version']!=version:abort(409)
        if action=='approve' and not current_source(c,pid,row['document_id']):abort(409)
        if not c.execute("""UPDATE product_specs SET approved_at=CASE WHEN %s THEN now() ELSE NULL END,
            reviewed_by=CASE WHEN %s THEN %s ELSE NULL END
            WHERE id=%s AND product_id=%s AND xmin::text=%s RETURNING id""",
            (action=='approve',action=='approve',session['staff'],sid,pid,version)).fetchone():abort(409)
        audit(c,action,'spec',sid)
    return redirect(url_for('ops.catalog_records',pid=pid,section='specs'),303)


# Private, bounded document renewal queue. No document is auto-verified or replaced.
DOC_FILTERS={
    'all':'TRUE',
    'unverified':'(r.verified_at IS NULL OR r.content IS NULL) AND NOT EXISTS(SELECT 1 FROM document_supersessions s WHERE s.old_document_id=r.id)',
    'superseded':'EXISTS(SELECT 1 FROM document_supersessions s WHERE s.old_document_id=r.id)',
    'expired':'r.verified_at IS NOT NULL AND r.content IS NOT NULL AND r.expires_on<current_date',
    'expiring':"""r.verified_at IS NOT NULL AND r.content IS NOT NULL
        AND (r.issued_on IS NULL OR r.issued_on<=current_date)
        AND r.expires_on BETWEEN current_date AND current_date+30""",
    'future':'r.verified_at IS NOT NULL AND r.content IS NOT NULL AND r.issued_on>current_date',
    'undated':'r.verified_at IS NOT NULL AND r.content IS NOT NULL AND r.expires_on IS NULL',
    'current':"""r.verified_at IS NOT NULL AND r.content IS NOT NULL
        AND (r.issued_on IS NULL OR r.issued_on<=current_date)
        AND (r.expires_on IS NULL OR r.expires_on>=current_date)"""
}
DOC_STATES="""CASE WHEN EXISTS(SELECT 1 FROM document_supersessions s WHERE s.old_document_id=r.id) THEN 'Superseded'
    WHEN r.verified_at IS NULL OR r.content IS NULL THEN 'Unverified'
    WHEN r.expires_on<current_date THEN 'Expired' WHEN r.issued_on>current_date THEN 'Not yet effective'
    WHEN r.expires_on BETWEEN current_date AND current_date+30 THEN 'Due within 30 days'
    WHEN r.expires_on IS NULL THEN 'No expiry recorded' ELSE 'Current' END"""


@bp.post('/staff/image/<int:iid>/')
@staff_required
def image_review(iid):
    guard()
    action=field('approve',3)
    if action not in ('yes','no'):abort(400)
    approved=action=='yes'
    version=field('version',20)
    with db() as c:
        row=c.execute("""UPDATE product_images SET approved_at=CASE WHEN %s THEN now() ELSE NULL END
            WHERE id=%s AND xmin::text=%s RETURNING product_id""",(approved,iid,version)).fetchone()
        if not row:abort(409)
        audit(c,'approve' if approved else 'hide','image',iid)
    return redirect(url_for('ops.catalog_records',pid=row['product_id'],section='images'))
@bp.get('/staff/image/<int:iid>/')
@staff_required
def staff_image(iid):
    with db() as c:
        if request.args.get('thumbnail')=='1':
            r=c.execute("""SELECT coalesce(s.content,i.content) AS content FROM product_images i
                LEFT JOIN image_sizes s ON s.image_id=i.id AND s.width=320 WHERE i.id=%s""",(iid,)).fetchone()
        else:
            r=c.execute("SELECT content FROM product_images WHERE id=%s",(iid,)).fetchone()
    if not r:abort(404)
    return Response(bytes(r['content']),mimetype='image/jpeg',headers={'Cache-Control':'no-store'})
@bp.get('/media/<int:iid>.jpg')
@bp.get('/media/<int:iid>/<int:width>.jpg')
def image(iid,width=None):
    import release
    from images import WIDTHS
    if width is not None and width not in WIDTHS:abort(404)
    with db() as c:
        approved=c.execute("""SELECT i.sha256 FROM product_images i JOIN products p ON p.id=i.product_id
            WHERE i.id=%s AND i.approved_at IS NOT NULL AND """+release.product_condition(),(iid,)).fetchone()
        if not approved:abort(404)
        etag=approved['sha256']+'-'+str(width or 'original')+'-v1'
        if request.if_none_match.contains(etag):
            response=Response(status=304)
        else:
            row=c.execute("""SELECT coalesce(s.content,i.content) AS content FROM product_images i
                LEFT JOIN image_sizes s ON s.image_id=i.id AND s.width=%s
                WHERE i.id=%s AND i.approved_at IS NOT NULL""",(width,iid)).fetchone()
            if not row:abort(404)
            response=Response(bytes(row['content']),mimetype='image/jpeg')
        response.set_etag(etag)
        response.headers['Cache-Control']='public, no-cache, must-revalidate' if release.live() else 'no-store'
        return response

@bp.get('/staff/product/<int:pid>/review/')
@bp.get('/staff/catalog/')
@staff_required
def catalog_records(pid=None):
    import release
    from operations import view
    section=request.args.get('section','packs')
    q=request.args.get('q','').strip()
    if len(q)>120 or '\x00' in q:abort(400)
    n=release.offset_arg(50)
    queries={
        'packs':("""variants""","""r.sku,r.pack_label,r.weight_g,r.currency,r.available_qty,r.price_minor,r.active,
            ARRAY(SELECT jsonb_build_object('qty',t.minimum_qty,'price',t.unit_price_minor,'version',t.xmin::text)
                  FROM wholesale_tiers t WHERE t.variant_id=r.id AND t.retired_at IS NULL ORDER BY t.minimum_qty) AS tiers"""),
        'documents':('documents','r.kind,r.issuer,r.revision,r.verified_at,r.issued_on,r.expires_on,'+DOC_STATES+' AS document_status'),
        'specs':('product_specs',"""r.label,r.value,r.document_id,r.approved_at,r.reviewed_by,
            sd.kind AS document_kind,sd.revision AS document_revision,sd.issuer AS document_issuer,
            (sd.id IS NOT NULL AND sd.verified_at IS NOT NULL AND sd.content IS NOT NULL
             AND (sd.issued_on IS NULL OR sd.issued_on<=current_date)
             AND (sd.expires_on IS NULL OR sd.expires_on>=current_date)) AS source_current"""),
        'images':('product_images','r.alt_text,r.approved_at,r.sort_order')
    }
    if section not in queries:abort(404)
    table,cols=queries[section]
    validity=request.args.get('validity','all') if section=='documents' else 'all'
    if validity not in DOC_FILTERS:abort(400)
    join=' LEFT JOIN documents sd ON sd.id=r.document_id AND sd.product_id=p.id' if section=='specs' else ''
    with db() as c:
        context=product_context(c,pid) if pid is not None else {}
        if pid is not None:
            condition='p.id=%s'
            params=(pid,n)
        else:
            condition="""(strpos(lower(p.name),lower(%s))>0 OR strpos(lower(p.slug),lower(%s))>0 OR
                EXISTS (SELECT 1 FROM variants v WHERE v.product_id=p.id AND strpos(lower(v.sku),lower(%s))>0))"""
            params=(q,)*3+(n,)
        if section=='documents':
            condition+=' AND ('+DOC_FILTERS[validity]+')'
        order=('r.expires_on NULLS LAST,r.id' if section=='documents' and validity in ('expired','expiring')
               else 'r.sort_order,r.id' if section=='images' and pid is not None else 'r.id DESC')
        rows=c.execute(f"""SELECT p.name,p.slug,r.id,r.product_id,r.xmin::text AS version,{cols}
            FROM {table} r JOIN products p ON p.id=r.product_id{join}
            WHERE {condition} ORDER BY {order} LIMIT 51 OFFSET %s""",params).fetchall()
    return view('Product review' if context else 'Catalog records',records=rows[:50],section=section,q=q,validity=validity,
                **context,**release.paging(rows,n,50,section=section,q=q,validity=validity if validity!='all' else ''))

@bp.post('/staff/pack/<int:vid>/')
@staff_required
def pack_edit(vid):
    guard()
    price,stock=number('price_minor'),number('stock')
    with db() as c:
        row=c.execute("SELECT product_id,available_qty,currency,xmin::text AS version FROM variants WHERE id=%s FOR UPDATE",(vid,)).fetchone()
        if not row:abort(404)
        if field('version',20)!=row['version']:abort(409)
        currency=row['currency'] or field('currency',3).upper()
        if not (len(currency)==3 and currency.isascii() and currency.isalpha()):abort(400)
        if not row['currency'] and c.execute("SELECT id FROM wholesale_tiers WHERE variant_id=%s AND retired_at IS NULL",(vid,)).fetchone():
            abort(409)
        if stock!=row['available_qty']:
            ref=field('reference',100)
            c.execute("SELECT set_config('hfo.inventory_reason','stock_correction',true),set_config('hfo.inventory_reference',%s,true)",(ref,))
        c.execute("UPDATE variants SET currency=%s,price_minor=%s,available_qty=%s,active=%s WHERE id=%s",
                  (currency,price,stock,request.form.get('active')=='yes',vid))
        audit(c,'edit','variant',vid)
    return redirect(url_for('ops.catalog_records',pid=row['product_id']))
