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
            self.assertNotIn(release.absolute('/samples/'),paths)
            with psycopg.connect() as c:c.execute("UPDATE products SET description='' WHERE id=%s",(pid,))
            self.assertEqual(client.get(url).status_code,404)
            self.assertEqual(client.get('/api/discovery/v1/product?sku='+key.upper()).status_code,404)
        with psycopg.connect() as c:
            c.execute('DELETE FROM variants WHERE product_id=%s',(pid,))
            c.execute('DELETE FROM product_collections WHERE product_id=%s',(pid,))
            c.execute('DELETE FROM products WHERE id=%s',(pid,))
