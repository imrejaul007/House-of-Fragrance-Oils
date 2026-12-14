"""Country enquiry directory and bounded, read-only discovery endpoints.
Registry coverage is not a shipping promise. Editorial guides remain separate.
"""
import pycountry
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

def register(app, page, db):
    @app.get('/international/')
    def international():
        return page('International fragrance and maker supply enquiries', body='Choose a destination to prepare a sourcing request. This ISO country and territory directory does not confirm shipping, stock or local presence.', links=[(c['name'], '/international/'+c['code']+'/') for c in countries()])

    @app.get('/international/<code>/')
    def international_country(code):
        c=country(code)
        links=[(name, '/collections/'+key+'/') for key,(name,_) in APPLICATIONS.items()]
        if c['code'] in MARKET_GUIDES: links.insert(0, ('Read the country buying guide','/market-guides/'+c['code']+'/'))
        return page('Sourcing enquiry for '+c['name'], body='For a quote to this destination, provide city, postal code, product reference, intended application, net quantity and documentation requirements. Shipping eligibility and landed costs must be confirmed.', guide_content={'sections':list(APPLICATIONS.values()),'related':'/contact/'}, links=links+[('Request a quote','/contact/'),('All destinations','/international/')])

    @app.get('/api/discovery/v1')
    def discovery():
        return jsonify(version='1', mcp='/api/mcp', status='staging', shipping_confirmed=False, catalog='/api/discovery/v1/catalog', guides='/api/discovery/v1/guides', countries='/api/discovery/v1/countries', quote='/contact/', departments=[{'name':g,'url':'/collections/'+slug(g)+'/', 'collections':[{'name':x,'url':'/collections/'+slug(g)+'/'+slug(x)+'/'} for x in cs]} for g,cs in GROUPS.items()])

    @app.get('/api/discovery/v1/countries')
    def discovery_countries():
        return jsonify(items=[dict(c, enquiry_url='/international/'+c['code']+'/', editorial_guide='/market-guides/'+c['code']+'/' if c['code'] in MARKET_GUIDES else None, shipping_confirmed=False) for c in countries()])

    @app.get('/api/discovery/v1/guides')
    def discovery_guides():
        return jsonify(items=[{'title':g['title'],'url':'/learn/'+k+'/','type':'editorial_draft'} for k,g in GUIDE_CONTENT.items()]+[{'title':g['title'],'url':'/market-guides/'+k+'/','type':'market_editorial_draft'} for k,g in MARKET_GUIDES.items()]+[{'title':g['title'],'url':'/l/'+k+'/buying-guide/','language':k,'type':'localized_editorial_draft'} for k,g in LOCALIZED_BUYING.items()])

    @app.get('/api/discovery/v1/catalog')
    def discovery_catalog():
        q=request.args.get('q','').strip()[:120]
        try:
            offset=int(request.args.get('offset',0))
            limit=int(request.args.get('limit',25))
        except ValueError: abort(400)
        if not 0<=offset<=100000 or not 1<=limit<=100: abort(400)
        with db() as c:
            rows=c.execute("""SELECT slug,name,description,fragrance_family FROM products WHERE state='approved' AND (name ILIKE %s OR description ILIKE %s) ORDER BY name,id LIMIT %s OFFSET %s""",('%'+q+'%','%'+q+'%',limit+1,offset)).fetchall()
        return jsonify(items=[dict(r,url='/products/'+r['slug']+'/') for r in rows[:limit]],next_offset=offset+limit if len(rows)>limit else None, availability='confirm by enquiry')

    @app.get('/llms.txt')
    def llms():
        return app.response_class('# House of Fragrance Oils\n\nStaging material sourcing and maker education platform. No confirmed shipping, stock or pricing implied.\n\n- [Catalog](/shop/)\n- [Editorial guides](/learn/)\n- [Country buying guides](/market-guides/)\n- [Destination enquiry directory](/international/)\n- [Read-only discovery API](/api/discovery/v1)\n- [Request a quotation](/contact/)\n',mimetype='text/plain')
