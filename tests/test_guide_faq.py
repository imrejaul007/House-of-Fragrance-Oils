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

    def test_new_procurement_quality_guide_release_boundaries(self):
        keys=["how-to-build-a-fragrance-material-receiving-checklist","how-to-record-fragrance-material-quarantine-decisions","how-to-reconcile-fragrance-supplier-short-shipments","how-to-create-a-fragrance-retained-sample-register","how-to-trace-a-fragrance-batch-to-finished-products","how-to-design-a-fragrance-change-control-request","how-to-compare-fragrance-supplier-lead-time-records","how-to-evaluate-fragrance-quotation-validity","how-to-plan-fragrance-document-renewal","how-to-review-fragrance-test-deviations","how-to-review-fragrance-label-and-sku-matches","how-to-plan-a-fragrance-material-cycle-count","incoming-fragrance-receipt-discrepancy-study-protocol","reference-fragrance-quotation-reconciliation-study-protocol"]
        from content_library import GUIDE_CONTENT
        from resource_center import research
        paths=['/learn/'+key+'/' for key in keys]
        self.assertEqual(len(keys),14)
        self.assertEqual(sum(len(GUIDE_CONTENT[key].get('faq',[])) for key in keys),24)
        self.assertTrue(all(GUIDE_CONTENT[key]['sources'] for key in keys))
        def approval(path):
            return dict(reviewer="CI fixture",date=date.today().isoformat(),sha256=release.digest(release.COPY[path]))
        with patch.dict("os.environ",PUBLIC_SITE="1",PUBLIC_ORIGIN="https://localhost"),patch.dict(
                release.MANIFEST["reviews"],{"/faq/":approval("/faq/")},clear=True):
            self.assertTrue(set(paths).isdisjoint({row["source"] for row in questions()}))
            self.assertTrue(set(paths).isdisjoint({row["url"] for row in research()}))
            client=app.test_client()
            for path in paths:self.assertEqual(client.get(path).status_code,404)
            for path in paths:release.MANIFEST["reviews"][path]=approval(path)
            self.assertEqual(sum(row["source"] in paths for row in questions()),24)
            self.assertTrue(set(paths).issubset({row["url"] for row in research()}))
            for path in paths:self.assertEqual(client.get(path).status_code,200)


    def test_new_document_logistics_maker_drafts(self):
        from content_library import GUIDE_CONTENT, LOCALIZED_BUYING
        from resource_center import research
        keys=["how-to-compare-fragrance-sds-revisions","how-to-review-an-ifra-certificate-after-a-product-change","how-to-record-fragrance-allergen-disclosure-scope","how-to-distinguish-fragrance-brand-origin-and-shipment-origin","how-to-prepare-a-fragrance-shipment-packing-list","how-to-reconcile-a-fragrance-invoice-with-an-accepted-quote","how-to-prepare-a-fragrance-cargo-classification-enquiry","how-to-assign-fragrance-pack-storage-locations","how-to-compare-fragrance-packaging-supplier-dimensions","how-to-review-wax-grade-supplier-specifications","how-to-record-candle-wick-material-and-size-evidence","how-to-manage-fragrance-packaging-artwork-revisions","how-to-distinguish-net-and-gross-fragrance-shipment-mass","how-to-reconcile-partial-fragrance-deliveries","how-to-reconcile-fragrance-batch-material-mass","how-to-evaluate-reed-diffuser-component-records","fragrance-sds-revision-reconciliation-study-protocol","fragrance-conformity-scope-completeness-study-protocol","fragrance-package-dimension-recording-study-protocol","fragrance-shipment-document-line-reconciliation-study-protocol","fragrance-batch-mass-reconciliation-study-protocol","fragrance-warehouse-location-match-study-protocol"]
        paths=['/learn/'+key+'/' for key in keys]
        locale_paths=['/l/'+locale+'/buying-guide/' for locale in LOCALIZED_BUYING]
        self.assertEqual(sum(len(GUIDE_CONTENT[key].get('faq',[])) for key in keys),32)
        self.assertEqual(sum(GUIDE_CONTENT[key]['cluster']=='Research protocols (proposed)' for key in keys),6)
        self.assertTrue(all(GUIDE_CONTENT[key]['sources'] for key in keys))
        def approval(path):
            return dict(reviewer='CI fixture',date=date.today().isoformat(),sha256=release.digest(release.COPY[path]))
        with patch.dict('os.environ',PUBLIC_SITE='1',PUBLIC_ORIGIN='https://localhost'),patch.dict(
                release.MANIFEST['reviews'],{'/faq/':approval('/faq/')},clear=True):
            self.assertTrue(set(paths).isdisjoint({row['source'] for row in questions()}))
            self.assertTrue(set(paths).isdisjoint({row['url'] for row in research()}))
            for path in paths+locale_paths:
                self.assertFalse(release.available(path))
            for path in paths+locale_paths:
                release.MANIFEST['reviews'][path]=approval(path)
                self.assertTrue(release.available(path))
            self.assertEqual(sum(row['source'] in paths for row in questions()),32)
            self.assertTrue(set(paths).issubset({row['url'] for row in research()}))
