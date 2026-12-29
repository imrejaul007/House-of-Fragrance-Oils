"""Import safety and publication checks using only disposable assets."""
import hashlib
import json
from unittest.mock import patch
from xml.etree import ElementTree as ET
import os
import tempfile
import unittest
import uuid
from pathlib import Path
from PIL import Image
import psycopg

from app import app
import catalog_batch as batch
from manage import migrate


class AssetTests(unittest.TestCase):
    def test_gallery_release_check(self):
        from verify_public import gallery_issues,Page
        base='https://localhost'
        url=base+'/products/fixture/'
        src=base+'/media/4.jpg'
        doc=Page()
        doc.schemas=[{'@type':'Product','image':[src]}]
        self.assertTrue(list(gallery_issues(url,doc,[src],base)))
        doc.feed('<meta property="og:image" content="'+src+'"><meta property="og:image:alt" content="Pack">')
        self.assertTrue(list(gallery_issues(url,doc,[],base)))
        self.assertFalse(list(gallery_issues(url,doc,[src],base)))
        self.assertFalse(list(gallery_issues(base+'/l/fr/products/fixture/',doc,[],base)))

    def test_relative_files_and_integrity(self):
        with tempfile.TemporaryDirectory() as root:
            folder=Path(root)/'assets'
            batch.templates(folder)
            outside=Path(root)/'outside.pdf'
            outside.write_bytes(b'%PDF-1.4 fixture')
            (folder/'link.pdf').symlink_to(outside)
            for path in ('../outside.pdf',str(outside),'link.pdf'):
                with self.assertRaises(ValueError):
                    batch.local_file(folder,path)
            (folder/'one.pdf').write_bytes(outside.read_bytes())
            with self.assertRaisesRegex(ValueError,'SHA-256'):
                batch.asset(folder,{'filename':'one.pdf','sha256':'wrong'},False)
            (folder/'products.csv').write_text('keep this file')
            batch.templates(folder)
            self.assertEqual((folder/'products.csv').read_text(),'keep this file')


@unittest.skipUnless(os.getenv('RUN_DB_TESTS')=='1' and os.getenv('PGDATABASE','').endswith('_test'),'isolated database')
class CatalogueBatch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        migrate()

    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        batch.templates(self.root)
        self.slug='batch-'+uuid.uuid4().hex[:14]
        self.sku=self.slug.upper()
        self.write('products',self.slug+',Fixture material,fragrance-oils,woody,Test description,Woody,AE,,,')
        self.pack=f'{self.slug},{self.sku},100 ml,1234,AED,8,'
        self.write('variants',self.pack)
        self.write('collections',self.slug+',fragrance-oils,floral')
        Image.new('RGBA',(48,48),(1,2,3,200)).save(self.root/'photo.png')
        self.write('images',self.slug+',photo.png,Fixture pack,2,')
        data=b'%PDF-1.4 fixture'
        (self.root/'file.pdf').write_bytes(data)
        self.write('documents',self.slug+',file.pdf,SPEC,R1,Test issuer,2025-01-01,2035-01-01,'+hashlib.sha256(data).hexdigest())

    def write(self,name,line):
        path=self.root/(name+'.csv')
        path.write_text(path.read_text().splitlines()[0]+'\n'+line+'\n')

    def state(self):
        with psycopg.connect() as c:
            return c.execute("""SELECT p.state,v.active,v.available_qty,i.approved_at,d.verified_at,i.sort_order,
                (SELECT count(*) FROM image_sizes WHERE image_id=i.id),
                (SELECT count(*) FROM product_collections WHERE product_id=p.id)
                FROM products p LEFT JOIN variants v ON p.id=v.product_id
                LEFT JOIN product_images i ON p.id=i.product_id
                LEFT JOIN documents d ON p.id=d.product_id WHERE p.slug=%s""",(self.slug,)).fetchall()

    def test_translations_require_separate_review(self):
        entry=f'{self.slug},fr,Essai,Description originale'
        self.write('translations',entry+'\n'+entry)
        self.assertFalse(batch.run(self.root,True)['applied'])
        self.assertEqual(self.state(),[])
        self.write('translations',entry.replace(',fr,',',xx,'))
        self.assertTrue(batch.run(self.root)['errors'])
        self.write('translations',entry)
        self.assertEqual(batch.run(self.root)['counts']['translations']['new'],1)
        self.assertTrue(batch.run(self.root,True)['applied'])
        with psycopg.connect() as c:
            pid=c.execute("SELECT id FROM products WHERE slug=%s",(self.slug,)).fetchone()[0]
            self.assertIsNone(c.execute("SELECT approved_at FROM product_translations WHERE product_id=%s",(pid,)).fetchone()[0])
            c.execute("UPDATE product_translations SET approved_at=now(),reviewer='fixture' WHERE product_id=%s",(pid,))
        self.assertEqual(batch.run(self.root,True)['counts']['translations']['unchanged'],1)
        self.write('translations',entry+' updated')
        self.assertFalse(batch.run(self.root,True)['applied'])
        with psycopg.connect() as c:
            c.execute("UPDATE products SET name=name WHERE id=%s",(pid,))
            self.assertIsNotNone(c.execute("SELECT approved_at FROM product_translations WHERE product_id=%s",(pid,)).fetchone()[0])
            c.execute("UPDATE products SET description='Updated source' WHERE id=%s",(pid,))
            self.assertEqual(c.execute("SELECT name,approved_at,reviewer FROM product_translations WHERE product_id=%s",
                                       (pid,)).fetchone(),('Essai',None,None))

    def test_preview_apply_and_repeat(self):
        report=batch.run(self.root)
        self.assertFalse(report['applied'])
        self.assertEqual(report['errors'],[])
        self.assertEqual(self.state(),[])
        self.assertEqual(sum(x['new'] for x in report['counts'].values()),5)
        saved=batch.run(self.root,True)
        self.assertTrue(saved['applied'],saved['errors'])
        again=batch.run(self.root,True)
        self.assertEqual(sum(x['unchanged'] for x in again['counts'].values()),5)
        self.assertEqual(self.state(),[('draft',False,8,None,None,2,4,1)])
        self.assertEqual(app.test_client().get('/products/'+self.slug+'/').status_code,404)
        self.write('variants',self.pack.replace(',8',',77'))
        conflict=batch.run(self.root,True)
        self.assertFalse(conflict['applied'])
        self.assertEqual(conflict['errors'][0]['file'],'variants.csv')
        self.assertEqual(self.state()[0][2],8)

    def test_unpriced_pack_and_pending_specification(self):
        self.write('products',self.slug+',Fixture material,fragrance-oils,woody,Test description,Woody,AE,Top note,Middle note,Base note')
        self.write('variants',f'{self.slug},{self.sku},100 ml,,,0,91.125')
        self.write('specifications',f'{self.slug},Fixture measured property,CI recorded value,SPEC,R9')
        self.assertTrue(batch.run(self.root)['errors'])
        self.assertFalse(batch.run(self.root,True)['applied'])
        self.assertEqual(self.state(),[])
        self.write('specifications',f'{self.slug},Fixture measured property,CI recorded value,SPEC,R1')
        preview=batch.run(self.root)
        self.assertFalse(preview['applied'])
        self.assertEqual(preview['errors'],[])
        self.assertEqual(preview['counts']['specifications']['new'],1)
        self.assertTrue(batch.run(self.root,True)['applied'])
        self.assertEqual(batch.run(self.root,True)['counts']['specifications']['unchanged'],1)
        with psycopg.connect() as c:
            p=c.execute("""SELECT id,notes_top,notes_middle,notes_base FROM products WHERE slug=%s""",(self.slug,)).fetchone()
            self.assertEqual(p[1:],('Top note','Middle note','Base note'))
            v=c.execute("SELECT price_minor,currency,weight_g,active FROM variants WHERE sku=%s",(self.sku,)).fetchone()
            from decimal import Decimal
            self.assertEqual(v,(None,None,Decimal('91.125'),False))
            self.assertEqual(c.execute("SELECT label,approved_at FROM product_specs WHERE product_id=%s",(p[0],)).fetchone(),
                             ('Fixture measured property',None))
            c.execute("UPDATE documents SET verified_at=now() WHERE product_id=%s",(p[0],))
            c.execute("UPDATE products SET state='approved' WHERE id=%s",(p[0],))
            c.execute("UPDATE variants SET active=true WHERE product_id=%s",(p[0],))
        try:
            client=app.test_client()
            self.assertNotIn(b'Fixture measured property',client.get('/products/'+self.slug+'/').data)
            self.assertEqual(client.get('/api/discovery/v1/product?sku='+self.sku).json['specifications'],[])
        finally:
            with psycopg.connect() as c:c.execute("UPDATE products SET state='draft' WHERE id=%s",(p[0],))
        self.write('variants',f'{self.slug},{self.sku},100 ml,1234,,0,91.125')
        self.assertTrue(batch.run(self.root)['errors'])

    def test_reject_zero_and_unknown_currency_without_creating_packs(self):
        for price, currency in (("0","AED"), ("1200","ZZZ")):
            self.write("variants",f"{self.slug},{self.sku},100 ml,{price},{currency},7,")
            self.assertFalse(batch.run(self.root,True)["applied"])
            self.assertEqual(self.state(),[])

    def test_recorded_weight_validation(self):
        for value in ('0','-10','NaN','1e3','1.2345','100000001'):
            self.write('variants',f'{self.slug},{self.sku},100 ml,1234,AED,8,{value}')
            self.assertTrue(batch.run(self.root)['errors'],value)
        self.assertEqual(self.state(),[])

    def test_photo_visibility_and_withdrawal(self):
        self.assertTrue(batch.run(self.root,True)['applied'])
        with psycopg.connect() as c:
            pid=c.execute("UPDATE products SET state='approved' WHERE slug=%s RETURNING id",(self.slug,)).fetchone()[0]
            c.execute('UPDATE variants SET active=true WHERE product_id=%s',(pid,))
            iid=c.execute('SELECT id FROM product_images WHERE product_id=%s',(pid,)).fetchone()[0]
        client=app.test_client()
        origin='https://localhost'
        photo=origin+f'/media/{iid}.jpg'
        url=origin+'/products/'+self.slug+'/'
        with patch.dict(os.environ,PUBLIC_SITE='1',PUBLIC_ORIGIN=origin):
            for visible in (False,True,False):
                with psycopg.connect() as c:
                    c.execute("UPDATE product_images SET approved_at=CASE WHEN %s THEN now() ELSE NULL END WHERE id=%s",(visible,iid))
                page=client.get(url)
                self.assertEqual(page.status_code,200)
                self.assertEqual(b'property="og:image"' in page.data,visible)
                self.assertEqual(photo.encode() in page.data,visible)
                self.assertEqual(client.get(photo).status_code,200 if visible else 404)
                self.assertEqual(b'alt="Fixture pack"' in client.get('/shop/?q='+self.slug).data,visible)
                images=client.get('/api/discovery/v1/product?sku='+self.sku).json['images']
                self.assertEqual(images,[{'alt':'Fixture pack','url':photo}] if visible else [])
                results=client.get('/api/discovery/v1/catalog?q='+self.sku).json['items']
                self.assertEqual(results[0].get('image'),images[0] if visible else None)
                rpc=client.post('/api/mcp',json={'jsonrpc':'2.0','id':1,'method':'tools/call',
                    'params':{'name':'lookup_product','arguments':{'sku':self.sku}}})
                self.assertEqual(json.loads(rpc.json['result']['content'][0]['text'])['images'],images)
                xml=ET.fromstring(client.get('/sitemaps/products-1.xml').data)
                node=next(entry for entry in xml if entry[0].text==url)
                links=node.findall('{http://www.google.com/schemas/sitemap-image/1.1}image/{*}loc')
                self.assertEqual([x.text for x in links],[photo] if visible else [])
        with psycopg.connect() as c:c.execute("UPDATE products SET state='draft' WHERE id=%s",(pid,))

    def test_late_failure_rolls_back_all_files(self):
        (self.root/'file.pdf').write_bytes(b'changed contents')
        report=batch.run(self.root,True)
        self.assertFalse(report['applied'])
        self.assertEqual(report['errors'][0]['file'],'documents.csv')
        self.assertEqual(report['errors'][0]['line'],2)
        self.assertEqual(self.state(),[])

    def test_invalid_rows_are_reported_together(self):
        self.write('variants',self.pack+'\n'+self.pack)
        self.write('collections',self.slug+',fragrance-oils,woody')
        self.write('images',self.slug+',../file.png,Invalid image,0,')
        report=batch.run(self.root,True)
        self.assertEqual([(e['file'],e['line']) for e in report['errors']],
                         [('variants.csv',3),('collections.csv',2),('images.csv',2)])
        self.assertEqual(self.state(),[])
