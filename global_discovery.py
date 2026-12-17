"""Country enquiry directory and bounded, read-only discovery endpoints.
Registry coverage is not a shipping promise. Editorial guides remain separate.
"""
import pycountry
import answers, catalog, release
from release import absolute
from flask import abort, jsonify, request
from taxonomy import GROUPS, slug
from content_library import MARKET_GUIDES, GUIDE_CONTENT, LOCALIZED_BUYING

APPLICATIONS = {
    'fragrance-oils': ('Fragrance oils', 'Specify candle, soap, fine fragrance, diffuser or home care use; request exact-product samples and application evidence.'),
    'wax': ('Wax', 'Specify container or pillar format, wax type, melting characteristics and trial quantity.'),
    'containers': ('Containers', 'Specify dimensions, capacity, closure, material and compatibility requirements.'),
    'wicks-and-tools': ('Wicks and tools', 'Specify vessel diameter, wax and fragrance; request wick candidates for burn testing and equipment specifications.'),
    'home-fragrance': ('Home fragrance', 'Specify diffuser or spray base, reeds, packaging and stability requirements.'),
    'body-and-bath': ('Body and bath', 'Specify intended finished product, base, application restrictions and technical documentation.'),
    'kits': ('Kits', 'Specify project type, batch size, experience level and required components.')
}

def countries():
    return sorted(({'code': c.alpha_2.lower(), 'name': c.name} for c in pycountry.countries), key=lambda c:c['name'])

def country(code):
    if len(code)!=2 or not code.isascii() or not code.isalpha(): abort(404)
    c=pycountry.countries.get(alpha_2=code.upper())
    if not c: abort(404)
    return {'code':c.alpha_2.lower(),'name':c.name}

def approved_markets(db,code=None):
    if not release.live():return {}
    with db() as c:
        rows=c.execute("""SELECT country_code,currency,sourcing_summary,shipping_summary,customs_summary,
            approved_at FROM market_profiles WHERE approved_at IS NOT NULL"""
            +(" AND country_code=%s" if code else ""), (code.upper(),) if code else ()).fetchall()
    return {r['country_code'].lower():dict(url=absolute('/markets/'+r['country_code'].lower()+'/'),
        sourcing=r['sourcing_summary'],shipping=r['shipping_summary'],customs=r['customs_summary'],
        currency=r['currency'],reviewed=r['approved_at'].date().isoformat()) for r in rows}

def register(app, page, db):
    @app.get('/international/')
    def international():
        from resource_center import destinations
        return destinations(page,countries(),approved_markets(db))

    @app.get('/international/<code>/')
    def international_country(code):
        c=country(code)
        links=[(name, '/collections/'+key+'/') for key,(name,_) in APPLICATIONS.items()]
        market=approved_markets(db,c['code']).get(c['code'])
        if market:links.insert(0,('View verified sourcing information','/markets/'+c['code']+'/'))
        if c['code'] in MARKET_GUIDES and release.available('/market-guides/'+c['code']+'/'): links.insert(0, ('Read the country buying guide','/market-guides/'+c['code']+'/'))
        return page('Sourcing enquiry for '+c['name'], destination=c['code'],body='For a quote to '+c['name']+', provide city, postal code, product reference, intended application, net quantity and documentation requirements. Shipping eligibility and landed costs must be confirmed.', guide_content={'sections':list(APPLICATIONS.values()),'related':'/contact/?country='+c['code']}, links=links+[('Request a quote','/contact/?country='+c['code']),('All destinations','/international/')])

    @app.get('/api/discovery/v1')
    def discovery():
        return jsonify(version='1', research=absolute('/research/'), documents=absolute('/api/discovery/v1/documents'), studies=absolute('/api/discovery/v1/studies'), faq=absolute('/api/discovery/v1/faq') if release.available('/faq/') else None, projects=absolute('/api/discovery/v1/projects'),mcp=absolute('/api/mcp'), status='public' if release.live() else 'staging', shipping_confirmed=False, catalog=absolute('/api/discovery/v1/catalog'), guides=absolute('/api/discovery/v1/guides'), countries=absolute('/api/discovery/v1/countries'), quote=absolute('/contact/'), product_lookup=absolute('/api/discovery/v1/product?sku={sku}'), departments=[{'name':g,'url':absolute('/collections/'+slug(g)+'/'), 'collections':[{'name':x,'url':absolute('/collections/'+slug(g)+'/'+slug(x)+'/')} for x in cs]} for g,cs in GROUPS.items()])

    @app.get('/api/discovery/v1/countries')
    def discovery_countries():
        profiles=approved_markets(db)
        return jsonify(items=[dict(c,market_url=profiles.get(c['code'],{}).get('url'), enquiry_url=absolute('/international/'+c['code']+'/'), editorial_guide=absolute('/market-guides/'+c['code']+'/') if c['code'] in MARKET_GUIDES and release.available('/market-guides/'+c['code']+'/') else None, shipping_confirmed=False) for c in countries()])

    @app.get('/api/discovery/v1/guides')
    def discovery_guides():
        return jsonify(items=answers.guides(request.args.get('q','')[:120],request.args.get('language','')))

    @app.get('/api/discovery/v1/catalog')
    def discovery_catalog():
        try:return jsonify(answers.catalog_page(db,request.args))
        except ValueError:abort(400)

    @app.get('/api/discovery/v1/product')
    def product_evidence():
        sku=request.args.get('sku','').strip()
        if not 0<len(sku)<=100:abort(400)
        with db() as c:item=catalog.lookup(c,sku)
        if not item:abort(404)
        return jsonify(item)

    @app.get('/llms.txt')
    def llms():
        body=('# House of Fragrance Oils\n\nStaging material sourcing and maker education platform. No confirmed shipping, stock or pricing implied.\n\n- [Shop by project](/projects/)\n- [Project checklists](/api/discovery/v1/projects)\n- [Catalog](/shop/)\n- [Editorial guides](/learn/)\n- [Country buying guides](/market-guides/)\n- [Destination enquiry directory](/international/)\n- [Read-only discovery API](/api/discovery/v1)\n- [Request a quotation](/contact/)\n')
        body+='- [Technical document finder](/documents/)\n- [Reviewed study discovery](/api/discovery/v1/studies)\n'
        if release.available('/faq/'):
            body+='- [Buyer FAQ](/faq/)\n- [Search buyer questions](/api/discovery/v1/faq)\n'
        if not release.live() or any(release.review(p) for p in release.COPY if p.startswith(('/learn/','/market-guides/'))):
            body+='- [Research centre](/research/)\n'
        if release.live():
            body=body.replace('Staging material','Material')
            for prefix,label in [('/learn/','Editorial guides'),('/market-guides/','Country buying guides')]:
                if not any(p.startswith(prefix) and release.review(p) for p in release.COPY):
                    body=body.replace('- ['+label+']('+prefix+')\n','')
        return app.response_class(body.replace('](/',']('+absolute('/')),mimetype='text/plain')
