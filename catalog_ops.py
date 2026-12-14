from flask import request,abort,redirect,url_for,Response
from operations import bp,db,guard,field,number,audit,staff_required
@bp.post('/staff/product/<int:pid>/collection/')
@staff_required
def collection_add(pid):
    guard()
    with db() as c:
        c.execute("INSERT INTO product_collections(product_id,collection_id) VALUES(%s,%s) ON CONFLICT DO NOTHING",(pid,number('collection_id',1)))
        audit(c,'assign','product_collection',pid)
    return redirect(url_for('ops.admin'))
@bp.post('/staff/product/<int:pid>/spec/')
@staff_required
def spec_save(pid):
    guard()
    with db() as c:
        did=number('document_id',1)
        if not c.execute("SELECT id FROM documents WHERE id=%s AND product_id=%s AND verified_at IS NOT NULL AND (expires_on IS NULL OR expires_on>=current_date)",(did,pid)).fetchone():abort(409)
        s=c.execute("""INSERT INTO product_specs(product_id,label,value,document_id) VALUES(%s,%s,%s,%s)
        ON CONFLICT(product_id,label) DO UPDATE SET value=excluded.value,document_id=excluded.document_id,approved_at=now() RETURNING id""",(pid,field('label',100),field('value',500),did)).fetchone()
        audit(c,'approve','spec',s['id'])
    return redirect(url_for('ops.admin'))
@bp.post('/staff/image/<int:iid>/')
@staff_required
def image_review(iid):
    guard();approved=request.form.get('approve')=='yes'
    with db() as c:
        if not c.execute("UPDATE product_images SET approved_at=CASE WHEN %s THEN now() ELSE NULL END WHERE id=%s RETURNING id",(approved,iid)).fetchone():abort(404)
        audit(c,'approve' if approved else 'hide','image',iid)
    return redirect(url_for('ops.admin'))
@bp.get('/staff/image/<int:iid>/')
@staff_required
def staff_image(iid):
    with db() as c:r=c.execute("SELECT content FROM product_images WHERE id=%s",(iid,)).fetchone()
    if not r:abort(404)
    return Response(bytes(r['content']),mimetype='image/jpeg',headers={'Cache-Control':'no-store'})
@bp.get('/media/<int:iid>.jpg')
def image(iid):
    with db() as c:r=c.execute("SELECT i.content FROM product_images i JOIN products p ON p.id=i.product_id WHERE i.id=%s AND i.approved_at IS NOT NULL AND p.state='approved'",(iid,)).fetchone()
    if not r:abort(404)
    return Response(bytes(r['content']),mimetype='image/jpeg',headers={'Cache-Control':'no-store'})
