"""Reference prices are distinct from actual ecommerce offers."""
import os
import unittest
from unittest.mock import patch
from app import app
import catalog

class ReferencePrices(unittest.TestCase):
    def test_opt_in(self):
        with app.app_context(),patch.dict(os.environ,SHOW_REFERENCE_PRICES="0"):
            self.assertFalse(app.jinja_env.globals["show_reference_prices"]())
        with app.app_context(),patch.dict(os.environ,SHOW_REFERENCE_PRICES="1"):
            self.assertTrue(app.jinja_env.globals["show_reference_prices"]())

    def test_visible_only_when_enabled(self):
        item=dict(slug="example",name="Example",description="Fixture",pack="100 ml",pack_price_minor=1234,pack_currency="USD",has_stock=True)
        with app.app_context():
            for enabled in ("0","1"):
                with patch.dict(os.environ,SHOW_REFERENCE_PRICES=enabled):
                    html=app.jinja_env.from_string("{% from 'partials/product_card.html' import product_card %}{{product_card(p)}}").render(p=item)
                    self.assertEqual("USD 12.34" in html,enabled=="1")
            with patch.dict(os.environ,PUBLIC_ORIGIN="https://localhost"):
                schema=catalog.schema(item,dict(variants=[],images=[],total=0),"/products/example/")
                self.assertNotIn("offers",schema)
