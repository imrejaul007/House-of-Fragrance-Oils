"""Procurement academy copy must stay exact-digest review gated."""
import os
import unittest
from datetime import date
from unittest.mock import patch

from content_library import GUIDE_CONTENT
from taxonomy import slug

KEYS = [
    "how-to-map-fragrance-supplier-codes-to-internal-skus",
    "how-to-structure-fragrance-pack-and-carton-master-data",
    "how-to-maintain-an-approved-fragrance-supplier-list",
    "how-to-connect-fragrance-samples-to-purchase-order-lines",
    "how-to-reconcile-multiple-fragrance-lots-in-one-delivery",
    "how-to-build-a-fragrance-purchase-order-exception-register",
    "how-to-review-fragrance-stock-allocation-before-accepting-orders",
    "how-to-track-fragrance-purchase-order-milestones",
    "how-to-record-fragrance-warehouse-transfers-between-locations",
    "how-to-manage-fragrance-supplier-document-scope-by-lot",
    "how-to-record-fragrance-packaging-component-version-changes",
    "how-to-design-a-fragrance-order-picking-verification-record",
    "how-to-classify-fragrance-customer-return-stock",
    "how-to-review-fragrance-production-material-issue-and-return-records",
    "how-to-compare-fragrance-order-line-fill-rates",
    "how-to-maintain-a-fragrance-specification-question-and-decision-log"
]

class ProcurementContent(unittest.TestCase):
    def test_source_integrity(self):
        self.assertEqual(len(KEYS), 16)
        self.assertEqual(len(set(KEYS)), 16)
        intros, sections = set(), set()
        for key in KEYS:
            with self.subTest(key=key):
                entry = GUIDE_CONTENT[key]
                self.assertEqual(slug(entry["title"]), key)
                self.assertNotIn(entry["intro"], intros)
                intros.add(entry["intro"])
                self.assertEqual(len(entry["sections"]), 3)
                self.assertGreater(len(" ".join(body for _, body in entry["sections"]).split()), 95)
                for _, body in entry["sections"]:
                    self.assertNotIn(body, sections)
                    sections.add(body)
                self.assertEqual(len(entry["sources"]), 2)
                self.assertTrue(all(url.startswith("https://") for _, url in entry["sources"]))
                self.assertIn(entry["related"].split("/")[2], GUIDE_CONTENT)
                self.assertNotIn("faq", entry)
                self.assertNotIn("worksheet", entry)
                self.assertNotEqual(entry["cluster"], "Research protocols (proposed)")

    def test_exact_digest_publication(self):
        from app import app
        from resource_center import research
        import release
        paths = {"/learn/" + key + "/" for key in KEYS}
        with patch.dict(os.environ, PUBLIC_SITE="1", PUBLIC_ORIGIN="https://localhost"), \
             patch.dict(release.MANIFEST["reviews"], {}, clear=True):
            client = app.test_client()
            self.assertTrue(paths.isdisjoint({r["url"] for r in research()}))
            for path in paths:
                self.assertFalse(release.available(path))
                self.assertEqual(client.get(path).status_code, 404)
                release.MANIFEST["reviews"][path] = dict(
                    reviewer="CI fixture", date=date.today().isoformat(),
                    sha256=release.digest(release.COPY[path]))
                self.assertEqual(client.get(path).status_code, 200)
            self.assertTrue(paths.issubset({r["url"] for r in research()}))
            target = "/learn/" + KEYS[0] + "/"
            with patch.dict(release.COPY[target], intro="Changed draft"):
                self.assertFalse(release.available(target))
                self.assertEqual(client.get(target).status_code, 404)
                self.assertNotIn(target, {r["url"] for r in research()})
