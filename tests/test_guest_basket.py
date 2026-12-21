"""Private downloads and reviewed multi-line guest requests."""
import csv
import io
import os
import re
import unittest
import uuid
from app import app
from database import db
from localization import LOCALES
from manage import migrate
from basket_support import LABELS, spreadsheet_value, reference_estimate


class BasketLabels(unittest.TestCase):
    def test_reference_estimate_never_mixes_or_invents_prices(self):
        rows=[dict(currency='USD',price_minor=1234,quantity=2),dict(currency='USD',price_minor=300,quantity=3)]
        self.assertEqual(reference_estimate(rows),dict(currency='USD',total_minor=3368))
        self.assertIsNone(reference_estimate(rows+[dict(currency='AED',price_minor=1,quantity=1)]))
        self.assertIsNone(reference_estimate(rows+[dict(currency='USD',price_minor=None,quantity=1)]))
        self.assertIsNone(reference_estimate([]))

    def test_languages_and_spreadsheet_text(self):
        self.assertEqual(set(LABELS),{'en',*LOCALES})
        for labels in LABELS.values():
            self.assertEqual(labels.keys(),LABELS['en'].keys())
            self.assertTrue(all(labels.values()))
        for text in (' =1+1','@sku','+12','-1','\ncode','\tcode','＝2'):
            self.assertEqual(spreadsheet_value(text),"'"+text)
        self.assertEqual(spreadsheet_value('A-123'),'A-123')


@unittest.skipUnless(os.getenv('RUN_DB_TESTS')=='1' and os.getenv('PGDATABASE','').endswith('_test'),'disposable database')
class GuestBasket(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        migrate()

    def setUp(self):
        self.key=uuid.uuid4().hex
        self.email=self.key+'@example.invalid'
        self.client=app.test_client()
        with db() as c:
            self.pid=c.execute("""INSERT INTO products(slug,name,collection_id,state,description)
                VALUES (%s,'=1+1',(SELECT id FROM collections WHERE slug='floral' LIMIT 1),
                'approved','Testing') RETURNING id""",(self.key,)).fetchone()['id']
            self.ids=[c.execute("""INSERT INTO variants(product_id,sku,pack_label,available_qty,active)
                     VALUES(%s,%s,%s,3,true) RETURNING id""",(self.pid,self.key+str(i),str(i)+'00 ml')).fetchone()['id']
                      for i in (1,2)]
            c.execute("""INSERT INTO product_translations(product_id,locale,name,description,approved_at)
                       VALUES (%s,'ar','ورد تجريبي','اختبار',now()),(%s,'fr','Unpublished','test',null)""",
                      (self.pid,self.pid))
        with self.client.session_transaction() as sess:
            sess['basket']={str(vid):n for n,vid in enumerate(self.ids,1)}
            sess['ops_csrf']='guest-fixture'

    def tearDown(self):
        with db() as c:
            c.execute('DELETE FROM enquiries WHERE email=%s',(self.email,))
            c.execute("DELETE FROM inventory_movements WHERE variant_id=ANY(%s)",(self.ids,))
            for table in ('product_translations','variants','product_collections'):
                c.execute(f'DELETE FROM {table} WHERE product_id=%s',(self.pid,))
            c.execute('DELETE FROM products WHERE id=%s',(self.pid,))

    def form(self):
        response=self.client.get('/contact/?basket=1&lang=ar')
        self.assertEqual(response.status_code,200)
        html=response.get_data(as_text=True)
        self.assertIn('ورد تجريبي',html)
        self.assertNotIn('name="sku"',html)
        for i in (1,2):self.assertIn(self.key+str(i),html)
        attrs=dict(re.findall(r'name="(csrf|snapshot)" value="([^"]+)"',html))
        return dict(attrs,lang='ar',name='Fixture',email=self.email,country='AE',request='Please quote')

    def test_reference_estimate_opt_in(self):
        from unittest.mock import patch
        with db() as c:c.execute("UPDATE variants SET price_minor=1234,currency='USD' WHERE id=ANY(%s)",(self.ids,))
        for enabled in ('0','1'):
            with patch.dict(os.environ,SHOW_REFERENCE_PRICES=enabled):
                response=self.client.get('/basket/')
                self.assertEqual(response.status_code,200)
                self.assertEqual(b'Reference merchandise estimate' in response.data,enabled=='1')
                self.assertEqual(b'USD 37.02' in response.data,enabled=='1')
        with patch.dict(os.environ,SHOW_REFERENCE_PRICES='1'):
            with db() as c:c.execute("UPDATE variants SET currency='AED' WHERE id=%s",(self.ids[1],))
            self.assertIn(b'Reference estimate unavailable',self.client.get('/basket/').data)
            self.assertNotIn(b'Reference merchandise estimate',self.client.get('/basket/?lang=ar').data)

    def test_localized_and_export(self):
        for lang in LABELS:
            page=self.client.get('/basket/?lang='+lang)
            self.assertEqual(page.status_code,200)
            self.assertIn(LABELS[lang]['title'],page.get_data(as_text=True))
            self.assertNotIn(b'built-in method',page.data)
            if lang!='en':self.assertIn(LABELS[lang]['update'],page.get_data(as_text=True))
            self.assertIn('noindex',page.headers['X-Robots-Tag'])
            self.assertIn('no-store',page.headers['Cache-Control'])
        self.assertNotIn(b'Unpublished',self.client.get('/basket/?lang=fr').data)
        self.assertIn(b'dir="rtl"',self.client.get('/basket/?lang=ar').data)
        response=self.client.get('/basket/export.csv')
        self.assertIn('no-store',response.headers['Cache-Control'])
        self.assertIn('attachment',response.headers['Content-Disposition'])
        rows=list(csv.DictReader(io.StringIO(response.data.decode('utf-8-sig'))))
        self.assertEqual([r['quantity'] for r in rows],['1','2'])
        self.assertEqual(rows[0]['name'],"'=1+1")
        result=self.client.get('/basket/export.json?lang=ar').json
        self.assertFalse(result['stock_reserved'])
        self.assertEqual(result['items'][0]['name'],'ورد تجريبي')
        self.assertEqual(set(result['items'][0]),{'name','sku','quantity','pack_label','slug'})
        self.assertEqual(app.test_client().get('/basket/export.csv').status_code,409)
        for route in ('add','update','remove'):
            res=self.client.post('/basket/'+route+'/',data=dict(lang='ar',variant_id=self.ids[0],
                                 quantity=1,csrf='guest-fixture'))
            self.assertEqual(res.location,'/basket/?lang=ar')

    def test_guest_retry_and_ownership(self):
        data=self.form()
        self.assertEqual(self.client.post('/contact/',data=dict(data,email='bad')).status_code,422)
        self.assertEqual(app.test_client().post('/contact/',data=data).status_code,400)
        with self.client.session_transaction() as s:before=dict(s)
        for attempt in range(2):
            if attempt:
                with self.client.session_transaction() as s:s.update(before)
            result=self.client.post('/contact/',data=data)
            self.assertEqual(result.status_code,303)
            self.assertIn(b'dir="rtl"',self.client.get(result.location).data)
            with self.client.session_transaction() as s:
                self.assertNotIn('basket',s)
                self.assertNotIn('customer',s)
                self.assertEqual(s['enquiry_lang'],'ar')
        with db() as c:
            rows=c.execute('SELECT id,language_code FROM enquiries WHERE email=%s',(self.email,)).fetchall()
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]['language_code'],'ar')
            items=c.execute("""SELECT i.variant_id,i.quantity,v.available_qty FROM enquiry_items i
                             JOIN variants v ON v.id=i.variant_id WHERE enquiry_id=%s ORDER BY i.variant_id""",
                           (rows[0]['id'],)).fetchall()
            self.assertEqual([(r['variant_id'],r['quantity'],r['available_qty']) for r in items],
                             [(self.ids[0],1,3),(self.ids[1],2,3)])

    def test_changed_selection_is_rejected(self):
        data=self.form()
        for changes in ({'snapshot':'x'},{'lang':'fr'},{'snapshot':'é'}):
            self.assertEqual(self.client.post('/contact/',data=dict(data,**changes)).status_code,409)
        self.assertEqual(self.client.post('/contact/',data=dict(data,sku='other')).status_code,400)
        self.client.post('/basket/update/',data=dict(variant_id=self.ids[0],quantity=2,csrf='guest-fixture'))
        self.assertEqual(self.client.post('/contact/',data=data).status_code,409)
        fresh=self.form()
        with db() as c:c.execute('UPDATE variants SET active=false WHERE id=%s',(self.ids[1],))
        self.assertEqual(self.client.post('/contact/',data=fresh).status_code,409)
        self.assertEqual(self.client.get('/basket/export.json').status_code,409)
        with db() as c:self.assertFalse(c.execute('SELECT id FROM enquiries WHERE email=%s',(self.email,)).fetchone())
