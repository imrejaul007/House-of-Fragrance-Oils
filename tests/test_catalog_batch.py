"""Import safety and publication checks using only disposable assets."""
import hashlib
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
        self.write('products',self.slug+',Fixture material,fragrance-oils,woody,Test description,Woody,AE')
        self.pack=f'{self.slug},{self.sku},100 ml,1234,AED,8'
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
