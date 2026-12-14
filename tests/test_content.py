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
        self.assertEqual(len(GUIDE_CONTENT),34)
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
        self.assertEqual(len(MARKET_GUIDES),12)
        for code,g in MARKET_GUIDES.items():
            self.assertEqual(len(code),2)
            self.assertGreaterEqual(len(g['sources']),2)
            self.assertIn('Reference currency',g['sections'][2][1])
