import unittest
from taxonomy import GROUPS, GUIDES, slug
class TaxonomyTest(unittest.TestCase):
    def test_counts(self):
        self.assertEqual(len(GROUPS),7)
        self.assertEqual(sum(map(len,GROUPS.values())),62)
        self.assertEqual(len(GUIDES),16)
    def test_slugs(self):
        self.assertEqual(len({slug(g) for g in GROUPS}),len(GROUPS))
        for cs in GROUPS.values():
            self.assertEqual(len({slug(c) for c in cs}),len(cs))
if __name__=='__main__':unittest.main()
