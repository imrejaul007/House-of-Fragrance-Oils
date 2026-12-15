import os,re
import release
from release import origin
from urllib.parse import urlsplit
from xml.etree.ElementTree import Element,SubElement,tostring
from flask import g,request,abort,redirect,url_for,Response
from operations import bp,db,guard,field,number,audit,view,staff_required

@bp.get('/sitemap.xml')
@bp.get('/sitemaps/<name>-<int:number>.xml')
def sitemap(name=None,number=None):
    from sitemap import generate
    if not origin():abort(404)
    with db() as c:return generate(c,name,number)

@bp.get('/knowledge/')
@bp.get('/knowledge/<language>/<key>/')
def knowledge(language=None,key=None):
    with db() as c:
        if key:
            article=c.execute("SELECT * FROM articles WHERE slug=%s AND language_code=%s AND approved_at IS NOT NULL",(key,language)).fetchone()
            if not article:abort(404)
            return view(article['title'],article=article)
        offset=release.offset_arg()
        articles=c.execute("SELECT title,summary,language_code,slug FROM articles WHERE approved_at IS NOT NULL ORDER BY title,id LIMIT 101 OFFSET %s",(offset,)).fetchall()
    g.eligible=bool(articles)
    return view('Research and knowledge library',articles=articles[:100],**release.paging(articles,offset))

@bp.post('/staff/article/')
@staff_required
def article_save():
    guard();key=field('slug',120);language=field('language',12).lower()
    if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*',key) or not re.fullmatch(r'[a-z]{2,3}(?:-[a-z0-9]{2,8})?',language):abort(400)
    reviewer=field('reviewer',200,False)
    approved=request.form.get('confirm')=='yes'
    if approved and not reviewer:abort(400)
    with db() as c:
        a=c.execute("""INSERT INTO articles(slug,language_code,title,summary,body,source_notes,author_name,reviewer_name,approved_at)
        VALUES(%s,%s,%s,%s,%s,%s,%s,%s,CASE WHEN %s THEN now() ELSE NULL END)
        ON CONFLICT(slug,language_code) DO UPDATE SET title=excluded.title,summary=excluded.summary,body=excluded.body,source_notes=excluded.source_notes,author_name=excluded.author_name,reviewer_name=excluded.reviewer_name,approved_at=excluded.approved_at,updated_at=now() RETURNING id""",(key,language,field('title',200),field('summary',400),field('body',16000),field('sources',4000),field('author',200),reviewer or None,approved)).fetchone()
        audit(c,'publish' if approved else 'draft','article',a['id'])
    return redirect(url_for('ops.admin'))

@bp.post('/staff/product/<int:pid>/batch/')
@staff_required
def batch_save(pid):
    guard()
    with db() as c:
        did=number('document_id',1)
        if not c.execute("SELECT id FROM documents WHERE id=%s AND product_id=%s AND kind='COA' AND verified_at IS NOT NULL",(did,pid)).fetchone():abort(409)
        b=c.execute("INSERT INTO batches(product_id,batch_code,coa_document_id) VALUES(%s,%s,%s) ON CONFLICT(product_id,batch_code) DO UPDATE SET coa_document_id=excluded.coa_document_id RETURNING id",(pid,field('batch_code',100),did)).fetchone()
        audit(c,'verify','batch',b['id'])
    return redirect(url_for('ops.admin'))

@bp.post('/staff/order/<uuid:oid>/points/')
@staff_required
def points(oid):
    guard()
    if request.form.get('confirm')!='yes':abort(400)
    with db() as c:
        o=c.execute("SELECT customer_id FROM orders WHERE id=%s AND status='fulfilled' FOR UPDATE",(oid,)).fetchone()
        if not o:abort(409)
        r=c.execute("INSERT INTO loyalty_ledger(customer_id,order_id,points,reason) VALUES(%s,%s,%s,'fulfilled order') ON CONFLICT DO NOTHING RETURNING id",(o['customer_id'],oid,number('points',1,100000))).fetchone()
        if not r:abort(409)
        audit(c,'credit','loyalty',r['id'])
    return redirect(url_for('ops.staff_order',oid=oid))
