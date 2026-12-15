import os, secrets, uuid, hmac
from pathlib import Path
from flask import Flask, render_template, request, abort, jsonify, session, redirect, url_for
import psycopg
from psycopg.rows import dict_row
from taxonomy import GROUPS, GUIDES, slug
from operations import bp, csrf
import commerce
import publishing
import release
from flask import g
import identity
import catalog_ops
import payments
import localization
import services
import procurement
import maker
import compatibility
from content_library import collection_copy, GUIDE_CONTENT, BUSINESS_CONTENT, MARKET_GUIDES, TOOL_CONTENT, GLOSSARY

app=Flask(__name__)
app.config.update(SECRET_KEY=os.environ["SECRET_KEY"], MAX_CONTENT_LENGTH=32768,
                  SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SECURE=True, SESSION_COOKIE_SAMESITE="Lax")

app.register_blueprint(bp)
release.configure(app)
app.jinja_env.globals.update(store_groups=GROUPS,store_slug=slug)

def db():
    return psycopg.connect(row_factory=dict_row, connect_timeout=5)

@app.after_request
def headers(r):
    if not (release.live() and r.status_code==200 and (release.indexable() or request.endpoint in ('static','ops.image','ops.rendition','ops.sitemap','ops.sitemap_part','robots'))):
        r.headers["X-Robots-Tag"]="noindex, nofollow"
    r.headers["X-Content-Type-Options"]="nosniff"
    r.headers["Referrer-Policy"]="no-referrer"
    r.headers["Content-Security-Policy"]="default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    if session.get('basket') or session.get('customer') or session.get('staff') or request.path.startswith(('/contact','/api','/staff','/account','/basket','/logout','/quick-order','/products/','/webhooks/')):
        r.headers['Cache-Control']='no-store'
    if os.environ.get('AGGREGATE_METRICS')=='1' and r.status_code<400:
        event={'home':'home_view','shop':'catalog_view','detail':'product_view','contact':'enquiry' if request.method=='POST' else 'enquiry_view','ops.add':'basket_add','ops.basket_request':'basket_quote'}.get(request.endpoint)
        if event:
            try:
                with db() as c:c.execute("INSERT INTO metrics_daily(event,count) VALUES(%s,1) ON CONFLICT(day,event) DO UPDATE SET count=metrics_daily.count+1",(event,))
            except psycopg.Error:app.logger.warning("Aggregate metric write failed")
    return r

@app.errorhandler(psycopg.Error)
def unavailable(e):
    app.logger.error("Database operation failed: %s",type(e).__name__)
    return "Database unavailable. Please retry later.",503

@app.get('/healthz')
def health():
    with db() as c:
        expected=sorted(int(p.name.split('_',1)[0]) for p in (Path(__file__).resolve().parent/'db').glob('*.sql'))
        actual=[r['version'] for r in c.execute("SELECT version FROM schema_migrations ORDER BY version")]
        ready=bool(expected) and actual==expected
    return jsonify(ready=ready),200 if ready else 503

@app.get('/robots.txt')
def robots():
    if release.live():
        return "User-agent: *\nAllow: /\nSitemap: "+release.absolute('/sitemap.xml')+"\n",200,{'Content-Type':'text/plain'}
    return "User-agent: *\nDisallow: /\n",200,{'Content-Type':'text/plain'}

def page(title,**kw):
    canonical=release.canonical()
    product=kw.get('product')
    description=(product['description'] if product else kw.get('body') or (kw.get('editorial') or {}).get('intro') or title+' — House of Fragrance Oils sourcing and learning studio')
    structured={"@context":"https://schema.org","@type":"Product","name":product['name'],"description":product['description'],"url":canonical} if product and canonical else None
    return render_template('page.html',title=title,groups=GROUPS,slug=slug,ops_csrf=csrf() if product else None,canonical=canonical,description=description,structured=structured,**kw)

@app.get('/')
def home():
    with db() as c:
        featured=c.execute("""SELECT p.slug,p.name,p.description,p.fragrance_family,
        (SELECT id FROM product_images WHERE product_id=p.id AND approved_at IS NOT NULL ORDER BY sort_order,id LIMIT 1) AS image_id,
        EXISTS(SELECT 1 FROM variants v WHERE v.product_id=p.id AND v.active AND v.available_qty>0) AS has_stock,
        EXISTS(SELECT 1 FROM documents x WHERE x.product_id=p.id AND x.verified_at IS NOT NULL AND (x.expires_on IS NULL OR x.expires_on>=current_date)) AS has_docs
        FROM products p WHERE """+release.product_condition()+""" ORDER BY p.created_at DESC,p.id DESC LIMIT 8""").fetchall()
    return page('Fragrance oils and maker supplies',home=True,featured=featured)

from global_discovery import register as register_discovery
register_discovery(app, page, db)
from discovery_mcp import register_mcp
register_mcp(app, db)

@app.get('/shop/')
@app.get('/finder/')
def shop():
    q=request.args.get('q','').strip()[:120]
    family=request.args.get('family','').strip()[:100]
    department=request.args.get('department','').strip()[:100]
    application=request.args.get('application','').strip()[:100]
    available=request.args.get('available','')=='1'
    evidence=request.args.get('evidence','')=='1'
    sort=request.args.get('sort','name')
    ordering={'name':'p.name,p.id','new':'p.created_at DESC,p.id DESC'}.get(sort,'p.name,p.id')
    offset=release.offset_arg()
    params=['%'+q+'%','%'+q+'%','%'+q+'%','%'+q+'%','%'+q+'%','%'+q+'%',family,family,department,department,department,application,application,available,evidence,offset]
    with db() as c:
        products=c.execute("""SELECT p.slug,p.name,p.description,p.fragrance_family,
        (SELECT id FROM product_images WHERE product_id=p.id AND approved_at IS NOT NULL ORDER BY sort_order,id LIMIT 1) AS image_id,
        EXISTS(SELECT 1 FROM variants v WHERE v.product_id=p.id AND v.active AND v.available_qty>0) AS has_stock,
        EXISTS(SELECT 1 FROM documents x WHERE x.product_id=p.id AND x.verified_at IS NOT NULL AND (x.expires_on IS NULL OR x.expires_on>=current_date)) AS has_docs
        FROM products p JOIN collections co ON co.id=p.collection_id JOIN departments d ON d.id=co.department_id
        WHERE """+release.product_condition()+""" AND (p.name ILIKE %s OR p.description ILIKE %s OR p.notes_top ILIKE %s OR p.notes_middle ILIKE %s OR p.notes_base ILIKE %s OR EXISTS(SELECT 1 FROM variants v WHERE v.product_id=p.id AND v.active AND v.sku ILIKE %s))
        AND (%s='' OR p.fragrance_family=%s)
        AND (%s='' OR d.slug=%s OR EXISTS(SELECT 1 FROM product_collections pc JOIN collections cc ON cc.id=pc.collection_id JOIN departments dd ON dd.id=cc.department_id WHERE pc.product_id=p.id AND dd.slug=%s))
        AND (%s='' OR EXISTS(SELECT 1 FROM application_tests t JOIN documents x ON x.id=t.evidence_document_id WHERE t.product_id=p.id AND t.application=%s AND t.approved_at IS NOT NULL AND x.verified_at IS NOT NULL AND (x.expires_on IS NULL OR x.expires_on>=current_date)))
        AND (NOT %s OR EXISTS(SELECT 1 FROM variants v WHERE v.product_id=p.id AND v.active AND v.available_qty>0))
        AND (NOT %s OR EXISTS(SELECT 1 FROM documents x WHERE x.product_id=p.id AND x.verified_at IS NOT NULL AND (x.expires_on IS NULL OR x.expires_on>=current_date)))
        ORDER BY """+ordering+" LIMIT 101 OFFSET %s",params).fetchall()
        families=c.execute("SELECT DISTINCT fragrance_family FROM products p WHERE "+release.product_condition()+" AND fragrance_family IS NOT NULL ORDER BY fragrance_family").fetchall()
        applications=c.execute("""SELECT DISTINCT t.application FROM application_tests t JOIN products p ON p.id=t.product_id JOIN documents x ON x.id=t.evidence_document_id WHERE """+release.product_condition()+""" AND t.approved_at IS NOT NULL AND x.verified_at IS NOT NULL AND (x.expires_on IS NULL OR x.expires_on>=current_date) ORDER BY t.application""").fetchall()
    filters=dict(q=q,family=family,department=department,application=application,available='1' if available else '',evidence='1' if evidence else '',sort=sort)
    g.eligible=request.path=='/shop/'
    return page('Fragrance and material finder' if request.path=='/finder/' else 'Explore materials',products=products[:100],search=True,families=families,applications=applications,**release.paging(products,offset,**filters),**filters)

@app.get('/collections/<department>/')
@app.get('/collections/<department>/<collection>/')
def category(department,collection=None):
    name=next((g for g in GROUPS if slug(g)==department),None)
    if name is None: abort(404)
    if collection is None:
        return page(name,department_name=name,department_key=department,editorial=collection_copy(name) if not release.live() or release.review(request.path) else None,links=[(n,url_for('category',department=department,collection=slug(n))) for n in GROUPS[name]])
    label=next((n for n in GROUPS[name] if slug(n)==collection),None)
    if label is None: abort(404)
    offset=release.offset_arg()
    with db() as c:
        products=c.execute("""SELECT p.slug,p.name,p.description,p.fragrance_family,(SELECT id FROM product_images WHERE product_id=p.id AND approved_at IS NOT NULL ORDER BY sort_order,id LIMIT 1) AS image_id,
        EXISTS(SELECT 1 FROM variants v WHERE v.product_id=p.id AND v.active AND v.available_qty>0) AS has_stock,
        EXISTS(SELECT 1 FROM documents x WHERE x.product_id=p.id AND x.verified_at IS NOT NULL AND (x.expires_on IS NULL OR x.expires_on>=current_date)) AS has_docs
        FROM products p JOIN collections co ON co.id=p.collection_id JOIN departments d ON d.id=co.department_id WHERE """+release.product_condition()+""" AND
        ((d.slug=%s AND (co.slug=%s OR %s='all-fragrance-oils')) OR EXISTS(SELECT 1 FROM product_collections pc JOIN collections cc ON cc.id=pc.collection_id JOIN departments dd ON dd.id=cc.department_id WHERE pc.product_id=p.id AND dd.slug=%s AND (cc.slug=%s OR %s='all-fragrance-oils'))) ORDER BY p.name,p.id LIMIT 101 OFFSET %s""",(department,collection,collection,department,collection,collection,offset)).fetchall()
    g.eligible=bool(products)
    return page(label,department_name=name,department_key=department,collection_name=label,editorial=collection_copy(name,label) if offset==0 and (not release.live() or release.review(request.path)) else None,products=products[:100],**release.paging(products,offset))

@app.get('/products/<product>/')
def detail(product):
    with db() as c:
        p=c.execute("SELECT id,slug,name,description,origin_country,fragrance_family,notes_top,notes_middle,notes_base FROM products p WHERE slug=%s AND "+release.product_condition(),(product,)).fetchone()
        if not p: abort(404)
        variants=c.execute("SELECT id,sku,pack_label,price_minor,currency,available_qty FROM variants WHERE product_id=%s AND active ORDER BY weight_g NULLS LAST",(p['id'],)).fetchall()
        docs=c.execute("SELECT id,kind,issuer,revision,issued_on FROM documents WHERE product_id=%s AND verified_at IS NOT NULL AND (expires_on IS NULL OR expires_on>=current_date)",(p['id'],)).fetchall()
        tests=c.execute("SELECT t.application,t.method,t.result,t.evidence_document_id FROM application_tests t JOIN documents d ON d.id=t.evidence_document_id WHERE t.product_id=%s AND t.approved_at IS NOT NULL AND d.verified_at IS NOT NULL AND (d.expires_on IS NULL OR d.expires_on>=current_date)",(p['id'],)).fetchall()
        reviews=c.execute("SELECT r.rating,r.body FROM reviews r JOIN order_items i ON i.id=r.order_item_id JOIN variants v ON v.id=i.variant_id WHERE v.product_id=%s AND r.published_at IS NOT NULL ORDER BY r.published_at DESC LIMIT 50",(p['id'],)).fetchall()
        batches=c.execute("SELECT b.batch_code,b.coa_document_id FROM batches b JOIN documents d ON d.id=b.coa_document_id WHERE b.product_id=%s AND d.verified_at IS NOT NULL AND (d.expires_on IS NULL OR d.expires_on>=current_date)",(p['id'],)).fetchall()
        images=c.execute("SELECT id,alt_text FROM product_images WHERE product_id=%s AND approved_at IS NOT NULL ORDER BY sort_order,id",(p['id'],)).fetchall()
        specs=c.execute("SELECT s.label,s.value,s.document_id FROM product_specs s JOIN documents d ON d.id=s.document_id WHERE s.product_id=%s AND d.verified_at IS NOT NULL AND (d.expires_on IS NULL OR d.expires_on>=current_date) ORDER BY s.label",(p['id'],)).fetchall()
        alternates=localization.alternate_products(c,p['id'],product)
        related=c.execute("SELECT slug,name FROM products p WHERE "+release.product_condition()+" AND id<>%s AND fragrance_family=%s ORDER BY name LIMIT 6",(p['id'],p['fragrance_family'])).fetchall()
    return page(p['name'],product=p,variants=variants,docs=docs,tests=tests,reviews=reviews,batches=batches,images=images,specs=specs,alternates=alternates,related=related)

@app.get('/learn/')
@app.get('/learn/<guide>/')
def learn(guide=None):
    if guide is None:
        clusters={}
        for key,g in GUIDE_CONTENT.items():
            if release.available('/learn/'+key+'/'):clusters.setdefault(g['cluster'],[]).append((g['title'],url_for('learn',guide=key)))
        return page('Learning studio',guide_clusters=clusters,body='Explore original material selection, testing, sourcing and business guides. Technical and regulatory content requires qualified review before public release.')
    g=GUIDE_CONTENT.get(guide)
    if not g:abort(404)
    return page(g['title'],guide_content=g,body=g['intro'])

@app.get('/tools/')
@app.get('/tools/<tool>/')
def tools(tool=None):
    names={'batch':'Batch calculator','blend':'Blend calculator','spray':'Spray planner','cost':'Cost and margin','base-load':'Base-relative fragrance load','yield':'Batch yield','dilution':'Concentration dilution','scale':'Formula scaling'}
    if tool is None: return page('Maker calculators',links=[(v,url_for('tools',tool=k)) for k,v in names.items() if release.available('/tools/'+k+'/')]+[('IFRA documented limit comparison','/tools/ifra-check/'),('Documented wick and wax finder','/tools/wick-selector/'),('My private formulation notebook','/account/formulas/')])
    if tool not in names: abort(404)
    return page(names[tool],tool=tool,tool_copy=TOOL_CONTENT[tool],body=TOOL_CONTENT[tool]['intro'])

@app.get('/glossary/')
def glossary():
    return page('Fragrance and maker terminology',glossary=GLOSSARY,body='A practical reference for sourcing, formulation, documentation and commercial terminology. Definitions are general; use the actual supplier data and applicable standards.')

@app.get('/<info>/')
def info(info):
    if info=='cart': return redirect('/basket/')
    g=BUSINESS_CONTENT.get(info)
    if not g:abort(404)
    return page(g['title'],guide_content=g,body=g['intro'])

@app.get('/services/')
def service_hub():
    return page('Services and sourcing enquiries',body='Explore proposed sourcing and project workflows. Every commercial capability, price and lead time is subject to verification.',links=[(g['title'],'/'+key+'/') for key,g in BUSINESS_CONTENT.items() if release.available('/'+key+'/')])

@app.get('/market-guides/')
@app.get('/market-guides/<code>/')
def market_guides(code=None):
    if code is None:
        return page('International sourcing research',body='Country-specific purchasing and import research; not a list of confirmed delivery destinations.',links=[(g['name'],'/market-guides/'+key+'/') for key,g in MARKET_GUIDES.items() if release.available('/market-guides/'+key+'/')])
    g=MARKET_GUIDES.get(code.lower())
    if not g:abort(404)
    return page(g['title'],guide_content=g,body=g['intro'],links=g.get('buying_links', []))

@app.route('/contact/',methods=['GET','POST'])
def contact():
    if request.method=='GET':
        session['csrf']=secrets.token_urlsafe(32)
        return page('Sourcing enquiry',contact=True,csrf=session['csrf'])
    token=session.get('csrf','')
    if not token or not hmac.compare_digest(token,request.form.get('csrf','')): abort(400)
    fields={k:request.form.get(k,'').strip() for k in ('name','email','country','request')}
    if any(not fields[k] or len(fields[k])>n for k,n in [('name',120),('email',254),('country',100),('request',4000)]) or '@' not in fields['email']: abort(400)
    fields['email']=fields['email'].lower()
    # Do not put the contact details in URLs or logs.
    eid=uuid.uuid4()
    with db() as c:
        c.execute("INSERT INTO enquiries(id,name,email,country,request) VALUES(%s,%s,%s,%s,%s)",(eid,fields['name'],fields['email'],fields['country'],fields['request']))
    session.pop('csrf',None)
    return page('Enquiry recorded',body='Reference '+str(eid)+'. Your request was saved for review. No order was placed and no email was sent.')

@app.get('/api/catalog')
def catalog():
    with db() as c:
        rows=c.execute("SELECT slug,name,description,fragrance_family,origin_country FROM products WHERE state='approved' ORDER BY id LIMIT 100").fetchall()
    return jsonify(products=rows)

@app.get('/quick-order/')
def quick_order():
    q=request.args.get('q','').strip()[:120]
    offset=release.offset_arg()
    with db() as c:
        rows=c.execute("""SELECT v.id,v.sku,v.pack_label,p.name FROM variants v JOIN products p ON p.id=v.product_id WHERE v.active AND """+release.product_condition()+"""
        AND (v.sku ILIKE %s OR p.name ILIKE %s) ORDER BY v.sku LIMIT 101 OFFSET %s""",('%'+q+'%','%'+q+'%',offset)).fetchall()
    return render_template('operations.html',title='Quick order',csrf=csrf(),quick_order=True,rows=rows[:100],q=q,**release.paging(rows,offset,q=q))
