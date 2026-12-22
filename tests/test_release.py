import json,os,unittest,uuid
from datetime import date
from unittest.mock import patch
from xml.etree import ElementTree
import psycopg
from app import app
import answers, release, sitemap
from manage import migrate

def approval(value):
    return dict(reviewer='CI fixture',date=date.today().isoformat(),sha256=release.digest(value))

class Policy(unittest.TestCase):
    def test_fail_closed(self):
        with patch.dict(os.environ,PUBLIC_SITE='1',PUBLIC_ORIGIN=''):
            with self.assertRaises(RuntimeError):release.validate()
        with patch.dict(os.environ,PUBLIC_SITE='1',PUBLIC_ORIGIN='https://localhost'):
            with self.assertRaises(RuntimeError):release.validate()
            self.assertEqual(app.test_client().get('/learn/blending-fragrance-oils/').status_code,404)
            self.assertEqual(answers.guides(),[])
            with patch.dict(release.MANIFEST['reviews'],{'/samples/':approval(release.COPY['/samples/'])}):
                self.assertEqual(len(answers.guides('samples')),1)
                self.assertEqual(app.test_client().get('/samples/').status_code,200)
                with patch.dict(release.COPY['/samples/'],title='Modified'):
                    self.assertFalse(release.available('/samples/'))

    def test_inventory(self):
        from review_inventory import inventory
        rows=list(inventory())
        self.assertEqual(len(rows),1+len(release.COPY)+len(release.COLLECTIONS))
        self.assertEqual(rows[0][3],release.digest(release.SELLER))

    def test_review_record_types(self):
        with patch.dict(release.SELLER,{k:'reviewed' for k in release.SELLER_FIELDS}):
            self.assertEqual(release.seller_issues(),['email'])
            with patch.dict(release.SELLER,email='test@example.invalid',terms=None,name=False):
                self.assertEqual(release.seller_issues(),['name','terms'])
        with patch.dict(release.MANIFEST['reviews'],{'/samples/':dict(reviewer=None)}):
            self.assertIsNone(release.review('/samples/'))

    def test_alternates_and_product_identity(self):
        from verify_public import language_issues,product_issues
        en,fr='https://localhost/products/oil/','https://localhost/l/fr/products/oil/'
        refs=[('en',en),('fr',fr)]
        groups={en:('en',refs),fr:('fr',list(reversed(refs)))}
        self.assertFalse(list(language_issues(groups)))
        self.assertTrue(list(language_issues({en:groups[en]})))
        self.assertTrue(list(language_issues({**groups,fr:('fr',[('fr',fr)])})))
        valid={'@type':'Product','url':fr,'@id':en+'#product','name':'Test','description':'Example'}
        self.assertFalse(list(product_issues(fr,[valid],'https://localhost')))
        self.assertTrue(list(product_issues(fr,[dict(valid,url=en)],'https://localhost')))

    def test_contact_languages(self):
        from enquiries import LABELS
        from localization import LOCALES
        from html import unescape
        self.assertEqual(set(LABELS),set(LOCALES)|{'en'})
        client=app.test_client()
        for lang,labels in LABELS.items():
            self.assertEqual(set(labels),set(LABELS['en']))
            data=unescape(client.get('/contact/?lang='+lang+'&quantity=7').get_data(as_text=True))
            self.assertIn(labels['heading'],data)
            self.assertIn(labels['send'],data)
            self.assertIn('value="7"',data)
            if lang=='ar':self.assertIn('dir="rtl"',data)

    def test_discovery(self):
        for term,path in [('samples','/samples/'),('bulk','/wholesale/'),('UAE','/market-guides/ae/'),('Dubai','/market-guides/ae/')]:
            self.assertIn(path,[r['url'] for r in answers.guides(term)[:3]])
        self.assertTrue(all(x['language']=='ar' for x in answers.guides(language='ar')))
        self.assertEqual(len(list(sitemap.pieces({'products':50001}))),6)
        self.assertEqual(app.test_client().get('/international/AE/').status_code,308)
        self.assertEqual(app.test_client().get('/shop/?offset=-5').status_code,400)
        self.assertEqual(app.test_client().get('/shop/?offset=0').status_code,308)

@unittest.skipUnless(os.getenv('RUN_DB_TESTS')=='1' and os.getenv('PGDATABASE','').endswith('_test'),'isolated database')
class Pilot(unittest.TestCase):
    @classmethod
    def setUpClass(cls):migrate()

    def test_import_rollback(self):
        from manage import import_catalog,import_variants
        from tempfile import TemporaryDirectory
        from pathlib import Path
        key='batch-'+uuid.uuid4().hex
        with TemporaryDirectory() as directory:
            path=Path(directory)/'records.csv'
            header='slug,name,department,collection\n'
            row=f'{key},Batch fixture,fragrance-oils,woody\n'
            path.write_text(header+row+row)
            with self.assertRaisesRegex(ValueError,'Duplicate product slug'):import_catalog(path)
            path.write_text(header+row)
            import_catalog(path)
            row=f'{key},{key},100g,10,1000,USD\n'
            path.write_text('product_slug,sku,pack_label,available_qty,price_minor,currency\n'+row+row)
            with self.assertRaisesRegex(ValueError,'Duplicate SKU'):import_variants(path)
            with psycopg.connect() as c:
                self.assertIsNone(c.execute("SELECT id FROM variants WHERE sku=%s",(key,)).fetchone())
                c.execute("DELETE FROM products WHERE slug=%s AND state='draft'",(key,))

    def test_public_routes(self):
        key='pilot-'+uuid.uuid4().hex
        with psycopg.connect() as c:
            co=c.execute("SELECT id FROM collections WHERE slug='woody'").fetchone()[0]
            pid=c.execute("INSERT INTO products(slug,name,description,collection_id,state) VALUES(%s,'Pilot scent','Pilot description',%s,'approved') RETURNING id",(key,co)).fetchone()[0]
            c.execute("INSERT INTO product_collections SELECT %s,id FROM collections WHERE slug='floral'",(pid,))
            c.execute("INSERT INTO variants(product_id,sku,pack_label,active) VALUES(%s,%s,'test pack',true)",(pid,key.upper()))
        client=app.test_client()
        with patch.dict(os.environ,PUBLIC_SITE='1',PUBLIC_ORIGIN='https://localhost'):
            self.assertIn(b'Allow: /',client.get('/robots.txt').data)
            url='/products/'+key+'/'
            a=client.get(url+'?utm_source=fixture')
            self.assertEqual(a.status_code,200)
            self.assertNotIn('X-Robots-Tag',a.headers)
            self.assertIn(('rel="canonical" href="https://localhost'+url+'"').encode(),a.data)
            self.assertIn(b'application/ld+json',a.data)
            self.assertIn(b'noindex',client.get('/international/ae/').data)
            self.assertIn(b'noindex',client.get('/finder/').data)
            self.assertIn(b'noindex',client.get('/shop/?q=flower').data)
            self.assertEqual(client.get('/shop/?offset=999900').status_code,404)
            self.assertEqual(client.get('/api/discovery/v1/product?sku='+key.upper()).json['slug'],key)
            self.assertEqual(client.get('/api/catalog?q='+key.upper()).json['products'][0]['slug'],key)
            index=ElementTree.fromstring(client.get('/sitemap.xml').data)
            self.assertTrue(index.tag.endswith('sitemapindex'))
            paths=set()
            for child in index:
                part=client.get(child[0].text)
                self.assertEqual(part.status_code,200)
                paths.update(x[0].text for x in ElementTree.fromstring(part.data))
            for target in (url,'/collections/fragrance-oils/','/collections/fragrance-oils/floral/','/collections/fragrance-oils/all-fragrance-oils/'):
                self.assertIn(release.absolute(target),paths)
            for path in ('/learn/','/market-guides/'):
                self.assertNotIn(release.absolute(path),paths)
                self.assertIn(b'noindex',client.get(path).data)
            self.assertNotIn(release.absolute('/projects/candles/'),paths)
            self.assertNotIn(release.absolute('/projects/'),paths)
            self.assertEqual(client.get('/projects/candles/').status_code,404)
            self.assertIn(key.upper().encode(),client.get('/compare/?p='+key).data)
            self.assertNotIn(release.absolute('/samples/'),paths)
            with psycopg.connect() as c:c.execute("UPDATE products SET description='' WHERE id=%s",(pid,))
            self.assertEqual(client.get(url).status_code,404)
            self.assertEqual(client.get('/api/discovery/v1/product?sku='+key.upper()).status_code,404)
        with psycopg.connect() as c:
            c.execute('DELETE FROM variants WHERE product_id=%s',(pid,))
            c.execute('DELETE FROM product_collections WHERE product_id=%s',(pid,))
            c.execute('DELETE FROM products WHERE id=%s',(pid,))

    def test_release_sitemap_pages(self):
        from verify_public import verify
        seller={k:'CI placeholder' for k in release.SELLER}
        seller['email']='seller@example.invalid'
        approved={p:approval(v) for p,v in release.COPY.items()}
        approved['seller']=approval(seller)
        with patch.dict(os.environ,PUBLIC_SITE='1',PUBLIC_ORIGIN='https://localhost'), \
                patch.dict(release.SELLER,seller),patch.dict(release.MANIFEST['reviews'],approved):
            result=verify(app.test_client(use_cookies=False))
            self.assertFalse(result['failures'],result['failures'][:10])
            self.assertGreater(result['pages'],len(release.COPY))
            print('Public fixture sitemap pages checked:',result['pages'])

    def test_market_publication(self):
        client=app.test_client()
        def profile():
            return json.loads(client.post('/api/mcp',json={'jsonrpc':'2.0','id':1,'method':'tools/call',
                'params':{'name':'country_enquiry','arguments':{'code':'NZ'}}}).json['result']['content'][0]['text'])
        with patch.dict(os.environ,PUBLIC_SITE='1',PUBLIC_ORIGIN='https://localhost'):
            with psycopg.connect() as c:
                c.execute("INSERT INTO market_profiles(country_code,country_name,currency,sourcing_summary) VALUES('NZ','New Zealand','NZD','CI market evidence')")
            try:
                self.assertIsNone(profile()['market'])
                self.assertEqual(client.get('/markets/nz/').status_code,404)
                with psycopg.connect() as c:c.execute("UPDATE market_profiles SET approved_at=now() WHERE country_code='NZ'")
                item=profile()
                self.assertFalse(item['shipping_confirmed'])
                self.assertEqual(item['market']['sourcing'],'CI market evidence')
                self.assertIn(b'CI market evidence',client.get(item['market']['url']).data)
                self.assertIn(b'/markets/nz/',client.get('/international/nz/').data)
                self.assertIn(b'/markets/nz/',client.get('/api/discovery/v1/countries').data)
            finally:
                with psycopg.connect() as c:c.execute("DELETE FROM market_profiles WHERE country_code='NZ'")

    def test_full_route_inventory(self):
        from global_discovery import countries
        from localization import LOCALES
        paths={'/','/shop/','/finder/','/services/','/contact/','/quick-order/','/markets/','/knowledge/',
               '/languages/','/international/','/learn/','/tools/','/market-guides/','/tools/ifra-check/','/tools/wick-selector/'}
        from projects import PROJECTS
        paths.update(['/projects/','/terms/','/privacy/','/returns/','/accessibility/','/cookies/','/compare/'])
        paths.update('/projects/'+k+'/' for k in PROJECTS)
        paths.update(release.COPY)
        paths.update(release.COLLECTIONS)
        paths.update('/international/'+c['code']+'/' for c in countries())
        paths.update('/l/'+k+'/shop/' for k in LOCALES)
        self.assertGreaterEqual(len(paths),441)
        client=app.test_client()
        with patch.dict(os.environ,PUBLIC_ORIGIN='https://localhost',PUBLIC_SITE='0'):
            for path in sorted(paths):
                with self.subTest(path=path):
                    r=client.get(path,base_url='https://localhost')
                    self.assertEqual(r.status_code,200)
                    self.assertEqual(r.headers.get('X-Robots-Tag'),'noindex, nofollow')
                    self.assertEqual(r.data.count(b'<h1'),1)
                    self.assertEqual(r.data.count(b'rel="canonical"'),1)
                    self.assertIn(('rel="canonical" href="https://localhost'+path+'"').encode(),r.data)
                    self.assertRegex(r.get_data(as_text=True),r'<meta name="description" content="[^"]+">')
        print('Verified route inventory:',len(paths))

    def test_sitemap_with_50001_products(self):
        class Row:
            def __init__(self,rows):self.rows=rows
            def __iter__(self):return iter(self.rows)
            def fetchone(self):return self.rows[0]
        class Fixture:
            def execute(self,sql,args=()):
                if 'count(*) AS n FROM (' in sql:return Row([{'n':50001 if 'FROM products p' in sql else 0}])
                if 'ORDER BY path' in sql:
                    size,offset=args
                    return Row([{'path':'/products/p'+str(i)+'/'} for i in range(offset,min(offset+size,50001))])
                return Row([])
        with patch.dict(os.environ,PUBLIC_SITE='1',PUBLIC_ORIGIN='https://localhost'):
            index=ElementTree.fromstring(sitemap.generate(Fixture()).data)
            self.assertEqual(len(index),7)
            urls=set()
            for part in range(1,7):
                xml=sitemap.generate(Fixture(),'products',part).data
                self.assertLess(len(xml),50*1024*1024)
                root=ElementTree.fromstring(xml)
                self.assertLessEqual(len(root),10000)
                urls.update(x[0].text for x in root)
            self.assertEqual(len(urls),50001)

    def test_agents_and_reviewed_content(self):
        client=app.test_client()
        def rpc(method,params):
            return client.post('/api/mcp',json={'jsonrpc':'2.0','id':1,'method':method,'params':params}).json['result']
        with patch.dict(os.environ,PUBLIC_SITE='1',PUBLIC_ORIGIN='https://localhost'):
            for version in ('2025-03-26','2025-06-18','2025-11-25'):
                self.assertEqual(rpc('initialize',{'protocolVersion':version})['protocolVersion'],version)
            for name,args in [('lookup_product',{'sku':'nonexistent-test'}),('search_catalog',{'query':'test','limit':2}),
                              ('list_departments',{}),('country_enquiry',{'code':'AE'}),('search_guides',{'query':'samples'})]:
                result=rpc('tools/call',dict(name=name,arguments=args))
                self.assertNotIn('editorial_draft',result['content'][0]['text'])
            self.assertNotIn(b'/samples/',client.get('/api/discovery/v1/guides').data)
            with patch.dict(release.MANIFEST['reviews'],{'/samples/':approval(release.COPY['/samples/'])}):
                self.assertIn(b'/samples/',client.get('/api/discovery/v1/guides').data)
                self.assertIn('/samples/',rpc('tools/call',dict(name='search_guides',arguments={'query':'samples'}))['content'][0]['text'])
                self.assertIn(b'https://localhost/samples/',client.get('/sitemaps/pages-1.xml').data)
                self.assertNotIn(b'noindex',client.get('/samples/').data)
