import os
import uuid
import unittest
from unittest.mock import patch
from urllib.parse import urlencode

import release
import store_search
from app import app


class SearchSuggestionTests(unittest.TestCase):
    def test_query_bounds(self):
        self.assertEqual(store_search.normalize_query("  rose  "), "rose")
        for bad in ("x" * 121, "rose\x00", "rose\n"):
            with self.assertRaises(ValueError):
                store_search.normalize_query(bad)

    def test_static_matches_and_public_review_gate(self):
        with patch.dict(os.environ, PUBLIC_SITE="0"):
            self.assertTrue(any(x["kind"] == "Project"
                                for x in store_search.resource_matches("candle")))
            self.assertLessEqual(len(store_search.resource_matches("candle")), 5)
            self.assertEqual(store_search.resource_matches("candles and wax melts")[0]["url"],
                             "/projects/candles/")
        with patch.dict(os.environ, PUBLIC_SITE="1"), patch.object(release, "review", return_value=None):
            self.assertTrue(all(x["kind"] == "Project"
                                for x in store_search.resource_matches("candle")))

    def test_invalid_and_short_requests_do_not_query_database(self):
        with patch("app.db") as db:
            client = app.test_client()
            for tail in ("", "?q=rose&q=oud", "?q="+"x"*121, "?q=rose%00", "?q=rose&limit=100"):
                self.assertEqual(client.get("/api/storefront/suggestions"+tail).status_code, 400)
            r = client.get("/api/storefront/suggestions?q=r")
            self.assertEqual(r.json, {"items": []})
            self.assertIn("no-store", r.headers["Cache-Control"])
            self.assertIn("noindex", r.headers["X-Robots-Tag"])
            db.assert_not_called()


@unittest.skipUnless(os.getenv("RUN_DB_TESTS")=="1" and
    os.getenv("PGDATABASE","").endswith("_test"), "disposable database only")
class SearchSuggestionDatabase(unittest.TestCase):
    def test_exact_sku_and_visibility(self):
        from database import db
        from manage import migrate
        migrate()
        key = uuid.uuid4().hex
        slugs = [key+"-"+s for s in ("approved","draft","archived")]
        code = "SUG-"+key
        try:
            with db() as c:
                for state, product in zip(("approved","draft","archived"), slugs):
                    pid = c.execute("""INSERT INTO products(slug,name,state,collection_id,description)
                        VALUES(%s,%s,%s,(SELECT id FROM collections WHERE slug='floral' LIMIT 1),'Fixture')
                        RETURNING id""", (product, key+" "+state, state)).fetchone()["id"]
                    c.execute("INSERT INTO variants(product_id,sku,pack_label,active) VALUES(%s,%s,'100 ml',true)",
                              (pid, code+"-"+state))
            client = app.test_client()
            def find(q):
                response = client.get("/api/storefront/suggestions?"+urlencode({"q":q}))
                self.assertEqual(response.status_code, 200)
                self.assertIn("noindex", response.headers["X-Robots-Tag"])
                self.assertIn("no-store", response.headers["Cache-Control"])
                self.assertLessEqual(len(response.json["items"]),10)
                return response.json["items"]
            self.assertEqual(find(code+"-approved"), [
                {"name":key+" approved","kind":"Product","url":"/products/"+slugs[0]+"/"}])
            self.assertEqual([x["url"] for x in find(key) if x["kind"]=="Product"],
                             ["/products/"+slugs[0]+"/"])
            self.assertEqual(find(code+"-draft"),[])
            self.assertEqual(find(code+"-archived"),[])
        finally:
            with db() as c:
                c.execute("DELETE FROM variants WHERE product_id IN (SELECT id FROM products WHERE slug=ANY(%s))",(slugs,))
                c.execute("DELETE FROM products WHERE slug=ANY(%s)",(slugs,))
