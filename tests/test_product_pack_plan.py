"""Product page multi-pack quote selection; no live ordering or inventory mutation."""
import os
import unittest
import uuid
from unittest.mock import patch
from html.parser import HTMLParser

from app import app
from basket_support import current_pack, pack_signature
from product_buying import DEPARTMENTS, FRAGRANCE_APPLICATIONS, questions
from taxonomy import GROUPS, slug


class BuyingQuestions(unittest.TestCase):
    def test_all_departments_and_application_prompts(self):
        self.assertEqual(set(DEPARTMENTS),{slug(d) for d in GROUPS})
        for dept,collections in GROUPS.items():
            for name in collections:
                prompts=questions(slug(dept),slug(name))
                self.assertGreaterEqual(len(prompts),3)
                self.assertTrue(all(p.endswith('?') for p in prompts))
        self.assertTrue(set(FRAGRANCE_APPLICATIONS)<=set(map(slug,GROUPS['Fragrance oils'])))
        self.assertEqual(questions('unknown','unknown'),())

    def test_pack_identity_covers_displayed_identity_not_price_or_stock(self):
        row=dict(id=10,product_id=3,slug='fixture',name='Material',sku='P001',
                 pack_label='100 ml',weight_g=95,price_minor=1200,currency='USD',available_qty=3)
        with app.app_context():
            proof=pack_signature(row,'browser-token')
            self.assertTrue(current_pack(row,'browser-token',proof))
            self.assertFalse(current_pack(row,'other-browser',proof))
            for key,value in [('id',11),('product_id',4),('slug','changed'),('name','Changed'),
                              ('sku','P002'),('pack_label','200 ml'),('weight_g',96)]:
                self.assertFalse(current_pack(dict(row,**{key:value}),'browser-token',proof))
            self.assertTrue(current_pack(dict(row,price_minor=9,currency='AED',available_qty=0),'browser-token',proof))
            for bad in ('é'*64,'a'*63,'X'*100,''):
                self.assertFalse(current_pack(row,'browser-token',bad))


class PlanForm(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.forms=[];self.form=None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs=dict(attrs)
        if tag=='form' and attrs.get('action') in ('/basket/product-packs/','/basket/add/'):
            self.form=dict(action=attrs['action'],inputs={})
        elif tag=='input' and self.form is not None and attrs.get('name'):
            self.form['inputs'].setdefault(attrs['name'],[]).append(attrs.get('value',''))

    def handle_endtag(self, tag):
        if tag=='form' and self.form is not None:
            self.forms.append(self.form);self.form=None


@unittest.skipUnless(os.getenv('RUN_DB_TESTS')=='1' and os.getenv('PGDATABASE','').endswith('_test'),'disposable database only')
class ProductPackPlan(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from manage import migrate
        migrate()

    def setUp(self):
        from database import db
        self.key='packplan-'+uuid.uuid4().hex
        self.client=app.test_client()
        with db() as c:
            self.products=[];self.ids=[]
            for suffix,n in [('',3),('-other',1)]:
                pid=c.execute("""INSERT INTO products(slug,name,description,state,collection_id)
                    VALUES(%s,'Plan fixture','CI only','approved',(SELECT id FROM collections WHERE slug='candle-and-wax-melt-oils' LIMIT 1)) RETURNING id""",
                    (self.key+suffix,)).fetchone()['id']
                self.products.append(pid)
                for j in range(n):
                    self.ids.append(c.execute("""INSERT INTO variants(product_id,sku,pack_label,weight_g,active,available_qty,price_minor,currency)
                        VALUES(%s,%s,%s,%s,true,%s,1234,'USD') RETURNING id""",
                        (pid,self.key+suffix+'-'+str(j),str(100+j*100)+' g',100+j*100,0 if j==1 else 3)).fetchone()['id'])

    def tearDown(self):
        from database import db
        with db() as c:
            c.execute("DELETE FROM inventory_movements WHERE variant_id=ANY(%s)",(self.ids,))
            c.execute("DELETE FROM variants WHERE id=ANY(%s)",(self.ids,))
            c.execute("DELETE FROM product_collections WHERE product_id=ANY(%s)",(self.products,))
            c.execute("DELETE FROM products WHERE id=ANY(%s)",(self.products,))

    def forms(self):
        response=self.client.get('/products/'+self.key+'/')
        self.assertEqual(response.status_code,200)
        self.assertIn('no-store',response.headers['Cache-Control'])
        self.assertIn(b'Which wax systems and test conditions',response.data)
        self.assertIn(b'No verified specifications published',response.data)
        self.assertIn(b'not confirmed specifications',response.data)
        forms=PlanForm(response.get_data(as_text=True)).forms
        plan=next(f['inputs'] for f in forms if f['action']=='/basket/product-packs/')
        singles=[f['inputs'] for f in forms if f['action']=='/basket/add/' and 'pack_identity' in f['inputs']]
        self.assertEqual(plan['variant_id'],[str(n) for n in self.ids[:3]])
        self.assertEqual(len(singles),3)
        return plan,singles

    def state(self):
        with self.client.session_transaction() as s:return dict(s.get('basket',{}))

    def test_native_multi_pack_and_no_inventory_changes(self):
        from database import db
        data,_=self.forms()
        for bad in (['','',''],['0','0','0']):
            self.assertEqual(self.client.post('/basket/product-packs/',data=dict(data,quantity=bad)).status_code,422)
        self.assertEqual(self.state(),{})
        res=self.client.post('/basket/product-packs/',data=dict(data,quantity=['2','5','']))
        self.assertEqual(res.status_code,303)
        self.assertEqual(res.location,'/basket/')
        self.assertEqual(self.state(),{str(self.ids[0]):2,str(self.ids[1]):5})
        with db() as c:
            qty=c.execute('SELECT available_qty FROM variants WHERE id=ANY(%s) ORDER BY id',(self.ids,)).fetchall()
            self.assertEqual([r['available_qty'] for r in qty],[3,0,3,3])
        self.assertIn(b'Availability requires confirmation',self.client.get('/basket/').data)

    def test_stale_cross_product_tampered_or_excess_requests_are_atomic(self):
        from database import db
        data,singles=self.forms()
        with self.client.session_transaction() as s:s['basket']={str(self.ids[0]):9999}
        before=self.state()
        cases=[
            (dict(data,quantity=['2','1','0']),400),
            (dict(data,quantity=['-1','2','0']),400),
            (dict(data,quantity=['1','1e2','0']),400),
            (dict(data,quantity=['1','10001','0']),400),
            (dict(data,quantity=['1','1']),400),
            (dict(data,quantity=['1','1','0'],variant_id=[str(self.ids[0])]*3),400),
            (dict(data,quantity=['1','1','0'],variant_id=[str(self.ids[0]),str(self.ids[3]),str(self.ids[2])]),409),
            (dict(data,quantity=['1','1','0'],pack_identity=['X'*64,*data['pack_identity'][1:]]),409),
            (dict(data,quantity=['0','1','0'],csrf='wrong'),400),
        ]
        for payload,status in cases:
            with self.subTest(status=status,payload=payload):
                self.assertEqual(self.client.post('/basket/product-packs/',data=payload).status_code,status)
                self.assertEqual(self.state(),before)
        with db() as c:
            c.execute("UPDATE variants SET pack_label='Changed pack' WHERE id=%s",(self.ids[1],))
        self.assertEqual(self.client.post('/basket/product-packs/',data=dict(data,quantity=['0','1','1'])).status_code,409)
        self.assertEqual(self.client.post('/basket/add/',data=dict(singles[1],quantity='1')).status_code,409)
        self.assertEqual(self.state(),before)
        fresh,_=self.forms()
        with db() as c:c.execute('UPDATE variants SET active=false WHERE id=%s',(self.ids[2],))
        self.assertEqual(self.client.post('/basket/product-packs/',data=dict(fresh,quantity=['0','1','1'])).status_code,409)
        self.assertEqual(self.state(),before)

    def test_stock_and_price_updates_do_not_create_confirmed_offer(self):
        from database import db
        data,_=self.forms()
        with db() as c:c.execute('UPDATE variants SET price_minor=1500,available_qty=0 WHERE id=%s',(self.ids[0],))
        response=self.client.post('/basket/product-packs/',data=dict(data,quantity=['1','0','0']))
        self.assertEqual(response.status_code,303)
        self.assertEqual(self.state(),{str(self.ids[0]):1})
        with patch.dict(os.environ,SHOW_REFERENCE_PRICES='0'):
            self.assertNotIn(b'USD 15.00',self.client.get('/basket/').data)
