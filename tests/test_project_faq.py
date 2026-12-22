"""Project answers appear only when both their source and FAQ hub are reviewed."""
import json
from datetime import date
import os
import unittest
from unittest.mock import patch
from app import app
from content_library import PROJECT_CONTENT
from resource_center import questions
import release

class ProjectFAQ(unittest.TestCase):
    def test_all_answers_and_api_parity(self):
        c=app.test_client()
        rows=[r for r in questions() if r['topic']=='Project sourcing']
        self.assertEqual(len(rows),103)
        self.assertEqual(len({r['key'] for r in rows}),103)
        path='/projects/candles/'
        questions_html=c.get(path).get_data(as_text=True)
        for q,a in PROJECT_CONTENT['candles']['faq']:
            from html import unescape
            self.assertIn(q,unescape(questions_html))
        page=c.get('/api/discovery/v1/faq',query_string={'q':'','topic':'Project sourcing','limit':100}).json
        self.assertEqual(page['total'],103)
        self.assertEqual(page['next_offset'],100)
        r=c.post('/api/mcp',json={'jsonrpc':'2.0','id':1,'method':'tools/call',
           'params':{'name':'search_faq','arguments':{'query':'','topic':'Project sourcing','limit':100}}}).json
        self.assertEqual(json.loads(r['result']['content'][0]['text']),page)

    def test_digest_review_gate_on_hub_and_source(self):
        c=app.test_client()
        path='/projects/candles/'
        def approval(path):
            return dict(reviewer='CI fixture',date=date.today().isoformat(),sha256=release.digest(release.COPY[path]))
        def own_answers():
            return [r for r in questions() if r['source']==path]
        with patch.dict(os.environ,PUBLIC_SITE='1',PUBLIC_ORIGIN='https://localhost'),patch.dict(release.MANIFEST['reviews'],{},clear=True):
            self.assertEqual(own_answers(),[])
            release.MANIFEST['reviews'][path]=approval(path)
            self.assertEqual(own_answers(),[])
            release.MANIFEST['reviews']['/faq/']=approval('/faq/')
            self.assertEqual(len(own_answers()),2)
            self.assertEqual(c.get('/api/discovery/v1/faq?topic=Project%20sourcing').json['total'],2)
            with patch.dict(PROJECT_CONTENT['candles'],faq=[['Draft change?', 'Needs review.']]):
                self.assertEqual(own_answers(),[])
                self.assertEqual(c.get(path).status_code,404)
