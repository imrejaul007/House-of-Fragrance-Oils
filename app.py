from datetime import datetime, timezone
import os, secrets, uuid, hmac
from pathlib import Path
from flask import Flask, render_template, request, abort, jsonify, session, redirect, url_for
import psycopg
from database import db
from taxonomy import GROUPS, GUIDES, slug
from operations import bp, csrf
import commerce
from money import EXPONENTS, minor_bound
import publishing
import catalog as materials
import house_media
import release
import answers
import resource_center
import research_studies
import basket_support
import product_buying
import measurement, enquiries
import buyer_support
import readiness
import pilot
import correspondence
import reconciliation
from flask import g
import identity
import catalog_ops
import document_lifecycle
import payments
import live_checkout
import direct_offers
import bundle_offers
import launch_readiness
import localization
import services
import procurement
import maker
import compatibility
import projects
from operations import guard
from content_library import collection_copy, GUIDE_CONTENT, BUSINESS_CONTENT, MARKET_GUIDES, TOOL_CONTENT, GLOSSARY, PLANNING_TOOLS

app=Flask(__name__)
app.config.update(SECRET_KEY=os.environ["SECRET_KEY"], MAX_CONTENT_LENGTH=32768,
                  SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SECURE=True, SESSION_COOKIE_SAMESITE="Lax")

app.register_blueprint(bp)
release.configure(app)
app.jinja_env.tests['house_size'] = house_media.pack_key
app.jinja_env.globals['collection_art'] = house_media.collection_art
app.before_request(measurement.landing)
app.jinja_env.filters["price"]=commerce.price
# Published pack reference prices are opt-in, and never represent an instant purchase offer.
app.jinja_env.globals["show_reference_prices"]=lambda: os.getenv("SHOW_REFERENCE_PRICES")=="1"
SCENTS = {"floral":"Floral", "woody":"Woody", "amber-and-resin":"Amber",
          "citrus":"Citrus", "gourmand":"Gourmand", "fresh-and-marine":"Fresh",
          "fruity":"Fruity", "spicy":"Spicy", "herbal":"Herbal"}

# Only exact sensory terms get art. No match is used as ingredient evidence.
NOTE_ART={oil['name'].casefold():ref.lower() for ref,oil in pilot.OILS.items()}

def note_art(text):
    if not text:return []
    names=[part.strip().casefold() for part in text.split(',')]
    return list(dict.fromkeys(NOTE_ART[name] for name in names if name in NOTE_ART))[:3]

def material_art(family, department):
    key = slug(family or '')
    return key if key in SCENTS else next(
        (slug(name) for name in GROUPS if slug(name)==department), 'fragrance-oils')

app.jinja_env.globals.update(store_groups=GROUPS,basket_words=basket_support.LABELS,store_slug=slug, scent_families=SCENTS,
                            material_art=material_art, note_art=note_art, maker_projects=projects.FEATURED,
                            buying_markets=MARKET_GUIDES)

@app.after_request
def headers(r):
    if not (release.live() and r.status_code==200 and (release.indexable() or request.endpoint in ('static','ops.image','ops.rendition','ops.sitemap','ops.sitemap_part','robots'))):
        r.headers["X-Robots-Tag"]="noindex, nofollow"
    r.headers["X-Content-Type-Options"]="nosniff"
    r.headers["Referrer-Policy"]="no-referrer"
    r.headers["Content-Security-Policy"]="default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    if getattr(g,'card_forms',False) or request.endpoint=='health' or r.status_code>=400 or session.get('last_enquiry') or session.get('basket') or session.get('customer') or session.get('staff') or request.endpoint=='ops.localized_product' or request.path.startswith(('/contact','/cookies','/quote-status','/compare','/api','/staff','/account','/basket','/logout','/quick-order','/products/','/webhooks/')):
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
        ready=bool(expected) and actual==expected==list(range(1,len(expected)+1))
        if ready:
            ready=c.execute("""SELECT
                (SELECT count(*) FROM departments)=7 AND
                (SELECT count(*) FROM collections)=62 AND
                (SELECT count(*) FROM country_registry)=249 AND
                EXISTS (SELECT 1 FROM pg_trigger WHERE tgrelid='products'::regclass
                    AND tgname='product_translation_source_change' AND tgenabled IN ('O','A'))
                AS ok""").fetchone()['ok']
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
    if kw.get('department_name'):
        name=kw['department_name']
        if not kw.get('editorial'):
            description=f'Explore {title.lower()} in the {name.lower()} catalog. Compare pack options, review supporting documents and request a sourcing quote.' if kw.get('collection_name') else f'Browse {len(kw["links"])} {name.lower()} collections and request samples, packs and supporting documentation for your project.'
    if canonical and release.indexable() and request.endpoint in ('category','shop','home','research_center'):
        if kw.get('home'):
            structured={'@context':'https://schema.org','@type':'WebSite','name':release.SELLER['name'],
                        '@id':canonical+'#website','url':canonical,'publisher':{'@id':canonical+'#organization'}}
        else:
            entries=[(r['title'],r['url']) for r in kw.get('results',[])] or kw.get('links') or [(row['name'],'/products/'+row['slug']+'/') for row in kw.get('products',[])]
            if entries:
                structured={'@context':'https://schema.org','@type':'CollectionPage','url':canonical,
                    'name':title,'description':release.summary(description),
                    'mainEntity':{'@type':'ItemList','itemListElement':[
                        {'@type':'ListItem','position':pos,'name':name,'url':release.absolute(path)}
                        for pos,(name,path) in enumerate(entries,1)]}}
    if request.endpoint=='projects' and canonical and release.indexable():
        listed=[(name,path) for name,path in kw['links'] if path.startswith(('/projects/','/collections/')) and path!='/projects/']
        structured={'@context':'https://schema.org','@type':'ItemList','name':title,'url':canonical,
                    'itemListElement':[dict({'@type':'ListItem'},position=pos,name=name,url=release.absolute(path))
                                      for pos,(name,path) in enumerate(listed,1)]}
    record=release.review(request.path)
    if record and canonical and kw.get('guide_content') and request.endpoint in ('learn','market_guides'):
        structured={'@context':'https://schema.org','@type':'Article','headline':title,
                    'url':canonical,'dateModified':record['date'],'description':release.summary(description),
                    'author':{'@type':'Organization','name':'House of Fragrance Oils','@id':release.absolute('/#organization')}}
        references=[href for _,href in kw['guide_content'].get('sources',[]) if href.startswith('https://')]
        if references:structured['citation']=references
    # Quick quote forms carry a private session token, never a cacheable public page.
    if any(row.get('pack_id') for key in ('products','featured','popular','related') for row in kw.get(key,[])):
        kw['card_csrf']=csrf()
        g.card_forms=True
    return render_template('page.html',title=title,groups=GROUPS,slug=slug,ops_csrf=csrf() if product else None,canonical=canonical,description=description,structured=structured,**kw)

projects.register(app,page)
resource_center.register(app,page)
import document_center
document_center.register(app,page,db)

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
        featured=c.execute("""SELECT p.slug,p.name,p.description,p.fragrance_family,p.origin_country,
        (SELECT d.slug FROM collections co JOIN departments d ON d.id=co.department_id WHERE co.id=p.collection_id) AS dept,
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
        materials.card_facts(c,featured)
        popular=materials.popular_cards(c)
    return page('Fragrance oils, candle supplies and perfumery materials',home=True,summary='Compare fragrance oils, waxes, packs and product documentation for candles, perfumery and home care. Plan a trial batch and request a written quote.',featured=featured,popular=popular)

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
    return browse('Fragrance and material finder' if request.path=='/finder/' else 'Explore materials')


def browse(title,department='',collection='',**context):
    offset=release.offset_arg()
    def clean(value):
        value=value.strip()
        if len(value)>120 or '\x00' in value:abort(400)
        return value
    def arg(key):
        values=request.args.getlist(key)
        if len(values)>1:abort(400)
        return clean(values[0]) if values else ''
    multi_keys=('family','application','pack','document','origin')
    def many(key):
        values=request.args.getlist(key)
        if len(values)>12:abort(400)
        values=[clean(v) for v in values]
        if key in ('origin','document'):values=[v.upper() for v in values]
        return list(dict.fromkeys(v for v in values if v))
    filters={k:arg(k) for k in ('q','outcome')}
    filters.update({k:many(k) for k in multi_keys})
    if any(len(v)!=2 or not v.isascii() or not v.isalpha() for v in filters['origin']):
        abort(400)
    if filters['outcome'] not in ('','passed','failed','inconclusive','unclassified'):
        abort(400)
    if not collection:
        department=filters['department']=arg('department')
    price_enabled=app.jinja_env.globals['show_reference_prices']()
    filters.update(price_currency=arg('price_currency').upper(),price_min=arg('price_min'),price_max=arg('price_max'))
    currency=filters['price_currency']
    if any(filters[k] for k in ('price_currency','price_min','price_max')) and not price_enabled:abort(400)
    if currency and currency not in EXPONENTS:abort(400)
    try:
        low=minor_bound(filters['price_min'],currency)
        high=minor_bound(filters['price_max'],currency)
    except ValueError:abort(400)
    if low is not None and high is not None and low>high:abort(400)
    filtered=any(filters.values())
    default_sort='relevance' if filters['q'] else 'name'
    requested_sort=arg('sort')
    price_sorts=('price_asc','price_desc')
    if requested_sort in price_sorts and not (price_enabled and currency):abort(400)
    filters['sort']=requested_sort if requested_sort in ('name','name_desc','new','stock','relevance',*price_sorts) else default_sort
    for flag in ('available','evidence','photo'):
        filters[flag]='1' if arg(flag)=='1' else ''
        filtered=filtered or bool(filters[flag])
    args=dict(filters,department=department,collection=collection,available=bool(filters['available']),
              evidence=bool(filters['evidence']),photo=bool(filters['photo']))
    args.pop('price_min');args.pop('price_max')
    args.update(min_price=low,max_price=high)
    with db() as c:
        c.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
        products=materials.search(c,offset=offset,with_total=True,**args)
        result_total=products[0]['result_total'] if products else 0
        materials.card_facts(c,products[:100],pack=args['pack'],available=args['available'],
                             price_currency=currency,min_price=low,max_price=high,sort=filters['sort'])
        facets=materials.facets(c,department,collection,include_prices=price_enabled)
        alternates=localization.catalog_alternates(c) if request.path=='/shop/' and not (
            filtered or offset or filters['sort']!='name') else []
    g.eligible=bool(products) and request.path!='/finder/'
    if not products and not offset and filtered:measurement.record('empty_results')
    if not collection:
        context['summary']='Search fragrance oils and maker supplies by scent, pack code or tested application. Compare documents, test outcomes and available packs for a quotation.'
    labels={'q':'Search','family':'Family','department':'Department','application':'Tested application',
            'outcome':'Recorded outcome','pack':'Pack','document':'Document','origin':'Recorded origin',
            'available':'Recorded stock','evidence':'Reviewed documents','photo':'Approved photo',
            'price_currency':'Reference currency','price_min':'Minimum reference price','price_max':'Maximum reference price'}
    department_names={slug(g):g for g in GROUPS}
    chips=[]
    for key,label in labels.items():
        value=filters.get(key)
        if not value:continue
        for selected in value if key in multi_keys else [value]:
            remaining=dict(filters)
            if key in multi_keys:remaining[key]=[v for v in value if v!=selected]
            else:remaining.pop(key,None)
            if key=='price_currency':
                remaining.pop('price_min',None);remaining.pop('price_max',None)
                if remaining['sort'] in price_sorts:remaining['sort']=default_sort
            shown=department_names.get(selected,selected) if key=='department' else selected
            if key in ('price_min','price_max'):
                shown=commerce.price(low if key=='price_min' else high,currency)
            text=label if key in ('available','evidence','photo') else label+': '+shown
            chips.append(dict(label=text,url=release.page_url(0,**remaining)))
    return page(title,products=products[:100],alternates=alternates,search=True,filtered=filtered,
                result_total=result_total,result_start=offset+1 if products else 0,
                result_end=offset+min(100,len(products)),filter_chips=chips,
                **release.paging(products,offset,**filters),**filters,**facets,**context)


@app.get('/collections/<department>/')
@app.get('/collections/<department>/<collection>/')
def category(department,collection=None):
    name=next((group for group in GROUPS if slug(group)==department),None)
    if name is None:abort(404)
    root='/collections/'+department+'/'
    trail=[('Home','/'),(name,root)]
    show_copy=not release.live() or release.review(request.path)
    if collection is None:
        if release.live():
            with db() as c:
                where,params=materials.scope(department)
                g.eligible=bool(c.execute('SELECT 1'+materials.MEMBERSHIP+release.product_condition()+
                    ' AND '+where+' LIMIT 1',params).fetchone())
        return page(name,department_name=name,department_key=department,trail=trail,
                    editorial=collection_copy(name) if show_copy else None,
                    links=[(n,url_for('category',department=department,collection=slug(n))) for n in GROUPS[name]])
    label=next((n for n in GROUPS[name] if slug(n)==collection),None)
    if label is None:abort(404)
    trail.append((label,request.path))
    return browse(label,department,collection,department_name=name,department_key=department,
                  collection_name=label,trail=trail,
                  editorial=collection_copy(name,label) if show_copy and not release.offset_arg() else None)

@app.get('/packaging/')
def packaging():
    return page('Packaging and maker kits', packaging_guide=True,
                kit_designs=house_media.ALL_KITS, material_designs=list(house_media.SUPPLIES.values()),
                shipping_designs=house_media.PACKAGING,
                summary='Explore House packaging concepts for fragrance oils, maker supplies and discovery kits.')


@app.get('/pack-art/<int:variant_id>.svg')
def pack_art(variant_id):
    if variant_id > 2**63-1:
        abort(404)
    with db() as c:
        row = c.execute("""SELECT p.name, v.pack_label FROM variants v
            JOIN products p ON p.id=v.product_id
            JOIN collections co ON co.id=p.collection_id
            JOIN departments d ON d.id=co.department_id
            WHERE v.id=%s AND v.active AND d.slug='fragrance-oils'
            AND co.slug!='discovery-sets' AND """ + release.product_condition(), (variant_id,)).fetchone()
    key = house_media.pack_key(row['pack_label']) if row else None
    art = house_media.illustration(row['name'], key) if key else None
    if not art:
        abort(404)
    return app.response_class(art, mimetype='image/svg+xml',
                              headers={'Cache-Control':'private, no-store', 'X-Robots-Tag':'noindex'})


@app.get('/products/<product>/')
def detail(product):
    with db() as c:
        p=c.execute("SELECT p.id,p.slug,p.name,p.description,p.origin_country,p.fragrance_family,p.notes_top,p.notes_middle,p.notes_base,d.slug AS dept,d.name AS department,co.name AS category,co.slug AS collection FROM products p JOIN collections co ON co.id=p.collection_id JOIN departments d ON d.id=co.department_id WHERE p.slug=%s AND "+release.product_condition(),(product,)).fetchone()
        if not p: abort(404)
        offset=release.offset_arg(50)
        data=materials.details(c,p,offset)
        data['direct_order_available']=direct_offers.enabled() and bool(direct_offers.offers(c,slug=product))
        data['checked_at']=datetime.now(timezone.utc).strftime('%d %b %Y · %H:%M UTC')
        if offset and not data['reviews']:abort(404)
        alternates=localization.alternate_products(c,p['id'],product)
        related=materials.related_cards(c,p)
    token=csrf()
    data['pack_tokens']={v['id']:basket_support.pack_signature(
        dict(v,product_id=p['id'],slug=p['slug'],name=p['name']),token) for v in data['variants']}
    data['buying_questions']=product_buying.questions(p['dept'],p['collection'])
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
    names={'batch':'Batch calculator','blend':'Blend calculator','spray':'Spray planner','cost':'Cost and margin','base-load':'Base-relative fragrance load','yield':'Batch yield','dilution':'Concentration dilution','scale':'Formula scaling','density':'Mass and volume converter','pack-planner':'Pack requirement planner','retail-margin':'Selling price and margin','evaporation':'Diffuser mass loss tracker','mixed-strength':'Mixed concentrate strength','break-even':'Manufacturing break-even','landed-cost':'Landed cost per usable unit','stock-planner':'Production purchase planner','fill-yield':'Saleable fill yield'}
    names.update({key:record['name'] for key,record in PLANNING_TOOLS.items()})
    if tool is None: return page('Maker calculators',summary='Plan a trial batch, scale your formula, estimate yield or compare material costs. Find calculators and reviewed wax, wick and fragrance records.',links=[(v,url_for('tools',tool=k)) for k,v in names.items() if release.available('/tools/'+k+'/')]+[('IFRA documented limit comparison','/tools/ifra-check/'),('Documented wick and wax finder','/tools/wick-selector/'),('My private formulation notebook','/account/formulas/')])
    if tool not in names: abort(404)
    return page(names[tool],tool=tool,tool_copy=TOOL_CONTENT[tool],body=TOOL_CONTENT[tool]['intro'],
                tool_fields=PLANNING_TOOLS.get(tool,{}).get('fields'))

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

@app.get('/start-a-fragrance-oil-business/')
def oil_launch():
    return page('Start a Fragrance Oil Business from US$5,000', oil_launch=True,
                summary='Start a fragrance oil business with House of Fragrance Oils from US$5,000. Supply candle and home fragrance makers. Ask about distribution.')

enquiries.register(app,page,db)

@app.get('/api/storefront/suggestions')
def storefront_suggestions():
    import store_search
    if set(request.args) != {'q'} or len(request.args.getlist('q')) != 1:
        abort(400)
    try:
        q=store_search.normalize_query(request.args['q'])
    except ValueError:
        abort(400)
    if len(q)<2 or len(q.split())>8:
        items=[]
    else:
        with db() as c:
            c.execute("SET TRANSACTION READ ONLY")
            c.execute("SET LOCAL statement_timeout = '1500ms'")
            items=store_search.suggest(c,q)
    response=jsonify(items=items)
    response.headers['Cache-Control']='no-store'
    return response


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
