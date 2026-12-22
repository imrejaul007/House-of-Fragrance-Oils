"""Phase two regression cases. Database writes are confined to disposable CI."""
import os
import unittest
import uuid
import pilot


class SampleSelection(unittest.TestCase):
    def test_member_selection(self):
        for group in pilot.groups():
            a,b,other=group['members'][:3]
            brief=pilot.request_brief(group['key'],[b,a])
            self.assertIn(a,brief['request'])
            self.assertIn(b,brief['request'])
            self.assertNotIn(other,brief['request'])
            self.assertLess(len(brief['request']),4000)
            for invalid in ([],[a,a],['absent'],[next(k for k in pilot.OILS if k not in group['members'])]):
                self.assertIsNone(pilot.request_brief(group['key'],invalid))


@unittest.skipUnless(os.environ.get('RUN_DB_TESTS')=='1' and
                     os.environ.get('PGDATABASE','').endswith('_test'),'isolated PostgreSQL only')
class Storefront(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from manage import migrate
        migrate()

    def test_thirty_buying_queries(self):
        from database import db
        import catalog
        key=uuid.uuid4().hex[:12]
        code='SKU-'+key.upper()
        dept='fragrance-oils'
        with db() as c:
            try:
                pid=c.execute("""INSERT INTO products(slug,name,collection_id,state,description,fragrance_family,
                    notes_top,notes_middle,notes_base) VALUES(%s,'Z Rose '||%s,
                    (SELECT id FROM collections WHERE slug='floral' LIMIT 1),'approved','Rich amber',
                    'Floral','Lavender, Bergamot','Jasmine, Vanilla','Sandalwood, Oud') RETURNING id""",
                    (key,key)).fetchone()['id']
                c.execute("""INSERT INTO products(slug,name,collection_id,state,description)
                    SELECT %s,%s,collection_id,'approved','Similar code' FROM products WHERE id=%s""",
                    (key+'-other','A '+code,pid))
                for label,sku,qty,active in [('100 ml',code,0,True),('1 L',code+'-L',8,True),
                                              ('50 ml',code+'-OFF',9,False)]:
                    c.execute("""INSERT INTO variants(product_id,pack_label,sku,available_qty,active)
                        VALUES(%s,%s,%s,%s,%s)""",(pid,label,sku,qty,active))
                doc=c.execute("""INSERT INTO documents(product_id,kind,revision,issuer,storage_key,sha256,content,verified_at)
                    VALUES(%s,'TEST','1','Fixture','fixture.pdf',%s,%s,now()) RETURNING id""",
                    (pid,'e'*64,b'%PDF-1.4 CI only')).fetchone()['id']
                c.execute("""INSERT INTO application_tests(product_id,application,method,result,
                    evidence_document_id,approved_at,outcome,substrate)
                    VALUES (%s,'Candle','Fixture','Observed',%s,now(),'passed','Wax')""",(pid,doc))
                c.execute("""INSERT INTO application_tests(product_id,application,method,result,
                    evidence_document_id,approved_at,outcome,substrate)
                    VALUES (%s,'Soap','Fixture','Observed',%s,now(),'failed','Soap base')""",(pid,doc))
                self.assertTrue(catalog.search(c,key,application=['Candle','Soap'],outcome='failed'))
                self.assertFalse(catalog.search(c,key,application=['Candle','Diffuser'],outcome='failed'))
                self.assertTrue(catalog.search(c,key,document=['SDS','TEST']))
                self.assertFalse(catalog.search(c,key,document=['SDS','COA']))
                cases=[(code,{},True),(code.lower(),{},True),(code+'-L',{},True),
                       (code+'-OFF',{},False)]
                cases.extend((key+' '+term,{},True) for term in (
                    'rose','vanila','oudh','agarwood','lavendar','sandlewood','bergamont','jasmin',
                    'floral','candles','amber rose','lavender vanilla','vanilla sandalwood','oud jasmine'))
                cases.extend((key,kw,True) for kw in (
                    dict(department=dept,collection='floral'),dict(department=dept,collection='all-fragrance-oils'),
                    dict(pack='100ml'),dict(pack='1 l',available=True),dict(document='TEST'),
                    dict(application='Candle',outcome='passed')))
                cases.extend((key,kw,False) for kw in (
                    dict(department=dept,collection='woody'),dict(pack='100 ml',available=True),
                    dict(pack='50 ml'),dict(document='SDS'),dict(application='Candle',outcome='failed')))
                cases.append((key+' %_',{},False))
                self.assertEqual(len(cases),30)
                for query,filters,expected in cases:
                    with self.subTest(query=query,filters=filters):
                        rows=catalog.search(c,query,**filters)
                        slugs=[r['slug'] for r in rows]
                        self.assertEqual(key in slugs[:3],expected)
                        if query.lower().startswith('sku-') and expected:self.assertEqual(slugs[0],key)
                        if not expected:self.assertFalse(rows)
                rows=catalog.search(c,key,pack='100ml')
                catalog.card_facts(c,rows,'100ml')
                self.assertFalse(rows[0]['has_stock'])
                self.assertEqual(rows[0]['pack'],'100 ml')
                self.assertEqual(rows[0]['kinds'],['TEST'])
                self.assertEqual(rows[0]['notes'],['Lavender','Bergamot'])
                self.assertIn('100 ml',catalog.facets(c,dept,'floral')['packs'])
                c.execute('UPDATE documents SET expires_on=current_date-1 WHERE id=%s',(doc,))
                self.assertFalse(catalog.search(c,key,document='TEST'))
                self.assertFalse(catalog.search(c,key+' candles'))
            finally:c.rollback()

    def test_sample_route(self):
        from app import app
        client=app.test_client()
        path='/contact/?trial=candle&choose=1'
        for tail in ('','&member=TRIAL-13','&member=TRIAL-01&member=TRIAL-01'):
            self.assertEqual(client.get(path+tail).status_code,422)
        response=client.get(path+'&member=TRIAL-01&member=TRIAL-02')
        self.assertIn(b'TRIAL-01',response.data)
        self.assertIn(b'TRIAL-02',response.data)
        self.assertNotIn(b'TRIAL-03',response.data)
        self.assertIn(b'paid evaluation samples',client.get('/contact/?purpose=samples').data)
        self.assertIn(b'quote wholesale quantities',client.get('/contact/?purpose=wholesale').data)

    def test_atomic_basket(self):
        from app import app
        from database import db
        client=app.test_client()
        keys=[uuid.uuid4().hex for _ in range(4)]
        ids=[]
        try:
            with db() as c:
                for key in keys:
                    pid=c.execute("""INSERT INTO products(slug,name,collection_id,state,description)
                        VALUES (%s,%s,(SELECT id FROM collections WHERE slug='floral' LIMIT 1),
                        'approved','Testing') RETURNING id""",(key,key)).fetchone()['id']
                    ids.append(str(c.execute("""INSERT INTO variants(product_id,sku,pack_label,active)
                        VALUES(%s,%s,'Sample pack',true) RETURNING id""",(pid,key)).fetchone()['id']))
            path='/basket/compare/'
            self.assertEqual(client.post(path).status_code,400)
            r=client.get('/compare/?p='+'&p='.join(keys))
            self.assertEqual(r.data.count(b'<select name="variant_id">'),4)
            with client.session_transaction() as sess:token=sess['ops_csrf']
            def send(variants,qty):
                return client.post(path,data=dict(csrf=token,product=keys,variant_id=variants,quantity=qty))
            qty=['1','2','3','4']
            self.assertEqual(send([ids[0],'',ids[2],''],qty).status_code,303)
            self.assertEqual(send(ids[::-1],qty).status_code,409)
            self.assertEqual(send(ids,['10000','1','1','1']).status_code,400)
            with db() as c:c.execute('UPDATE variants SET active=false WHERE id=%s',(int(ids[3]),))
            self.assertEqual(send(ids,qty).status_code,409)
            with client.session_transaction() as sess:self.assertEqual(sess['basket'],{ids[0]:1,ids[2]:3})
        finally:
            with db() as c:
                c.execute("DELETE FROM variants WHERE sku=ANY(%s)",(keys,))
                c.execute("DELETE FROM product_collections WHERE product_id IN (SELECT id FROM products WHERE slug=ANY(%s))",(keys,))
                c.execute("DELETE FROM products WHERE slug=ANY(%s)",(keys,))

    def test_scoped_paging_and_card_baseline(self):
        from app import app
        from database import db
        from html import unescape
        from time import perf_counter
        import re
        from urllib.parse import parse_qs, urlsplit
        key='benchmark-'+uuid.uuid4().hex[:10]
        keys=[key+'-'+str(i) for i in range(101)]
        # Real HTTP requests must begin their own read-only snapshot, after fixture commit.
        try:
            with db() as c:
                c.execute("""WITH items AS (
                    INSERT INTO products(slug,name,collection_id,state,description)
                    SELECT k,k,(SELECT id FROM collections WHERE slug='floral' LIMIT 1),'approved','CI benchmark'
                    FROM unnest(%s::text[]) k RETURNING id,slug)
                    INSERT INTO variants(product_id,sku,pack_label,active,available_qty)
                    SELECT id,slug,'100 ml',true,1 FROM items""",(keys,))
            client=app.test_client()
            path='/collections/fragrance-oils/floral/'
            start=perf_counter()
            r=client.get(path+'?q='+key+'&pack=100ml&available=1&sort=new&department=wax')
            self.assertEqual(r.status_code,200)
            self.assertEqual(r.data.count(b'class="shop-product-card"'),100)
            print('CI 100-card response',round((perf_counter()-start)*1000),'ms',len(r.data),'HTML bytes')
            link=unescape(re.search(r'href="([^"]+)">Next results',r.get_data(as_text=True))[1])
            self.assertEqual(urlsplit(link).path,path)
            self.assertEqual(parse_qs(urlsplit(link).query),dict(q=[key],pack=['100ml'],available=['1'],sort=['new'],offset=['100']))
            second=client.get(link)
            self.assertEqual(second.data.count(b'class="shop-product-card"'),1)
            self.assertIn(b'Previous results',second.data)
            self.assertIn(b'noindex',second.data)
        finally:
            with db() as c:
                c.execute("DELETE FROM inventory_movements WHERE variant_id IN (SELECT id FROM variants WHERE sku=ANY(%s))",(keys,))
                c.execute("DELETE FROM variants WHERE sku=ANY(%s)",(keys,))
                c.execute("DELETE FROM products WHERE slug=ANY(%s)",(keys,))
