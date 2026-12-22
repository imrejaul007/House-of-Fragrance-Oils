"""Selective repeat quotations use owned fulfilled snapshots and atomic basket edits."""
import os
import unittest
import uuid

from app import app
from database import db
from manage import migrate


@unittest.skipUnless(os.getenv('RUN_DB_TESTS')=='1' and os.getenv('PGDATABASE','').endswith('_test'),'disposable database only')
class RepeatOrderSelection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        migrate()

    def setUp(self):
        self.client=app.test_client()
        self.key='repeat-'+uuid.uuid4().hex
        with db() as c:
            self.users=[c.execute("""INSERT INTO customers(email,name,verified_at)
                VALUES(%s,'Repeat fixture',now()) RETURNING id,auth_version""",
                (self.key+str(j)+'@example.invalid',)).fetchone() for j in range(2)]
            self.products=[];self.variants=[]
            for j in range(4):
                pid=c.execute("""INSERT INTO products(slug,name,description,state,collection_id)
                    VALUES(%s,%s,'CI fixture','approved',(SELECT id FROM collections WHERE slug='floral' LIMIT 1))
                    RETURNING id""",(self.key+str(j),self.key+str(j))).fetchone()['id']
                self.products.append(pid)
                self.variants.append(c.execute("""INSERT INTO variants(product_id,sku,pack_label,active,available_qty)
                    VALUES(%s,%s,'100 ml',true,%s) RETURNING id""",
                    (pid,self.key+'-sku-'+str(j),0 if j==1 else 4)).fetchone()['id'])
            self.orders=[uuid.uuid4() for _ in range(3)]
            for index,(oid,user,state) in enumerate(zip(self.orders,[self.users[0],self.users[1],self.users[0]],
                                                       ['fulfilled','fulfilled','draft'])):
                c.execute("""INSERT INTO orders(id,customer_id,currency,status,payment_reference)
                    VALUES(%s,%s,'USD',%s,%s)""",(oid,user['id'],state,str(oid)))
            self.items=[]
            for j in range(4):
                self.items.append(c.execute("""INSERT INTO order_items(order_id,variant_id,sku_snapshot,name_snapshot,
                    pack_snapshot,unit_price_minor,quantity) VALUES(%s,%s,%s,%s,%s,100,%s) RETURNING id""",
                    (self.orders[0],self.variants[j],self.key+'-sku-'+str(j),None if j==3 else self.key+str(j),
                     'Different historical pack' if j==2 else '100 ml',j+2)).fetchone()['id'])
            self.foreign_item=c.execute("""INSERT INTO order_items(order_id,variant_id,sku_snapshot,name_snapshot,
                pack_snapshot,unit_price_minor,quantity) VALUES(%s,%s,%s,%s,'100 ml',100,2) RETURNING id""",
                (self.orders[1],self.variants[0],self.key+'-sku-0',self.key+'0')).fetchone()['id']
        self.sign_in(self.users[0])
        self.path=f'/account/order/{self.orders[0]}/reorder-selection/'

    def sign_in(self,user):
        with self.client.session_transaction() as s:
            s.clear();s.update(customer=user['id'],auth_version=user['auth_version'],ops_csrf='review-token')

    def tearDown(self):
        with db() as c:
            c.execute("DELETE FROM order_items WHERE order_id=ANY(%s)",(self.orders,))
            c.execute("DELETE FROM orders WHERE id=ANY(%s)",(self.orders,))
            c.execute("DELETE FROM inventory_movements WHERE variant_id=ANY(%s)",(self.variants,))
            c.execute("DELETE FROM variants WHERE id=ANY(%s)",(self.variants,))
            c.execute("DELETE FROM product_collections WHERE product_id=ANY(%s)",(self.products,))
            c.execute("DELETE FROM products WHERE id=ANY(%s)",(self.products,))
            c.execute("DELETE FROM customers WHERE id=ANY(%s)",([u['id'] for u in self.users],))

    def post(self,ids,quantity,csrf='review-token'):
        return self.client.post(self.path,data=dict(csrf=csrf,item_id=list(map(str,ids)),quantity=quantity))

    def basket(self):
        with self.client.session_transaction() as s:return dict(s.get('basket',{}))

    def test_owned_fulfilled_review_and_selected_quantities(self):
        result=self.client.get(self.path)
        self.assertEqual(result.status_code,200)
        self.assertIn('no-store',result.headers['Cache-Control'])
        self.assertIn(b'Original pack unavailable or its identity has changed',result.data)
        self.assertIn(b'Historical material name unavailable',result.data)
        self.assertIn(b'Confirm availability',result.data)
        self.assertEqual(result.data.count(b'name="item_id"'),2)
        with self.client.session_transaction() as s:s['basket']={str(self.variants[0]):3}
        self.assertIn(b'In quote basket: 3',self.client.get(self.path).data)
        result=self.post(self.items[:2],['0','5'])
        self.assertEqual(result.status_code,303)
        self.assertEqual(result.location,'/basket/')
        self.assertEqual(self.basket(),{str(self.variants[0]):3,str(self.variants[1]):5})
        with db() as c:
            rows=c.execute("SELECT quantity FROM order_items WHERE order_id=%s ORDER BY id",(self.orders[0],)).fetchall()
            self.assertEqual([r['quantity'] for r in rows],[2,3,4,5])
            stock=c.execute("SELECT available_qty FROM variants WHERE id=ANY(%s) ORDER BY id",(self.variants,)).fetchall()
            self.assertEqual([r['available_qty'] for r in stock],[4,0,4,4])

    def test_rejected_lines_do_not_change_existing_basket(self):
        with self.client.session_transaction() as s:s['basket']={str(self.variants[0]):9999}
        before=self.basket()
        for ids,qty,code in [
            (self.items[:2],['','0'],422),
            (self.items[:2],['2','1'],400),
            ([self.items[0],self.items[0]],['1','1'],400),
            ([self.items[0],self.foreign_item],['1','1'],409),
            ([self.items[0],self.items[2]],['1','1'],409),
            ([self.items[0],self.items[3]],['1','1'],409),
            (self.items[:2],['1','-1'],400),
            (self.items[:2],['1','10001'],400),
            (self.items[:2],['1'],400)]:
            with self.subTest(ids=ids,qty=qty):
                self.assertEqual(self.post(ids,qty).status_code,code)
                self.assertEqual(self.basket(),before)
        self.assertEqual(self.post(self.items[:2],['0','1'],csrf='wrong').status_code,400)
        self.assertEqual(self.basket(),before)
        with db() as c:c.execute("UPDATE variants SET pack_label='New pack' WHERE id=%s",(self.variants[1],))
        self.assertEqual(self.post(self.items[:2],['1','1']).status_code,409)
        self.assertEqual(self.basket(),before)

    def test_private_owner_and_state_boundary(self):
        draft=f'/account/order/{self.orders[2]}/reorder-selection/'
        self.assertEqual(self.client.get(draft).status_code,404)
        self.assertEqual(self.client.post(draft,data=dict(csrf='review-token',item_id=self.items[0],quantity='2')).status_code,404)
        self.sign_in(self.users[1])
        self.assertEqual(self.client.get(self.path).status_code,404)
        self.assertEqual(self.post(self.items[:2],['1','1']).status_code,404)
        self.assertEqual(self.basket(),{})
        with self.client.session_transaction() as s:s.clear()
        self.assertEqual(self.client.get(self.path).status_code,302)
