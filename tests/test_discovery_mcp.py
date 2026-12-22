import unittest,json
class MCPTests(unittest.TestCase):
    def test_protocol(self):
        from app import app
        c=app.test_client()
        def rpc(method,params=None):
            return c.post('/api/mcp',json={'jsonrpc':'2.0','id':1,'method':method,'params':params or {}})
        self.assertEqual(rpc('initialize').json['result']['protocolVersion'],'2025-03-26')
        self.assertEqual({t['name'] for t in rpc('tools/list').json['result']['tools']},
                         {'list_departments','country_enquiry','project_checklist','lookup_product',
                          'search_catalog','search_guides','search_faq','search_documents','search_studies'})
        projects=c.get('/api/discovery/v1/projects').json['items']
        self.assertEqual(len(projects),100)
        for item in projects:
            result=rpc('tools/call',{'name':'project_checklist','arguments':{'key':item['key']}})
            self.assertEqual(json.loads(result.json['result']['content'][0]['text']),item)
            html=c.get(item['url']).data
            for group in item['collections']:self.assertIn(group['url'].encode(),html)
        self.assertEqual(rpc('tools/call',{'name':'project_checklist','arguments':{'key':'missing'}}).json['error']['code'],-32602)
        self.assertIn('shipping_confirmed',rpc('tools/call',{'name':'country_enquiry','arguments':{'code':'US'}}).json['result']['content'][0]['text'])
        self.assertEqual(rpc('tools/call',{'name':'country_enquiry','arguments':{'code':'ZZ'}}).json['error']['code'],-32602)
        self.assertEqual(rpc('tools/call',{'name':'search_catalog','arguments':{'query':'x'*121}}).json['error']['code'],-32602)
        self.assertEqual(rpc('unknown').json['error']['code'],-32601)
        self.assertEqual(c.post('/api/mcp',json={'jsonrpc':'2.0','method':'notifications/initialized'}).status_code,202)
        self.assertEqual(rpc('ping').headers['X-Robots-Tag'],'noindex, nofollow')
