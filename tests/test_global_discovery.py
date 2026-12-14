import unittest
from global_discovery import countries, APPLICATIONS
from taxonomy import GROUPS, slug

class GlobalDiscoveryTests(unittest.TestCase):
    def test_registry(self):
        rows=countries()
        self.assertEqual(len(rows),249)
        self.assertEqual(len({r['code'] for r in rows}),249)
    def test_department_coverage(self):
        self.assertEqual(set(APPLICATIONS),{slug(g) for g in GROUPS})
    def test_public_routes(self):
        from app import app
        client=app.test_client()
        for path in ['/international/','/international/us/','/international/za/','/api/discovery/v1','/api/discovery/v1/countries','/api/discovery/v1/guides','/llms.txt']:
            with self.subTest(path=path):
                r=client.get(path)
                self.assertEqual(r.status_code,200)
                self.assertEqual(r.headers['X-Robots-Tag'],'noindex, nofollow')
        self.assertEqual(client.get('/international/zz/').status_code,404)
        self.assertEqual(client.get('/api/discovery/v1/catalog?limit=101').status_code,400)
        self.assertEqual(len(client.get('/api/discovery/v1/countries').json['items']),249)
