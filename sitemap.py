"""Bounded sitemap pages. Count groups first and fetch only the requested slice."""
from xml.etree.ElementTree import Element, SubElement, tostring, register_namespace
from flask import abort, Response
import release
from taxonomy import GROUPS, slug

IMAGE_NS='http://www.google.com/schemas/sitemap-image/1.1'
register_namespace('image',IMAGE_NS)
LIMIT=10000
MAX_BYTES=50*1024*1024

def xml(paths,index=False):
    doc=Element('sitemapindex' if index else 'urlset',xmlns='http://www.sitemaps.org/schemas/sitemap/0.9')
    for i,path in enumerate(paths):
        if i>=50000:raise ValueError('Sitemap overflow')
        entry=SubElement(doc,'sitemap' if index else 'url')
        href,photos=path if isinstance(path,tuple) else (path,())
        SubElement(entry,'loc').text=release.absolute(href)
        for iid in photos:
            image=SubElement(entry,'{'+IMAGE_NS+'}image')
            SubElement(image,'{'+IMAGE_NS+'}loc').text=release.absolute('/media/'+str(iid)+'.jpg')
    body=tostring(doc,encoding='utf-8',xml_declaration=True)
    if len(body)>MAX_BYTES:raise ValueError('Sitemap byte limit')
    response=Response(body,mimetype='application/xml')
    response.set_etag(__import__('hashlib').sha256(body).hexdigest())
    response.headers['Cache-Control']='public, max-age=60, must-revalidate'
    return response

def pieces(counts):
    for name,n in counts.items():
        for part in range((n+LIMIT-1)//LIMIT):
            yield '/sitemaps/'+name+'-'+str(part+1)+'.xml'

def fixed(c):
    from projects import PROJECTS
    paths=['/','/international/','/tools/','/tools/ifra-check/','/tools/wick-selector/',
           '/languages/','/services/','/contact/','/projects/','/returns/','/terms/','/privacy/','/accessibility/']
    paths.extend('/projects/'+key+'/' for key in PROJECTS)
    reviewed=[p for p in release.COPY if release.review(p)]
    paths.extend(reviewed)
    for hub in ('/learn/','/market-guides/'):
        if any(p.startswith(hub) for p in reviewed):paths.append(hub)
    if any(p.startswith(('/learn/','/market-guides/')) for p in reviewed):paths.append('/research/')
    from catalog import CURRENT
    if list(c.execute('SELECT 1 FROM documents x JOIN products p ON p.id=x.product_id WHERE '+release.product_condition()+' AND '+CURRENT+' LIMIT 1')):
        paths.append('/documents/')
    active=set()
    for row in c.execute("""SELECT DISTINCT d.slug AS department, co.slug AS collection
            FROM collections co JOIN departments d ON d.id=co.department_id
            JOIN (SELECT id AS product_id,collection_id FROM products UNION ALL
                  SELECT product_id,collection_id FROM product_collections) m ON m.collection_id=co.id
            JOIN products p ON p.id=m.product_id WHERE """+release.product_condition()):
        root='/collections/'+row['department']+'/'
        if root+row['collection']+'/' not in release.COLLECTIONS:continue
        active.add(root)
        active.add(root+row['collection']+'/')
        if row['department']=='fragrance-oils':active.add(root+'all-fragrance-oils/')
    paths.extend(sorted(active))
    return paths

def generate(c,name=None,number=None):
    if not release.origin():abort(404)
    from localization import LOCALES
    pages=fixed(c)
    where=release.product_condition()
    queries={
      'products':("SELECT p.id,'/products/'||p.slug||'/' AS path FROM products p WHERE "+where,()),
      'articles':("SELECT '/knowledge/'||language_code||'/'||slug||'/' AS path FROM articles WHERE approved_at IS NOT NULL",()),
      'markets':("SELECT '/markets/'||lower(country_code)||'/' AS path FROM market_profiles WHERE approved_at IS NOT NULL",()),
      'studies':("SELECT '/research/studies/'||slug||'/' AS path FROM research_studies WHERE status='published'",())}
    trans=" FROM product_translations t JOIN products p ON p.id=t.product_id WHERE t.approved_at IS NOT NULL AND "+where
    counts={}
    for key,(query,args) in queries.items():
        counts[key]=c.execute('SELECT count(*) AS n FROM ('+query+') entries',args).fetchone()['n']
    for group,path in [('products','/shop/'),('articles','/knowledge/'),('markets','/markets/'),('studies','/research/studies/')]:
        if counts[group]:pages.append(path)
    for r in c.execute('SELECT t.locale,count(*) AS n'+trans+' GROUP BY t.locale ORDER BY t.locale'):
        locale=r['locale']
        if locale not in LOCALES:continue
        pages.append('/l/'+locale+'/shop/')
        key='products-'+locale
        counts[key]=r['n']
        queries[key]=("SELECT '/l/'||t.locale||'/products/'||p.slug||'/' AS path"+trans+" AND t.locale=%s",(locale,))
    counts['pages']=len(pages)
    def chunk(key,idx):
        if key=='pages':return pages
        query,args=queries[key]
        if key=='products':
            # Fetch the first eight approved images for each canonical page in this part.
            # Bound the XML size even for long host names and extensive galleries.
            rows=c.execute("""SELECT selected.path,ARRAY(
                SELECT i.id FROM product_images i WHERE i.product_id=selected.id
                AND i.approved_at IS NOT NULL AND trim(i.alt_text)<>'' ORDER BY i.sort_order,i.id LIMIT 8
                ) AS photos FROM ("""+query+""" ORDER BY path LIMIT %s OFFSET %s) selected
                ORDER BY selected.path""",(*args,LIMIT,idx*LIMIT))
            return [(r['path'],r.get('photos',())) for r in rows]
        return [r['path'] for r in c.execute(query+' ORDER BY path LIMIT %s OFFSET %s',(*args,LIMIT,idx*LIMIT))]
    if name is not None:
        if number<1 or (number-1)*LIMIT>=counts.get(name,0):abort(404)
        return xml(chunk(name,number-1))
    if release.live() or sum(counts.values())>LIMIT:return xml(pieces(counts),True)
    return xml(p for key in counts for p in chunk(key,0))
