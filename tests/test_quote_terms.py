import unittest
from quote_terms import agreed_price
class Terms(unittest.TestCase):
    row=dict(name='Oud',sku='O',pack_label='100 ml',quantity=48,price_minor=9000,tier_price=8000,currency='AED',active=True,state='approved')
    def test_tier_and_base(self):
        self.assertEqual(agreed_price(self.row,'AED'),8000)
        self.assertEqual(agreed_price(dict(self.row,tier_price=None),'AED'),9000)
    def test_holds(self):
        for change in [dict(currency='EUR'),dict(quantity=0),dict(sku=' '),dict(state='draft'),dict(tier_price=0),dict(active=False)]:
            with self.assertRaises(ValueError):agreed_price(dict(self.row,**change),'AED')
