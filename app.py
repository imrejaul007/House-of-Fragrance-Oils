import os, secrets, uuid, hmac
from pathlib import Path
from flask import Flask, render_template, request, abort, jsonify, session, redirect, url_for
import psycopg
from database import db
from taxonomy import GROUPS, GUIDES, slug
from operations import bp, csrf
import commerce
import publishing
import catalog as materials
import release
import answers
import measurement, enquiries
import buyer_support
import readiness
import pilot
import correspondence
import reconciliation
from flask import g
import identity
import catalog_ops
import payments
import localization
import services
import procurement
import maker
import compatibility
import projects
from operations import guard
from content_library import collection_copy, GUIDE_CONTENT, BUSINESS_CONTENT, MARKET_GUIDES, TOOL_CONTENT, GLOSSARY

app=Flask(__name__)
app.config.update(SECRET_KEY=os.environ["SECRET_KEY"], MAX_CONTENT_LENGTH=32768,
                  SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SECURE=True, SESSION_COOKIE_SAMESITE="Lax")

app.register_blueprint(bp)
release.configure(app)
app.before_request(measurement.landing)
app.jinja_env.filters["price"]=commerce.price
app.jinja_env.globals.update(store_groups=GROUPS,store_slug=slug)

@app.after_request
def headers(r):
    if not (release.live() and r.status_code==200 and (release.indexable() or request.endpoint in ('static','ops.image','ops.rendition','ops.sitemap','ops.sitemap_part','robots'))):
        r.headers["X-Robots-Tag"]="noindex, nofollow"
    r.headers["X-Content-Type-Options"]="nosniff"
    r.headers["Referrer-Policy"]="no-referrer"
    r.headers["Content-Security-Policy"]="default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    if r.status_code>=400 or session.get('last_enquiry') or session.get('basket') or session.get('customer') or session.get('staff') or request.endpoint=='ops.localized_product' or request.path.startswith(('/contact','/cookies','/quote-status','/compare','/api','/staff','/account','/basket','/logout','/quick-order','/products/','/webhooks/')):
        r.headers['Cache-Control']='no-store'
    if request.method=='GET' and r.status_code==200 and request.endpoint in measurement.EVENTS:
        measurement.record(measurement.EVENTS[request.endpoint])
    return r

@app.errorhandler(psycopg.Error)
def unavailable(e):
    app.logger.error("Database operation failed: %s",type(e).__name__)
    return error_page(503)

def error_page(code):
    g.rendering_error=True
    title,message={
        400:('Request could not be processed','Check the fields and reopen the form if the session has expired.'),
        403:('Access unavailable','Sign in with the matching account and check email verification.'),
        409:('The record has changed or is unavailable','Review the latest details before trying again. If a pack or quote is unavailable, contact the sourcing team.'),
        413:('Submission too large','Shorten your message or reduce the file size before trying again.'),
        404:('Page unavailable','Check the address or browse the material catalogue.'),
        500:('Something went wrong','Please try again. If you just submitted a request, check your account before resubmitting.'),
        503:('Service temporarily unavailable','Please try again shortly. Your account and the catalogue may be unavailable while service recovers.')
    }[code]
    if request.path.startswith(('/api/','/webhooks/','/healthz')):
        return jsonify(error=title),code
    return page(title,body=message,links=[('Catalogue','/shop/'),('Account','/account/')]),code

@app.errorhandler(400)
@app.errorhandler(403)
@app.errorhandler(409)
@app.errorhandler(413)
@app.errorhandler(404)
@app.errorhandler(500)
def missing_or_failed(e):
    return error_page(e.code)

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
    description=(product['description'] if product else kw.get('summary') or kw.get('body') or (kw.get('editorial') or {}).get('intro') or title+' — House of Fragrance Oils sourcing and learning studio')
    structured=materials.schema(product,kw,request.path) if product else None
    if request.endpoint=='projects' and canonical:
        listed=[(name,path) for name,path in kw['links'] if path.startswith(('/projects/','/collections/')) and path!='/projects/']
        structured={'@context':'https://schema.org','@type':'ItemList','name':title,'url':canonical,
                    'itemListElement':[dict({'@type':'ListItem'},position=pos,name=name,url=release.absolute(path))
                                      for pos,(name,path) in enumerate(listed,1)]}
    record=release.review(request.path)
    if record and canonical and kw.get('guide_content'):
        structured={'@context':'https://schema.org','@type':'Article','headline':title,
                    'url':canonical,'dateModified':record['date'],'author':{'@type':'Organization','name':'House of Fragrance Oils'}}
    return render_template('page.html',title=title,groups=GROUPS,slug=slug,ops_csrf=csrf() if product else None,canonical=canonical,description=description,structured=structured,**kw)

projects.register(app,page)

@app.route('/cookies/',methods=['GET','POST'])
def cookies():
    if request.method=='POST':
        guard()
        if request.form.get('choice') not in ('yes','no'):abort(400)
        session['metrics_choice']=request.form['choice']
        session.pop('landing_context',None)
        return redirect('/cookies/?saved=1',303)
    return page('Cookie choices',cookies_form=True,csrf=csrf(),blocked=measurement.blocked(),
                configured=os.getenv('AGGREGATE_METRICS')=='1')

@app.get('/')
def home():
    with db() as c:
        featured=c.execute("""SELECT p.slug,p.name,p.description,p.fragrance_family,
        (SELECT json_build_object('id',id,'alt',alt_text) FROM product_images WHERE product_id=p.id AND approved_at IS NOT NULL AND trim(alt_text)<>'' ORDER BY sort_order,id LIMIT 1) AS cover,
        EXISTS(SELECT 1 FROM variants v WHERE v.product_id=p.id AND v.active AND v.available_qty>0) AS has_stock,
        EXISTS(SELECT 1 FROM documents x WHERE x.product_id=p.id AND x.verified_at IS NOT NULL AND x.content IS NOT NULL AND (x.issued_on IS NULL OR x.issued_on<=current_date) AND (x.expires_on IS NULL OR x.expires_on>=current_date)) AS has_docs
        FROM products p WHERE """+release.product_condition()+"""
        AND EXISTS (SELECT 1 FROM product_images i WHERE i.product_id=p.id
            AND i.approved_at IS NOT NULL AND trim(i.alt_text)<>'')
        AND EXISTS (SELECT 1 FROM documents d WHERE d.product_id=p.id
            AND d.verified_at IS NOT NULL AND d.content IS NOT NULL
            AND (d.issued_on IS NULL OR d.issued_on<=current_date)
            AND (d.expires_on IS NULL OR d.expires_on>=current_date))
        ORDER BY p.created_at DESC,p.id DESC LIMIT 8""").fetchall()
    return page('Fragrance oils, candle supplies and perfumery materials',home=True,summary='Compare fragrance oils, waxes, packs and product documentation for candles, perfumery and home care. Plan a trial batch and request a written quote.',featured=featured)

from global_discovery import register as register_discovery
register_discovery(app, page, db)
from discovery_mcp import register_mcp
register_mcp(app, db)

@app.get('/pilot/')
@app.get('/pilot/<key>/')
def sample_pilot(key=None):
    if release.live():
        abort(404)
    if key is not None and key not in pilot.GROUPS:
        abort(404)
    return page('Fragrance oil sourcing pilot', pilot_groups=pilot.groups(key))

@app.get('/shop/')
@app.get('/finder/')
def shop():
    q=request.args.get('q','').strip()[:120]
    family=request.args.get('family','').strip()[:100]
    department=request.args.get('department','').strip()[:100]
    application=request.args.get('application','').strip()[:100]
    outcome=request.args.get('outcome','')
    if outcome not in ('','passed','failed','inconclusive','unclassified'):
        abort(400)
    available=request.args.get('available','')=='1'
    evidence=request.args.get('evidence','')=='1'
    sort=request.args.get('sort','name')
    offset=release.offset_arg()
    with db() as c:
        products=materials.search(c,q,family,department,application,available,evidence,sort,offset,outcome=outcome)
        alternates=localization.catalog_alternates(c) if request.path=='/shop/' and not (q or offset or family or department or application or evidence or available or outcome or sort!='name') else []
        families=c.execute("SELECT DISTINCT fragrance_family FROM products p WHERE "+release.product_condition()+" AND fragrance_family IS NOT NULL ORDER BY fragrance_family").fetchall()
        applications=c.execute("""SELECT DISTINCT t.application FROM application_tests t JOIN products p ON p.id=t.product_id JOIN documents x ON x.id=t.evidence_document_id AND x.product_id=t.product_id AND x.kind='TEST' WHERE """+release.product_condition()+""" AND t.approved_at IS NOT NULL AND x.verified_at IS NOT NULL AND x.content IS NOT NULL AND (x.issued_on IS NULL OR x.issued_on<=current_date) AND (x.expires_on IS NULL OR x.expires_on>=current_date) ORDER BY t.application""").fetchall()
    filters=dict(q=q,family=family,department=department,outcome=outcome,application=application,available='1' if available else '',evidence='1' if evidence else '',sort=sort)
    g.eligible=request.path=='/shop/' and bool(products)
    if not products and not offset and any((q,family,department,application,available,evidence,outcome)):measurement.record('empty_results')
    return page('Fragrance and material finder' if request.path=='/finder/' else 'Explore materials',products=products[:100],alternates=alternates,search=True,families=families,applications=applications,**release.paging(products,offset,**filters),**filters)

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
        products=c.execute("""SELECT p.slug,p.name,p.description,p.fragrance_family,(SELECT json_build_object('id',id,'alt',alt_text) FROM product_images WHERE product_id=p.id AND approved_at IS NOT NULL ORDER BY sort_order,id LIMIT 1) AS cover,
        EXISTS(SELECT 1 FROM variants v WHERE v.product_id=p.id AND v.active AND v.available_qty>0) AS has_stock,
        EXISTS(SELECT 1 FROM documents x WHERE x.product_id=p.id AND x.verified_at IS NOT NULL AND x.content IS NOT NULL AND (x.issued_on IS NULL OR x.issued_on<=current_date) AND (x.expires_on IS NULL OR x.expires_on>=current_date)) AS has_docs
        FROM products p JOIN collections co ON co.id=p.collection_id JOIN departments d ON d.id=co.department_id WHERE """+release.product_condition()+""" AND
        ((d.slug=%s AND (co.slug=%s OR %s='all-fragrance-oils')) OR EXISTS(SELECT 1 FROM product_collections pc JOIN collections cc ON cc.id=pc.collection_id JOIN departments dd ON dd.id=cc.department_id WHERE pc.product_id=p.id AND dd.slug=%s AND (cc.slug=%s OR %s='all-fragrance-oils'))) ORDER BY p.name,p.id LIMIT 101 OFFSET %s""",(department,collection,collection,department,collection,collection,offset)).fetchall()
    g.eligible=bool(products)
    return page(label,department_name=name,department_key=department,collection_name=label,editorial=collection_copy(name,label) if offset==0 and (not release.live() or release.review(request.path)) else None,products=products[:100],**release.paging(products,offset))

@app.get('/products/<product>/')
def detail(product):
    with db() as c:
        p=c.execute("SELECT p.id,p.slug,p.name,p.description,p.origin_country,p.fragrance_family,p.notes_top,p.notes_middle,p.notes_base,d.slug AS dept,d.name AS department,co.name AS category,co.slug AS collection FROM products p JOIN collections co ON co.id=p.collection_id JOIN departments d ON d.id=co.department_id WHERE p.slug=%s AND "+release.product_condition(),(product,)).fetchone()
        if not p: abort(404)
        offset=release.offset_arg(50)
        data=materials.details(c,p,offset)
        if offset and not data['reviews']:abort(404)
        alternates=localization.alternate_products(c,p['id'],product)
        related=c.execute("SELECT slug,name FROM products p WHERE "+release.product_condition()+" AND id<>%s AND fragrance_family=%s ORDER BY name LIMIT 6",(p['id'],p['fragrance_family'])).fetchall()
    root='/collections/'+p['dept']+'/'
    trail=[('Home','/'),(p['department'],root),(p['category'],root+p['collection']+'/'),(p['name'],request.path)]
    return page(p['name'],product=p,alternates=alternates if not offset else [],related=related,trail=trail,
                prev_link=release.page_url(offset-50) if offset else None,
                next_link=release.page_url(offset+50) if data['more'] else None,**data)

@app.get('/learn/')
@app.get('/learn/<guide>/')
def learn(guide=None):
    if guide is None:
        clusters={}
        for key,g in GUIDE_CONTENT.items():
            if release.available('/learn/'+key+'/'):clusters.setdefault(g['cluster'],[]).append((g['title'],url_for('learn',guide=key)))
        from flask import g as context
        context.eligible=bool(clusters)
        return page('Learning studio',guide_clusters=clusters,body='Explore selection, testing and purchasing methods. Follow the links to compare relevant materials and request a written quote.')
    g=GUIDE_CONTENT.get(guide)
    if not g:abort(404)
    related=[(child,path) for group,children in GROUPS.items() for child in children
        if (path:='/collections/'+slug(group)+'/'+slug(child)+'/') and release.COLLECTIONS[path]['guide']==request.path]
    return page(g['title'],guide_content=g,body=g['intro'],links=related)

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
    return page('Services and sourcing enquiries',body='Explore sourcing and project enquiries. Confirm scope, price and timing in a written quotation.',links=[(g['title'],'/'+key+'/') for key,g in BUSINESS_CONTENT.items() if release.available('/'+key+'/')])

@app.get('/market-guides/')
@app.get('/market-guides/<code>/')
def market_guides(code=None):
    if code is None:
        from flask import g as context
        context.eligible=any(release.available('/market-guides/'+key+'/') for key in MARKET_GUIDES)
        return page('International sourcing research',body='Country-specific purchasing and import research; not a list of confirmed delivery destinations.',links=[(g['name'],'/market-guides/'+key+'/') for key,g in MARKET_GUIDES.items() if release.available('/market-guides/'+key+'/')])
    g=MARKET_GUIDES.get(code.lower())
    if not g:abort(404)
    return page(g['title'],guide_content=g,body=g['intro'],destination=code.lower(),links=[(name,('/contact/?country='+code.lower() if href=='/contact/' else href)) for name,href in g.get('buying_links', [])])

enquiries.register(app,page,db)

@app.get('/api/catalog')
def catalog():
    try:result=answers.catalog_page(db,{'limit':100,**request.args.to_dict()})
    except ValueError:abort(400)
    return jsonify(products=result['items'],next_offset=result['next_offset'])

@app.get('/quick-order/')
def quick_order():
    q=request.args.get('q','').strip()[:120]
    offset=release.offset_arg()
    with db() as c:
        rows=c.execute("""SELECT v.id,v.sku,v.pack_label,p.name FROM variants v JOIN products p ON p.id=v.product_id WHERE v.active AND """+release.product_condition()+"""
        AND (v.sku ILIKE %s OR p.name ILIKE %s) ORDER BY v.sku LIMIT 101 OFFSET %s""",('%'+q+'%','%'+q+'%',offset)).fetchall()
    return render_template('operations.html',title='Quick order',csrf=csrf(),quick_order=True,rows=rows[:100],q=q,**release.paging(rows,offset,q=q))
