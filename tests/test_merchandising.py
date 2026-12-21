"""Card rendering, verified merchandising, and exact pack identity regressions."""
import os
import unittest
import uuid
from app import app
import catalog


class ProductCard(unittest.TestCase):
    def test_selected_pack_stock_and_reference_price(self):
        item=dict(slug="example",name="Example",description="Fixture",dept="fragrance-oils",
                  pack="100 ml",pack_sku="SKU-100",pack_id=123,pack_has_stock=False,has_stock=True,
                  pack_count=2,pack_price_minor=1234,pack_currency="USD")
        with app.app_context():
            template=app.jinja_env.from_string("{% from 'partials/product_card.html' import product_card %}{{product_card(p,token)}}")
            html=template.render(p=item,token="fixture-token")
            self.assertIn("Confirm this pack's availability",html)
            self.assertNotIn("Recorded stock",html)
            self.assertIn('name="variant_id" value="123"',html)
            self.assertIn('name="quantity" value="1"',html)
            self.assertIn('name="csrf" value="fixture-token"',html)
            self.assertIn("2 pack options",html)
            self.assertIn("Category illustration",html)
            self.assertIn("SKU-100",html)
            self.assertNotIn("card-quote-form",template.render(p=item,token=None))


@unittest.skipUnless(os.getenv("RUN_DB_TESTS")=="1" and
    os.getenv("PGDATABASE","").endswith("_test"),"disposable database only")
class PopularMaterials(unittest.TestCase):
    def test_sales_evidence_threshold_and_exclusions(self):
        from manage import migrate
        from database import db
        migrate()
        prefix="merch-"+uuid.uuid4().hex
        with db() as c:
            try:
                customer=c.execute("INSERT INTO customers(email,name) VALUES(%s,'Fixture') RETURNING id",
                                   (prefix+"@example.invalid",)).fetchone()["id"]
                staff=c.execute("INSERT INTO staff(email,password_hash) VALUES(%s,'fixture') RETURNING id",
                                (prefix+"-staff@example.invalid",)).fetchone()["id"]
                variants={}
                for label,stage in (("a","approved"),("b","approved"),("refund","approved"),
                                    ("sandbox","approved"),("draft","draft"),("old","approved"),("paid","approved")):
                    slug=prefix+"-"+label
                    pid=c.execute("""INSERT INTO products(slug,name,description,state,collection_id)
                        VALUES(%s,%s,'CI fixture',%s,(SELECT id FROM collections WHERE slug='floral' LIMIT 1))
                        RETURNING id""",(slug,slug,stage)).fetchone()["id"]
                    variants[label]=c.execute("""INSERT INTO variants(product_id,sku,pack_label,active)
                        VALUES(%s,%s,'100 ml',true) RETURNING id""",(pid,slug)).fetchone()["id"]
                def order(label,n):
                    oid=uuid.uuid4()
                    c.execute("""INSERT INTO orders(id,customer_id,currency,status,payment_reference)
                        VALUES(%s,%s,'USD',%s,%s)""",(oid,customer,"paid" if label=="paid" else "fulfilled",str(oid)))
                    c.execute("""INSERT INTO order_items(order_id,variant_id,sku_snapshot,unit_price_minor,quantity)
                        VALUES(%s,%s,%s,100,1)""",(oid,variants[label],prefix+"-"+label))
                    c.execute("""INSERT INTO shipment_records(order_id,carrier,tracking_number,service,dispatch_date,staff_id)
                        VALUES(%s,'Fixture',%s,'Fixture',current_date-%s,%s)""",
                        (oid,str(oid),100 if label=="old" else 0,staff))
                    if label=="refund" and n==2:
                        c.execute("""INSERT INTO refund_records(order_id,amount_minor,reference,reason,staff_id)
                            VALUES(%s,100,%s,'Fixture',%s)""",(oid,str(oid),staff))
                    if label=="sandbox" and n==2:
                        c.execute("""INSERT INTO sandbox_checkouts(order_id,attempt_key,amount_minor,currency,status)
                            VALUES(%s,%s,100,'USD','paid_test')""",(oid,uuid.uuid4()))
                for n in range(4):order("a",n)
                for label in ("b","refund","sandbox","draft","old","paid"):
                    for n in range(3):order(label,n)
                rows=catalog.popular_cards(c)
                ours=[r for r in rows if r["slug"].startswith(prefix)]
                self.assertEqual([r["slug"] for r in ours],[prefix+"-a",prefix+"-b"])
                self.assertTrue(all(r["pack_id"] for r in ours))
                self.assertTrue(all("fulfilled_orders" not in r for r in ours))
            finally:
                c.rollback()
