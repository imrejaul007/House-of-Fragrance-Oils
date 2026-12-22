"""Application study drafts remain distinct from actual research and public approval."""
import os
import unittest
from datetime import date
from unittest.mock import patch

from content_library import GUIDE_CONTENT
from taxonomy import slug

KEYS = [
    "how-to-define-a-fragrance-trial-acceptance-criterion",
    "how-to-prepare-a-coded-fragrance-sensory-comparison",
    "how-to-record-visual-changes-in-wax-and-fragrance-trials",
    "how-to-compare-spray-pump-output-records",
    "how-to-review-a-candle-burn-report-for-an-exact-system",
    "how-to-plan-a-fragrance-stability-observation-calendar",
    "how-to-compare-formulation-trial-records-after-a-material-change",
    "how-to-document-excluded-observations-in-fragrance-research",
    "candle-curing-interval-observation-study-protocol",
    "soy-wax-surface-texture-observation-study-protocol",
    "candle-cold-scent-descriptor-study-protocol",
    "candle-hot-scent-report-comparison-study-protocol",
    "candle-wick-lot-consistency-study-protocol",
    "wax-melt-surface-residue-observation-study-protocol",
    "reed-diffuser-reed-geometry-comparison-study-protocol",
    "reed-diffuser-starting-fill-comparison-study-protocol",
    "diffuser-closure-integrity-observation-study-protocol",
    "room-spray-pump-repeatability-study-protocol",
    "room-spray-appearance-stability-observation-study-protocol",
    "fine-fragrance-carrier-comparison-study-protocol",
    "fine-fragrance-timed-profile-study-protocol",
    "perfume-atomizer-dispensing-mass-study-protocol",
    "fine-fragrance-color-change-observation-study-protocol",
    "fragrance-blotter-descriptor-agreement-study-protocol",
    "soap-fragrance-discoloration-observation-study-protocol",
    "soap-fragrance-descriptor-retention-study-protocol",
    "cosmetic-base-packaging-appearance-study-protocol",
    "fragrance-sensory-presentation-order-study-protocol"
]
PROTOCOLS = [key for key in KEYS if GUIDE_CONTENT[key]["cluster"] == "Research protocols (proposed)"]


class ApplicationResearchContent(unittest.TestCase):
    def test_original_protocol_and_practical_method_scope(self):
        self.assertEqual(len(KEYS), 28)
        self.assertEqual(len(set(KEYS)), 28)
        self.assertEqual(len(PROTOCOLS), 20)
        self.assertEqual(sum("worksheet" in g for g in GUIDE_CONTENT.values()), 46)
        observations = set()
        for key in KEYS:
            with self.subTest(key=key):
                guide = GUIDE_CONTENT[key]
                self.assertEqual(slug(guide["title"]), key)
                self.assertGreaterEqual(len(guide["sources"]), 2)
                self.assertTrue(all(url.startswith("https://") for _, url in guide["sources"]))
                self.assertIn(guide["related"].split("/")[2], GUIDE_CONTENT)
                self.assertGreater(len(" ".join(body for _, body in guide["sections"]).split()), 80)
                self.assertNotIn("faq", guide)  # Preserve the distinct 500-answer library.
                if key in PROTOCOLS:
                    self.assertIn("no experiments or results are claimed", guide["intro"])
                    sections = dict(guide["sections"])
                    self.assertIn("Publication gate", sections)
                    self.assertNotIn(sections["Observation plan"], observations)
                    observations.add(sections["Observation plan"])
                    sheet = guide["worksheet"]
                    self.assertEqual(len(sheet["headers"]), 3)
                    self.assertEqual(len(sheet["fields"]), 3)
                    self.assertTrue(all(len(row) == len(sheet["headers"]) for row in sheet["rows"]))
                    self.assertIn("actual observations only", sheet["intro"])
                    self.assertIn(["Reviewed studies", "/research/studies/"], sheet["links"])

    def test_exact_digest_review_gate(self):
        from app import app
        from resource_center import research
        import release

        paths = {"/learn/" + key + "/" for key in KEYS}
        with patch.dict(os.environ, PUBLIC_SITE="1", PUBLIC_ORIGIN="https://localhost"), \
             patch.dict(release.MANIFEST["reviews"], {}, clear=True):
            client = app.test_client()
            self.assertTrue(paths.isdisjoint({row["url"] for row in research()}))
            for path in paths:
                self.assertEqual(client.get(path).status_code, 404)
                self.assertFalse(release.available(path))
            for path in paths:
                release.MANIFEST["reviews"][path] = dict(
                    reviewer="CI fixture", date=date.today().isoformat(),
                    sha256=release.digest(release.COPY[path]))
            self.assertTrue(paths.issubset({row["url"] for row in research()}))
            for path in paths:
                self.assertEqual(client.get(path).status_code, 200)
            target = "/learn/" + PROTOCOLS[0] + "/"
            with patch.dict(release.COPY[target], intro="Changed draft"):
                self.assertEqual(client.get(target).status_code, 404)
                self.assertNotIn(target, {row["url"] for row in research()})
