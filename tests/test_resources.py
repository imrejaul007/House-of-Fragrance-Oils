from datetime import date
import json
import os
import unittest
from unittest.mock import patch

from app import app
from resource_center import questions, research
from global_discovery import countries
from verify_public import Page
import release


class Resources(unittest.TestCase):
    def setUp(self):
        self.client=app.test_client()

    def test_answers_have_unique_targets_and_real_sources(self):
        rows=list(questions())
        self.assertEqual(len(rows),500)
        self.assertEqual(len(set(r['key'] for r in rows)),len(rows))
        html=self.client.get('/faq/').get_data(as_text=True)
        for r in rows:
            self.assertIn('id="'+r['key']+'"',html)
            self.assertIn(r['source'],set(release.COPY)|set(release.COLLECTIONS))
        self.assertEqual(len(list(research())),209)

    def test_new_methods_stay_review_gated(self):
        pages=('/tools/sample-kit-planner/','/learn/how-to-plan-fragrance-oil-sample-kits/',
               '/learn/scale-reading-repeatability-study-protocol/')
        with patch.dict(os.environ,PUBLIC_SITE='1',PUBLIC_ORIGIN='https://localhost'),patch.dict(release.MANIFEST['reviews'],{},clear=True):
            for path in pages:self.assertEqual(self.client.get(path).status_code,404)
            for path in pages:
                release.MANIFEST['reviews'][path]=dict(reviewer='CI fixture',date=date.today().isoformat(),sha256=release.digest(release.COPY[path]))
                self.assertEqual(self.client.get(path).status_code,200)

    def test_country_codes_and_handoff(self):
        from resource_center import select
        rows=[dict(topic='',label=c['name'],code=c['code']) for c in countries()]
        for c in countries():
            self.assertEqual([r['code'] for r in select(rows,c['code'].upper())],[c['code']])
        for name,code in [('Dubai','ae'),('UK','gb'),('Singapore','sg'),('IN','in'),('México','mx'),('Turkey','tr'),('Indonesia','id'),('Nigeria','ng'),('مصر','eg'),('Maroc','ma'),('پاکستان','pk'),('বাংলাদেশ','bd'),('Việt Nam','vn'),('ประเทศไทย','th'),('Chile','cl'),('Colombia','co'),('Sverige','se'),('Danmark','dk'),('Norge','no'),('Suomi','fi'),('België','be'),('Österreich','at'),('Ελλάδα','gr'),('România','ro'),('Česko','cz'),('Magyarország','hu'),('ශ්‍රී ලංකාව','lk'),('臺灣','tw'),('ኢትዮጵያ','et'),('Sénégal','sn'),('Cameroun','cm'),('الجزائر','dz'),('Tunisie','tn'),('الأردن','jo'),('Қазақстан','kz'),('Perú','pe')]:
            data=self.client.get('/international/',query_string={'q':name}).get_data(as_text=True)
            self.assertIn('/contact/?country='+code,data)
            self.assertEqual(data.count('<article>'),1)

    def test_new_country_guides_stay_review_gated(self):
        with patch.dict(os.environ,PUBLIC_SITE='1',PUBLIC_ORIGIN='https://localhost'),patch.dict(release.MANIFEST['reviews'],{},clear=True):
            for code in ('mx','id','tr','ng','eg','ma','pk','bd','vn','th','cl','co','se','dk','no','fi','be','at','gr','ro','cz','hu','lk','tw','tz','ug','rw','gh','et','sn','cm','dz','tn','jo','kz','ar','pe','ec','uy','cr'):
                path='/market-guides/'+code+'/'
                self.assertEqual(self.client.get(path).status_code,404)
                self.assertNotIn(path,[g['url'] for g in research()])
                release.MANIFEST['reviews'][path]=dict(reviewer='CI fixture',date=date.today().isoformat(),sha256=release.digest(release.COPY[path]))
                self.assertEqual(self.client.get(path).status_code,200)
                self.assertIn(path,[g['url'] for g in research()])

    def test_faq_protocol_and_pagination(self):
        query=dict(q='wax',limit=3,offset=1)
        api=self.client.get('/api/discovery/v1/faq',query_string=query).json
        self.assertEqual(api['next_offset'],4)
        self.assertTrue(all(i['status']=='editorial_draft' for i in api['items']))
        result=self.client.post('/api/mcp',json=dict(jsonrpc='2.0',id=1,method='tools/call',
            params=dict(name='search_faq',arguments=dict(query='wax',limit=3,offset=1))))
        self.assertEqual(json.loads(result.json['result']['content'][0]['text']),api)
        self.assertEqual(self.client.get('/api/discovery/v1/faq?limit=101').status_code,400)
        self.assertEqual(self.client.get('/faq/?q='+'x'*121).status_code,400)
        self.assertEqual(self.client.get('/research/?topic=xxx').status_code,404)
        self.assertIn(b'No matches',self.client.get('/faq/?q=zzzzz').data)

    def test_review_boundary(self):
        guide='/market-guides/sg/'
        collection='/collections/fragrance-oils/floral/'
        values={'/faq/':release.COPY['/faq/'],guide:release.COPY[guide],collection:release.COLLECTIONS[collection]}
        reviews={k:dict(reviewer='Fixture',date=date.today().isoformat(),sha256=release.digest(v))
                 for k,v in values.items()}
        with patch.dict(os.environ,PUBLIC_SITE='1',PUBLIC_ORIGIN='https://localhost'), \
             patch.dict(release.MANIFEST['reviews'],{},clear=True):
            self.assertEqual(self.client.get('/faq/').status_code,404)
            self.assertEqual(self.client.get('/api/discovery/v1/faq').json['total'],0)
            self.assertIn(b'noindex',self.client.get('/research/').data)
            release.MANIFEST['reviews'].update(reviews)
            self.assertEqual([g['url'] for g in research()],[guide])
            self.assertEqual({r['source'] for r in questions()},set(values))
            doc=Page()
            doc.feed(self.client.get('/research/').get_data(as_text=True))
            self.assertEqual(doc.robots,['index,follow'])
            self.assertEqual(doc.canonicals,['https://localhost/research/'])
            listing=next(o for o in doc.schemas if o['@type']=='CollectionPage')
            self.assertEqual(len(listing['mainEntity']['itemListElement']),1)
            self.assertIn(b'noindex',self.client.get('/research/?q=sample').data)
            self.assertIn(b'noindex',self.client.get('/faq/?topic=Ordering').data)
            with patch.dict(values[collection],a='Changed and unapproved'):
                self.assertNotIn(collection,{r['source'] for r in questions()})
            with patch.dict(values[guide],intro='Draft change'):
                self.assertFalse(list(research()))
                self.assertNotIn(guide,{r['source'] for r in questions()})


    @unittest.skipUnless(os.getenv('RUN_DB_TESTS')=='1' and os.getenv('PGDATABASE','').endswith('_test'),'isolated database')
    def test_deployment_checks(self):
        from pathlib import Path
        import runpy
        from manage import migrate
        migrate()
        verify=runpy.run_path(str(Path(__file__).resolve().parents[1]/'scripts/check-staging.py'))['verify']
        def get(path):
            result=self.client.get(path)
            return result.status_code,result.headers.get('X-Robots-Tag',''),result.data
        self.assertEqual(verify(get),10)
        with self.assertRaises(RuntimeError):
            verify(lambda path: (200,'index',b'{}'))
        with self.assertRaises(RuntimeError):
            verify(lambda path: (200,'noindex',b'{"ready":false}'))
