import unittest
from taxonomy import GROUPS,slug
from content_library import COLLECTIONS,collection_copy
class CollectionContent(unittest.TestCase):
    def test_coverage(self):
        self.assertEqual(set(COLLECTIONS['departments']),set(GROUPS))
        self.assertEqual(set(COLLECTIONS['collections']),{c for cs in GROUPS.values() for c in cs})
        for group,children in GROUPS.items():
            for child in children:
                row=collection_copy(group,child)
                for key in ('intro','buy','q','a','guide'):self.assertTrue(row[key])
                self.assertTrue(row['guide'].startswith('/learn/'))
    def test_distinct_copy(self):
        rows=COLLECTIONS['collections'].values()
        self.assertEqual(len({r['intro'] for r in rows}),62)

from taxonomy import GUIDES
from content_library import GUIDE_CONTENT
class GuideContent(unittest.TestCase):
    def test_legacy_and_depth(self):
        self.assertTrue({slug(g) for g in GUIDES}.issubset(GUIDE_CONTENT))
        self.assertEqual(len(GUIDE_CONTENT),300)
        for key,g in GUIDE_CONTENT.items():
            self.assertEqual(slug(g['title']),key)
            self.assertGreaterEqual(len(g['sections']),3)
            self.assertGreater(len(' '.join(p for _,p in g['sections']).split()),80)
            self.assertTrue(g['related'].startswith('/'))
            for _,url in g['sources']:self.assertTrue(url.startswith('https://'))

from content_library import BUSINESS_CONTENT, MARKET_GUIDES
class CommercialContent(unittest.TestCase):
    def test_counts_and_references(self):
        self.assertEqual(len(BUSINESS_CONTENT),12)
        self.assertEqual(len(MARKET_GUIDES),196)
        self.assertTrue({'au','za','mx','id','tr','ng','eg','ma','pk','bd','vn','th','cl','co','se','dk','no','fi','be','at','gr','ro','cz','hu','lk','tw','tz','ug','rw','gh','et','sn','cm','dz','tn','jo','kz','ar','pe','ec','uy','cr'}.issubset(MARKET_GUIDES))
        for code,g in MARKET_GUIDES.items():
            self.assertEqual(len(code),2)
            self.assertGreaterEqual(len(g['sources']),2)
            self.assertIn('Reference currency',g['sections'][2][1])
            self.assertGreaterEqual(len(g['sections']),7)
            self.assertEqual(len(g['buying_links']),5)
            for _,href in g['buying_links']:self.assertTrue(href.startswith('/'))

from content_library import TOOL_CONTENT, GLOSSARY
class ReferenceContent(unittest.TestCase):
    def test_tool_and_glossary(self):
        self.assertEqual(len(TOOL_CONTENT),25)
        from content_library import PLANNING_TOOLS
        self.assertEqual(len(PLANNING_TOOLS),8)
        self.assertTrue(set(PLANNING_TOOLS)<=set(TOOL_CONTENT))
        self.assertTrue(all(len({f['name'] for f in p['fields']})==len(p['fields']) for p in PLANNING_TOOLS.values()))
        self.assertEqual(sum(g['cluster']=='Research protocols (proposed)' for g in GUIDE_CONTENT.values()),40)
        self.assertEqual(len(GLOSSARY),40)
        self.assertEqual(len({term for term,_ in GLOSSARY}),40)

    def test_static_content_routes(self):
        import os
        if not (os.environ.get('RUN_DB_TESTS')=='1' and os.environ.get('PGDATABASE','').endswith('_test')): self.skipTest('disposable database required')
        from app import app
        from manage import migrate
        migrate()
        client=app.test_client()
        paths=['/learn/','/services/','/market-guides/','/glossary/']+['/learn/'+key+'/' for key in GUIDE_CONTENT]+['/'+key+'/' for key in BUSINESS_CONTENT]+['/market-guides/'+key+'/' for key in MARKET_GUIDES]+['/tools/'+key+'/' for key in TOOL_CONTENT]
        paths += ['/collections/'+slug(g)+'/' for g in GROUPS]+['/collections/'+slug(g)+'/'+slug(child)+'/' for g,children in GROUPS.items() for child in children]
        paths += [href for g in MARKET_GUIDES.values() for _,href in g['buying_links']]
        paths += [g['related'] for g in list(GUIDE_CONTENT.values())+list(BUSINESS_CONTENT.values())+list(MARKET_GUIDES.values())+list(TOOL_CONTENT.values())]
        for path in set(paths):
            with self.subTest(path=path):
                r=client.get(path,follow_redirects=True)
                self.assertEqual(r.status_code,200)
                self.assertEqual(r.headers['X-Robots-Tag'],'noindex, nofollow')
        self.assertEqual(client.get('/learn/not-a-real-guide/').status_code,404)
        self.assertEqual(client.get('/market-guides/zz/').status_code,404)

from content_library import LOCALIZED_BUYING
class LocalizedContent(unittest.TestCase):
    def test_localized_buying_pages(self):
        from localization import LOCALES
        from app import app
        self.assertEqual(set(LOCALIZED_BUYING),set(LOCALES))
        client=app.test_client()
        for locale,g in LOCALIZED_BUYING.items():
            with self.subTest(locale=locale):
                r=client.get('/l/'+locale+'/buying-guide/')
                self.assertEqual(r.status_code,200)
                from html import unescape
                self.assertIn(g['title'],unescape(r.get_data(as_text=True)))
                self.assertIn(len(g['sections']), (4,6))
                for heading, _ in g['sections'][-2:]:
                    self.assertIn(heading,unescape(r.get_data(as_text=True)))
                self.assertIn(('lang="'+locale+'"').encode(),r.data)
                self.assertEqual(r.headers['X-Robots-Tag'],'noindex, nofollow')
        self.assertIn(b'dir="rtl"',client.get('/l/ar/buying-guide/').data)
