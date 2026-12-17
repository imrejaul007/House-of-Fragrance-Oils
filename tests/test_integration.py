"""Run ONLY against a disposable staging/test database."""
import os, unittest
import psycopg
from app import app
from manage import migrate

@unittest.skipUnless(os.environ.get("RUN_DB_TESTS")=="1" and os.environ.get("PGDATABASE","").endswith("_test"),"requires disposable PostgreSQL")
class StoreTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        migrate()
        migrate()
        app.config["TESTING"]=True
        cls.client=app.test_client()

    def test_taxonomy_and_health(self):
        with psycopg.connect() as c:
            self.assertEqual(c.execute("select count(*) from departments").fetchone()[0],7)
            self.assertEqual(c.execute("select count(*) from collections").fetchone()[0],62)
        r=self.client.get("/healthz")
        self.assertEqual(r.status_code,200)
        self.assertTrue(r.json["ready"])
        self.assertEqual(r.headers["X-Robots-Tag"],"noindex, nofollow")

    def test_health_detects_disabled_translation_checks(self):
        with psycopg.connect(autocommit=True) as c:
            try:
                c.execute("ALTER TABLE products DISABLE TRIGGER product_translation_source_change")
                response=self.client.get('/healthz')
                self.assertEqual(response.status_code,503)
                self.assertEqual(response.json,{'ready':False})
            finally:
                c.execute("ALTER TABLE products ENABLE TRIGGER product_translation_source_change")
        recovered=self.client.get('/healthz')
        self.assertEqual(recovered.status_code,200)
        self.assertEqual(recovered.headers['Cache-Control'],'no-store')

    def test_routes(self):
        for path in ["/","/shop/","/finder/","/quick-order/","/collections/fragrance-oils/","/collections/fragrance-oils/floral/","/learn/","/learn/fragrance-oil-fundamentals/","/tools/","/tools/batch/","/tools/spray/","/tools/blend/","/tools/cost/","/quality/","/shipping/","/policies/","/rewards/","/wholesale/","/contact/"]:
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code,200)
        self.assertEqual(self.client.get("/cart/").status_code,302)

    def test_draft_excluded(self):
        with psycopg.connect() as c:
            collection=c.execute("select id from collections limit 1").fetchone()[0]
            c.execute("insert into products(slug,name,collection_id,state) values('ci-draft','CI draft',%s,'draft') on conflict(slug) do nothing",(collection,))
        try:
            self.assertEqual(self.client.get("/products/ci-draft/").status_code,404)
            self.assertNotIn("ci-draft",[p["slug"] for p in self.client.get("/api/catalog").json["products"]])
            self.assertNotIn(b"/products/ci-draft/",self.client.get("/shop/?q=CI+draft").data)
            self.assertIn(b"No approved products",self.client.get("/shop/?q=CI+draft").data)
        finally:
            with psycopg.connect() as c:
                c.execute("delete from products where slug='ci-draft'")

    def test_enquiry(self):
        self.assertEqual(self.client.post("/contact/",data={"name":"Test"}).status_code,400)
        self.client.get("/contact/",base_url="https://localhost")
        with self.client.session_transaction() as s:
            token=s["enquiry_tokens"][-1]
        data={"csrf":token,"name":"CI Test","email":"ci@example.invalid","country":"Test","request":"CI fixture"}
        try:
            r=self.client.post("/contact/",data=data,base_url="https://localhost")
            self.assertEqual(r.status_code,303)
            self.assertIn(b"Enquiry recorded",self.client.get(r.location,base_url="https://localhost").data)
            with psycopg.connect() as c:
                self.assertEqual(c.execute("select count(*) from enquiries where email='ci@example.invalid'").fetchone()[0],1)
            self.assertEqual(self.client.post("/contact/",data=data,base_url="https://localhost").status_code,400)
        finally:
            with psycopg.connect() as c:
                c.execute("delete from enquiries where email='ci@example.invalid'")

    def test_two_tabs_preserve_context_and_quantities(self):
        from unittest.mock import patch
        import uuid
        key='enquiry-'+uuid.uuid4().hex
        buyer=app.test_client()
        base='https://localhost'
        with psycopg.connect() as c:
            pid=c.execute("INSERT INTO products(slug,name,collection_id,state,description) VALUES(%s,'Context test',(SELECT id FROM collections LIMIT 1),'approved','Test item') RETURNING id",(key,)).fetchone()[0]
            vid=c.execute("INSERT INTO variants(product_id,sku,pack_label,active) VALUES(%s,%s,'Test pack',true) RETURNING id",(pid,key)).fetchone()[0]
        try:
            with patch.dict(os.environ,AGGREGATE_METRICS='1',ATTRIBUTION='1'),patch('measurement.record') as events:
                with buyer.session_transaction() as s:s['metrics_choice']='yes'
                buyer.get('/market-guides/ae/?utm_source=chatgpt',base_url=base)
                for _ in range(2):
                    result=buyer.get('/contact/?product='+key+'&sku='+key+'&country=ae&lang=ar',base_url=base)
                    self.assertIn(b'United Arab Emirates',result.data)
                with buyer.session_transaction() as s:t1,t2=s['enquiry_tokens']
                payload=dict(name='Test Buyer',country='AE',lang='ar',sku=key,product=key,quantity='3',
                             request='Trial pack',email=key+'@example.invalid',csrf=t1)
                bad=buyer.post('/contact/',base_url=base,data={**payload,'email':'wrong'})
                self.assertEqual(bad.status_code,422)
                self.assertIn(b'Trial pack',bad.data)
                self.assertIn('أدخل عنوان'.encode(),bad.data)
                too_long=buyer.post('/contact/',base_url=base,data={**payload,'request':'x'*4000,'city':'Dubai'})
                self.assertEqual(too_long.status_code,422)
                for token in (t1,t2):
                    r=buyer.post('/contact/',base_url=base,data={**payload,'csrf':token})
                    self.assertEqual(r.status_code,303)
                    for _ in range(2):
                        receipt=buyer.get(r.location,base_url=base)
                        self.assertEqual(receipt.status_code,200)
                        self.assertIn('الرقم المرجعي'.encode(),receipt.data)
                        self.assertIn('تم الاستلام'.encode(),receipt.data)
                with psycopg.connect() as c:
                    self.assertEqual(c.execute("SELECT count(*) FROM enquiries e JOIN enquiry_items i ON i.enquiry_id=e.id WHERE e.product_id=%s AND e.language_code='ar' AND e.channel='assistant' AND e.market='ae' AND i.quantity=3",(pid,)).fetchone()[0],2)
                events.reset_mock()
                self.assertEqual(buyer.post('/basket/request/',base_url=base).status_code,302)
                events.assert_not_called()
                buyer.get('/products/'+key+'/',base_url=base)
                with buyer.session_transaction() as s:
                    s['basket']={str(vid):9999}
                    token=s['ops_csrf']
                for path,args in [('/basket/add/',dict(quantity=2,variant_id=vid)),('/basket/bulk/',dict(lines=key+' | 2'))]:
                    self.assertEqual(buyer.post(path,base_url=base,data={**args,'csrf':token}).status_code,400)
                    with buyer.session_transaction() as s:self.assertEqual(s['basket'][str(vid)],9999)
        finally:
            with psycopg.connect() as c:
                c.execute('DELETE FROM enquiries WHERE product_id=%s',(pid,))
                c.execute('DELETE FROM variants WHERE product_id=%s',(pid,))
                c.execute('DELETE FROM products WHERE id=%s',(pid,))
