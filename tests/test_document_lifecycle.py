"""Supersession must be an explicit, audited same-scope staff decision."""
import os
import unittest
import uuid

from app import app
from database import db
from document_center import search
from manage import migrate


@unittest.skipUnless(os.getenv('RUN_DB_TESTS')=='1' and os.getenv('PGDATABASE','').endswith('_test'),'disposable database only')
class DocumentLifecycle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        migrate()

    def setUp(self):
        self.client=app.test_client()
        self.key='doclife-'+uuid.uuid4().hex
        with db() as c:
            self.staff=c.execute("INSERT INTO staff(email,password_hash) VALUES(%s,'fixture') RETURNING id",
                (self.key+'@example.invalid',)).fetchone()['id']
            self.products=[c.execute("""INSERT INTO products(slug,name,description,state,collection_id)
                VALUES(%s,%s,'Fixture','approved',(SELECT id FROM collections WHERE slug='floral' LIMIT 1)) RETURNING id""",
                (self.key+str(j),self.key+str(j))).fetchone()['id'] for j in range(2)]
            self.variants=[c.execute("""INSERT INTO variants(product_id,sku,pack_label,active)
                VALUES(%s,%s,'100 ml',true) RETURNING id""",(pid,self.key+'-sku-'+str(i))).fetchone()['id']
                for i,pid in enumerate(self.products)]
            self.docs=[]
            for product,kind,issuer,rev,valid,reviewed in [
                (0,'SPEC','Fixture issuer','old',True,True),(0,'SPEC','Fixture issuer','new',True,True),
                (0,'SPEC','Other issuer','other',True,True),(1,'SPEC','Fixture issuer','cross',True,True),
                (0,'SDS','Fixture issuer','sds',True,True),(0,'SPEC','Fixture issuer','expired',False,True),
                (0,'SPEC','Fixture issuer','pending',True,False),(0,'COA','Fixture issuer','lot1',True,True),
                (0,'COA','Fixture issuer','lot2',True,True)]:
                self.docs.append(c.execute("""INSERT INTO documents(product_id,kind,issuer,revision,storage_key,sha256,
                    content,verified_at,reviewed_by,expires_on)
                    VALUES(%s,%s,%s,%s,%s,%s,%s,CASE WHEN %s THEN now() ELSE NULL END,
                    CASE WHEN %s THEN %s ELSE NULL END,current_date+%s) RETURNING id""",
                    (self.products[product],kind,issuer,rev,self.key+rev+'.pdf','a'*64,b'%PDF-1.4 fixture',reviewed,reviewed,
                     self.staff,30 if valid else -1)).fetchone()['id'])
            self.claim=c.execute("""INSERT INTO product_specs(product_id,label,value,document_id,approved_at,reviewed_by)
                VALUES(%s,'Fixture claim','Fixture value',%s,now(),%s) RETURNING id""",
                (self.products[0],self.docs[0],self.staff)).fetchone()['id']
        with self.client.session_transaction() as s:s.update(staff=self.staff,ops_csrf='fixture-token')

    def tearDown(self):
        with db() as c:
            c.execute("DELETE FROM document_supersessions WHERE old_document_id=ANY(%s)",(self.docs,))
            c.execute("DELETE FROM product_specs WHERE id=%s",(self.claim,))
            c.execute("DELETE FROM documents WHERE id=ANY(%s)",(self.docs,))
            c.execute("DELETE FROM inventory_movements WHERE variant_id=ANY(%s)",(self.variants,))
            c.execute("DELETE FROM variants WHERE id=ANY(%s)",(self.variants,))
            c.execute("DELETE FROM product_collections WHERE product_id=ANY(%s)",(self.products,))
            c.execute("DELETE FROM products WHERE id=ANY(%s)",(self.products,))
            c.execute("DELETE FROM audit_events WHERE staff_id=%s",(self.staff,))
            c.execute("DELETE FROM staff WHERE id=%s",(self.staff,))

    def version(self,did):
        with db() as c:return c.execute("SELECT xmin::text AS version FROM documents WHERE id=%s",(did,)).fetchone()['version']

    def post(self,old,new,**changes):
        data=dict(csrf='fixture-token',old_version=self.version(old),replacement_version=self.version(new),
            replacement_id=new,confirm='yes',reason='Reviewed both CI fixture revisions')
        return self.client.post(f'/staff/document/{old}/replacement/',data=dict(data,**changes))

    def test_explicit_replacement_hides_old_and_preserves_claim_identity(self):
        old,new=self.docs[:2]
        page=self.client.get(f'/staff/document/{old}/replacement/')
        self.assertEqual(page.status_code,200)
        self.assertIn(b'1 approved claims',page.data)
        self.assertEqual(page.data.count(b'name="replacement_id"'),1)
        self.assertEqual(self.client.get(f'/documents/{old}/').status_code,200)
        self.assertIn(b'Fixture claim',self.client.get('/products/'+self.key+'0/').data)
        self.assertEqual(self.post(old,new).status_code,303)
        self.assertEqual(self.client.get(f'/documents/{old}/').status_code,404)
        self.assertEqual(self.client.get(f'/documents/{new}/').status_code,200)
        self.assertNotIn(b'Fixture claim',self.client.get('/products/'+self.key+'0/').data)
        with db() as c:
            event=c.execute("SELECT * FROM document_supersessions WHERE old_document_id=%s",(old,)).fetchone()
            self.assertEqual(event['replacement_document_id'],new)
            self.assertEqual(event['previous_reviewed_by'],self.staff)
            self.assertTrue(event['previous_verified_at'])
            claim=c.execute("SELECT document_id,approved_at FROM product_specs WHERE id=%s",(self.claim,)).fetchone()
            self.assertEqual(claim['document_id'],old)
            self.assertTrue(claim['approved_at'])
            self.assertFalse(search(c,self.key+'0','SPEC',issuer='Fixture issuer',revision='old'))
            self.assertEqual([r['id'] for r in search(c,self.key+'0','SPEC',issuer='fixture ISSUER',revision='NEW')],[new])
        self.assertIn(b'Superseded',self.client.get(f'/staff/document/{old}/replacement/').data)
        self.assertIn(b'Superseded',self.client.get('/staff/catalog/?section=documents&validity=superseded&q='+self.key).data)
        self.assertEqual(self.client.post(f'/staff/document/{old}/verify/',data=dict(csrf='fixture-token',confirm='yes')).status_code,409)
        import psycopg
        with self.assertRaises(psycopg.errors.CheckViolation):
            with db() as c:c.execute("UPDATE documents SET verified_at=now() WHERE id=%s",(old,))
        self.assertEqual(self.post(old,new).status_code,409)

    def test_wrong_scope_pending_expired_same_and_stale_choices_do_not_replace(self):
        old,new=self.docs[:2]
        for target in self.docs[2:7]:
            self.assertEqual(self.post(old,target).status_code,409)
        self.assertEqual(self.post(old,new,old_version='stale').status_code,409)
        self.assertEqual(self.post(old,new,csrf='wrong').status_code,400)
        self.assertEqual(self.post(old,old).status_code,400)
        self.assertEqual(self.post(self.docs[7],self.docs[8]).status_code,409)
        with db() as c:self.assertIsNone(c.execute("SELECT 1 FROM document_supersessions WHERE old_document_id=ANY(%s)",(self.docs,)).fetchone())
        self.assertEqual(self.client.get(f'/documents/{old}/').status_code,200)
        with self.client.session_transaction() as s:s.clear()
        self.assertEqual(self.client.get(f'/staff/document/{old}/replacement/').status_code,302)
        self.assertEqual(self.client.post(f'/staff/document/{old}/replacement/',data={}).status_code,302)

    def test_document_exact_filters_and_api_mcp_consistency(self):
        import json
        args=dict(query=self.key+'0',kind='SPEC',issuer='Fixture issuer',revision='new')
        api=self.client.get('/api/discovery/v1/documents',query_string=args)
        self.assertEqual(api.status_code,200)
        self.assertEqual([x['revision'] for x in api.json['items']],['new'])
        mcp=self.client.post('/api/mcp',json=dict(jsonrpc='2.0',id=1,method='tools/call',
            params=dict(name='search_documents',arguments=args)))
        self.assertEqual(json.loads(mcp.json['result']['content'][0]['text']),api.json)
        page=self.client.get('/documents/',query_string=dict(q=args['query'],kind='SPEC',issuer='Fixture issuer',revision='new'))
        self.assertEqual(page.status_code,200)
        self.assertIn(b'Revision new',page.data)
        self.assertNotIn(b'Revision old',page.data)
        self.assertIn('noindex',page.headers['X-Robots-Tag'])
        self.assertEqual(self.client.get('/documents/?issuer='+'x'*121).status_code,400)
        self.assertEqual(self.client.get('/api/discovery/v1/documents?revision='+'x'*121).status_code,400)
