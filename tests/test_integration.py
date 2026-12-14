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
            token=s["csrf"]
        data={"csrf":token,"name":"CI Test","email":"ci@example.invalid","country":"Test","request":"CI fixture"}
        try:
            r=self.client.post("/contact/",data=data,base_url="https://localhost")
            self.assertEqual(r.status_code,200)
            self.assertIn(b"Enquiry recorded",r.data)
            with psycopg.connect() as c:
                self.assertEqual(c.execute("select count(*) from enquiries where email='ci@example.invalid'").fetchone()[0],1)
            self.assertEqual(self.client.post("/contact/",data=data,base_url="https://localhost").status_code,400)
        finally:
            with psycopg.connect() as c:
                c.execute("delete from enquiries where email='ci@example.invalid'")
