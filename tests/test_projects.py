"""Project routes, editorial release, and API / MCP parity."""
import json, os, unittest
from datetime import date
from unittest.mock import patch
from app import app
from content_library import PROJECT_CONTENT, TOOL_CONTENT
from projects import COLLECTION_URLS, FEATURED, search
import release

class ProjectTests(unittest.TestCase):
    def test_catalogue(self):
        self.assertEqual(len(PROJECT_CONTENT),100)
        self.assertEqual(len(FEATURED),6)
        self.assertEqual(sum(len(r['faq']) for r in PROJECT_CONTENT.values()),103)
        self.assertEqual(len({q for r in PROJECT_CONTENT.values() for q,_ in r['faq']}),103)
        self.assertEqual(len({r['title'] for r in PROJECT_CONTENT.values()}),100)
        self.assertEqual(len({r['brief'] for r in PROJECT_CONTENT.values()}),100)
        for key,r in PROJECT_CONTENT.items():
            self.assertTrue(set(r['collections'])<=set(COLLECTION_URLS))
            self.assertIn(r['tool'],set(TOOL_CONTENT)|{'wick-selector','ifra-check'})
            self.assertEqual(len(r['sections']),2)
            self.assertTrue(all(q.endswith('?') and a.strip() for q,a in r['faq']))
            self.assertEqual(release.COPY['/projects/'+key+'/'],r)
            self.assertTrue(all(len(section)==2 and section[1].strip() for section in r['sections']))

    def rpc(self,client,args):
        return client.post('/api/mcp',json={'jsonrpc':'2.0','id':1,'method':'tools/call',
            'params':{'name':'project_checklist','arguments':args}}).json

    def test_filters_and_enquiry(self):
        c=app.test_client()
        q={'q':'soy','group':'Candles'}
        items=c.get('/api/discovery/v1/projects',query_string=q).json['items']
        self.assertIn('soy-container-candle',{r['key'] for r in items})
        self.assertTrue(all(r['group']=='Candles' for r in items))
        result=self.rpc(c,{'query':'soy','group':'Candles'})
        self.assertEqual(json.loads(result['result']['content'][0]['text'])['items'],items)
        res=c.get('/projects/',query_string=q)
        self.assertEqual(res.status_code,200)
        self.assertIn(b'/projects/soy-container-candle/',res.data)
        self.assertNotIn(b'/projects/perfume-label-review/',res.data)
        self.assertEqual(c.get('/projects/?q=a&q=b').status_code,400)
        self.assertEqual(c.get('/api/discovery/v1/projects?group=unknown').status_code,400)
        self.assertEqual(c.get('/projects/unknown/').status_code,404)
        self.assertIn(b'Soy container candle',c.get('/contact/?project=soy-container-candle').data)

    def test_release_gate(self):
        c=app.test_client()
        key='soy-container-candle'; path='/projects/'+key+'/'
        with patch.dict(os.environ,PUBLIC_SITE='1',PUBLIC_ORIGIN='https://localhost'),patch.dict(release.MANIFEST['reviews'],{},clear=True):
            self.assertEqual(c.get(path).status_code,404)
            self.assertEqual(c.get('/api/discovery/v1/projects').json['items'],[])
            self.assertEqual(self.rpc(c,{'key':key})['error']['code'],-32602)
            self.assertIn('noindex',c.get('/projects/').headers['X-Robots-Tag'])
            self.assertNotIn(b'Soy container candle',c.get('/contact/?project='+key).data)
            release.MANIFEST['reviews'][path]=dict(reviewer='CI fixture',date=date.today().isoformat(),sha256=release.digest(release.COPY[path]))
            self.assertEqual(c.get(path).status_code,200)
            self.assertNotIn('X-Robots-Tag',c.get(path).headers)
            self.assertEqual([v['key'] for v in search()], [key])
            self.assertEqual(self.rpc(c,{'key':'candles'})['error']['code'],-32602)
            self.assertIn(b'Soy container candle',c.get('/contact/?project='+key).data)
            with patch.dict(PROJECT_CONTENT[key],brief='Changed draft'):
                self.assertEqual(c.get(path).status_code,404)
                self.assertEqual(search(),[])
