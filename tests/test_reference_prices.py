"""Reference prices are distinct from actual ecommerce offers."""
import os
import unittest
from unittest.mock import patch
from app import app
import catalog
from money import EXPONENTS, minor_bound
from commerce import price

class ReferencePrices(unittest.TestCase):
    def test_reference_bounds(self):
        self.assertEqual(minor_bound("12.34","USD"),1234)
        self.assertEqual(minor_bound("12.345","KWD"),12345)
        self.assertEqual(minor_bound("0","JPY"),0)
        self.assertIsNone(minor_bound("","USD"))
        self.assertEqual(price(12345,"KWD"),"KWD 12.345")
        for value,code in (("12.345","USD"),("12.0","JPY"),("1","XYZ"),("-1","USD"),("1e3","USD"),("1,5","EUR")):
            with self.subTest(value=value,code=code),self.assertRaises(ValueError):
                minor_bound(value,code)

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
