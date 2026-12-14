import unittest
class MCPTests(unittest.TestCase):
    def test_protocol(self):
        from app import app
        c=app.test_client()
        def rpc(method,params=None):
            return c.post('/api/mcp',json={'jsonrpc':'2.0','id':1,'method':method,'params':params or {}})
        self.assertEqual(rpc('initialize').json['result']['protocolVersion'],'2025-03-26')
        self.assertEqual(len(rpc('tools/list').json['result']['tools']),4)
        self.assertIn('shipping_confirmed',rpc('tools/call',{'name':'country_enquiry','arguments':{'code':'US'}}).json['result']['content'][0]['text'])
        self.assertEqual(rpc('tools/call',{'name':'country_enquiry','arguments':{'code':'ZZ'}}).json['error']['code'],-32602)
        self.assertEqual(rpc('tools/call',{'name':'search_catalog','arguments':{'query':'x'*121}}).json['error']['code'],-32602)
        self.assertEqual(rpc('unknown').json['error']['code'],-32601)
        self.assertEqual(c.post('/api/mcp',json={'jsonrpc':'2.0','method':'notifications/initialized'}).status_code,202)
        self.assertEqual(rpc('ping').headers['X-Robots-Tag'],'noindex, nofollow')
