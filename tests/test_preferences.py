import os, unittest
from unittest.mock import patch
from app import app

class Preferences(unittest.TestCase):
    def test_privacy(self):
        client=app.test_client()
        with patch.dict(os.environ,AGGREGATE_METRICS='1',ATTRIBUTION='1',PUBLIC_SITE='0'),patch('measurement.record'):
            client.get('/market-guides/ae/?utm_source=chatgpt')
            client.get('/cookies/')
            with client.session_transaction() as state:
                self.assertNotIn('landing_context',state)
                csrf=state['ops_csrf']
            self.assertEqual(client.post('/cookies/',data={'choice':'yes'}).status_code,400)
            for choice,headers,expected in [('yes',{},True),('yes',{'DNT':'1'},False),
                                            ('yes',{'Sec-GPC':'1'},False),('no',{},False)]:
                saved=client.post('/cookies/',data={'choice':choice,'csrf':csrf})
                self.assertEqual(saved.status_code,303)
                client.get('/market-guides/ae/?utm_source=chatgpt',headers=headers)
                with client.session_transaction() as state:self.assertEqual('landing_context' in state,expected)

    def test_currency_formatting(self):
        from commerce import price
        for value,code,display in [(107,"AED","AED 1.07"),(12,"KWD","KWD 0.012"),
            (9001,"JPY","JPY 9,001"),(150,"ZZZ","150 ZZZ minor units")]:
            self.assertEqual(price(value,code),display)

    def test_project(self):
        client=app.test_client()
        self.assertIn(b'Fine fragrance',client.get('/contact/?project=perfumery').data)
        r=client.get('/projects/unlisted/')
        self.assertEqual(r.status_code,404)
        self.assertIn(b'Contact sourcing',r.data)
        self.assertIn('noindex',r.headers['X-Robots-Tag'])
