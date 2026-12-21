import unittest
from datetime import date
from unittest.mock import patch
from app import app
import release
from resource_center import questions

class TechnicalFAQ(unittest.TestCase):
    def test_source_visibility(self):
        path="/learn/how-to-calculate-mixed-concentrate-strength/"
        r=release.COPY[path]
        key="guide-how-to-calculate-mixed-concentrate-strength-"
        self.assertEqual(len([x for x in questions() if x["key"].startswith(key)]),2)
        self.assertIn(b"Can I average two concentration percentages directly?",app.test_client().get(path).data)
        def approval(p):
            return dict(reviewer="CI fixture",date=date.today().isoformat(),sha256=release.digest(release.COPY[p]))
        with patch.dict("os.environ",PUBLIC_SITE="1",PUBLIC_ORIGIN="https://localhost"),patch.dict(release.MANIFEST["reviews"],{"/faq/":approval("/faq/")},clear=True):
            self.assertNotIn(path,{x["source"] for x in questions()})
            release.MANIFEST["reviews"][path]=approval(path)
            self.assertEqual(len([x for x in questions() if x["source"]==path]),2)
