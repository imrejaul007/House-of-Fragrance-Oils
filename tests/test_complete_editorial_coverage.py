"""The 300/196 source targets never imply publication or shipping availability."""
import json
import os
import unittest
from datetime import date
from html import unescape
from unittest.mock import patch

from content_library import GUIDE_CONTENT, MARKET_GUIDES
from taxonomy import GROUPS, slug

# 193 UN members + two observer states + Taiwan as a coverage convention.
EXPECTED_DESTINATIONS = set("""
af al dz ad ao ag ar am au at az bs bh bd bb by be bz bj bt bo ba bw br bn bg bf bi
cv kh cm ca cf td cl cn co km cg cd cr ci hr cu cy cz dk dj dm do ec eg sv gq er ee
sz et fj fi fr ga gm ge de gh gr gd gt gn gw gy ht hn hu is in id ir iq ie il it
jm jp jo kz ke ki kp kr kw kg la lv lb ls lr ly li lt lu mg mw my mv ml mt mh mr
mu mx fm md mc mn me ma mz mm na nr np nl nz ni ne ng mk no om pk pw pa pg py pe
ph pl pt qa ro ru rw kn lc vc ws sm st sa sn rs sc sl sg sk si sb so za ss es lk
sd sr se ch sy tj tz th tl tg to tt tn tr tm tv ug ua ae gb us uy uz vu ve vn ye
zm zw ps va tw
""".split())
NEW_MARKETS = set("""
af al ad ao ag am az bs bb by bz bj bt bo ba bw bn bg bf bi cv kh cf td cn km cg
cd ci hr cu cy dj dm do sv gq er ee sz fj ga gm ge gd gt gn gw gy ht hn is ir iq
il jm ki kp kg la lv lb ls lr ly li lt lu mg mw mv ml mt mh mr mu fm md mc mn me
mz mm na nr np ni ne mk pw pa pg py ru kn lc vc ws sm st rs sc sl sk si sb so ss
sd sr sy tj tl tg to tt tm tv ua uz vu ve ye zm zw ps va
""".split())
NEW_LEARNING = set(
[
    "writing-a-fragrance-brief-for-an-abstract-mood",
    "separating-fragrance-intensity-from-fragrance-preference",
    "building-a-fragrance-descriptor-dictionary",
    "comparing-an-opening-note-with-a-drydown",
    "choosing-reference-fragrance-samples-for-a-review",
    "recording-fragrance-descriptor-disagreement",
    "distinguishing-source-claims-from-fragrance-impressions",
    "comparing-fragrance-samples-with-different-ages",
    "planning-a-fragrance-discovery-set-by-evaluation-goal",
    "writing-a-neutral-fragrance-evaluation-comment",
    "distinguishing-fragrance-family-from-application",
    "reading-a-wax-blend-supplier-description",
    "comparing-candle-vessel-internal-and-external-dimensions",
    "recording-candle-wick-attachment-evidence",
    "organizing-wick-candidate-comparisons",
    "comparing-candle-jars-with-different-profiles",
    "documenting-container-candle-batch-appearance",
    "separating-candle-trial-wax-mass-and-fill-mass",
    "recording-candle-batch-yield-by-vessel-format",
    "reviewing-a-candle-colour-change-record",
    "comparing-candle-lid-and-dust-cover-options",
    "recording-candle-product-changes-after-a-pilot",
    "comparing-wax-melt-mould-cavities",
    "recording-wax-melt-shape-defects",
    "estimating-wax-melt-assortment-pack-counts",
    "comparing-melt-warmer-evaluation-records",
    "planning-wax-melt-mixed-fragrance-trays",
    "comparing-wax-melt-residual-appearance-records",
    "counting-saleable-wax-melt-units-after-inspection",
    "keeping-wax-melt-scent-labels-linked-to-lots",
    "comparing-melt-trial-specimen-weights",
    "planning-a-wax-melt-discovery-kit",
    "comparing-packaging-labels-for-wax-melt-assortments",
    "comparing-diffuser-bottle-neck-drawings",
    "recording-diffuser-reed-supplier-tolerances",
    "planning-diffuser-component-purchase-quantities",
    "interpreting-diffuser-fill-line-records",
    "recording-diffuser-assembly-lot-differences",
    "reviewing-diffuser-evaporation-measurement-scope",
    "comparing-diffuser-refill-and-original-assembly-records",
    "recording-diffuser-leakage-reports",
    "choosing-a-diffuser-trial-shortlist",
    "planning-diffuser-sample-kit-component-labels",
    "reviewing-diffuser-collar-and-stopper-substitutions",
    "reading-a-room-spray-base-specification",
    "separating-room-spray-and-linen-spray-briefs",
    "recording-pump-and-bottle-thread-compatibility",
    "comparing-spray-mist-descriptions-responsibly",
    "planning-spray-packaging-component-inventory",
    "reviewing-a-spray-stability-report-scope",
    "recording-spray-package-transport-observations",
    "comparing-spray-product-labels-by-intended-use",
    "recording-spray-appearance-at-baseline",
    "evaluating-a-spray-supplier-sample-request",
    "checking-spray-accessory-quote-completeness",
    "distinguishing-fragrance-concentrate-from-finished-perfume-quotes",
    "comparing-perfume-carrier-specification-records",
    "planning-a-perfume-blotter-evaluation-record",
    "comparing-fragrance-accords-by-the-supplier-brief",
    "writing-a-perfume-prototype-handoff-sheet",
    "calculating-fragrance-sample-plan-mass-totals",
    "comparing-perfume-presentation-bottle-choices",
    "recording-perfume-colour-comparison-observations",
    "selecting-perfume-project-references-across-fragrance-families",
    "recording-perfume-bottle-label-placement-evidence",
    "documenting-scent-preference-without-medical-claims",
    "separating-melt-and-pour-soap-base-grades",
    "recording-soap-fragrance-discoloration-observations",
    "comparing-soap-mould-and-cut-size-records",
    "reviewing-cosmetic-base-fragrance-compatibility-evidence",
    "recording-soap-texture-and-appearance-feedback",
    "comparing-cosmetic-jar-closure-and-liner-records",
    "planning-body-care-sample-labels",
    "comparing-fragrance-retention-records-in-soap",
    "reviewing-supplier-claims-for-skin-and-body-fragrance",
    "recording-soap-batch-cut-and-trim-quantities",
    "comparing-body-care-discovery-sample-sets",
    "distinguishing-laundry-detergent-and-fabric-spray-fragrance-briefs",
    "recording-laundry-scent-before-and-after-drying",
    "comparing-liquid-and-powder-detergent-sample-records",
    "writing-a-laundry-fragrance-sourcing-brief-for-repeated-orders",
    "recording-textile-substrate-identity-in-fragrance-evaluations",
    "comparing-fragrance-colour-in-a-detergent-base-record",
    "planning-fragrance-supply-for-a-home-care-assortment",
    "comparing-home-care-fragrance-packaging-offers",
    "comparing-laundry-evaluation-assessor-records",
    "organizing-household-fragrance-sample-identifiers",
    "recording-home-fragrance-claim-boundaries",
    "checking-the-issuer-identity-on-fragrance-technical-documents",
    "separating-document-receipt-from-technical-acceptance",
    "mapping-fragrance-conformity-records-to-intended-use",
    "comparing-document-dates-and-revision-identifiers",
    "checking-a-technical-report-s-sample-identity",
    "reading-a-missing-measurement-in-a-product-record",
    "managing-fragrance-document-translations",
    "linking-a-cited-product-claim-to-an-evidence-revision",
    "distinguishing-manufacturer-and-distributor-document-roles",
    "reviewing-a-supplier-document-correction-request",
    "recording-expiry-and-recheck-dates-for-fragrance-records",
    "reading-a-bottle-drawing-for-procurement",
    "comparing-perfume-bottle-decoration-quotations",
    "distinguishing-primary-packaging-from-shipment-packaging",
    "planning-packaging-proof-approvals",
    "calculating-packaging-carton-unit-requirements",
    "comparing-packaging-insert-dimensions",
    "maintaining-approved-fragrance-artwork-file-references",
    "recording-packaging-supplier-sample-counts",
    "comparing-fragrance-packaging-kit-part-numbers",
    "distinguishing-nominal-capacity-from-recorded-net-fill",
    "comparing-shipping-carton-dimensions-and-gross-weight",
    "planning-a-fragrance-procurement-enquiry-by-project-stage",
    "comparing-quoted-fragrance-minimum-order-and-minimum-value",
    "separating-fragrance-sample-costs-from-production-quote-costs",
    "comparing-fragrance-quotations-with-different-validity-dates",
    "planning-wholesale-fragrance-replenishment-by-sku",
    "recording-split-supplier-quotations-for-mixed-fragrance-orders",
    "checking-order-acknowledgement-against-a-fragrance-request",
    "planning-quote-comparisons-across-delivery-destinations",
    "measuring-fragrance-purchase-price-differences-honestly",
    "planning-supplier-response-turnaround-records",
    "building-a-fragrance-sourcing-decision-scorecard",
    "recording-measurement-units-in-fragrance-batch-sheets",
    "separating-gross-tare-and-net-mass-observations",
    "comparing-fragrance-measurement-resolution-and-display-digits",
    "recording-missing-and-not-applicable-values-in-quality-sheets",
    "creating-a-fragrance-inspection-discrepancy-photograph-record",
    "recording-measured-versus-nominal-sample-quantities",
    "using-a-reference-specimen-in-a-fragrance-quality-review",
    "planning-a-fragrance-batch-record-handoff-between-teams",
    "recording-corrections-in-fragrance-laboratory-worksheets",
    "comparing-repeated-quality-observations-with-incomplete-data",
    "preparing-a-fragrance-root-cause-investigation-brief",
    "calculating-material-order-cost-before-freight",
    "comparing-per-pack-and-per-unit-fragrance-kit-costs",
    "allocating-a-shared-shipment-fee-across-matching-orders",
    "planning-a-fragrance-sample-conversion-follow-up-record",
    "comparing-fragrance-portfolio-assortment-cost-estimates",
    "calculating-simple-fragrance-ordering-variance",
    "building-a-fragrance-seasonal-demand-scenario",
    "estimating-fragrance-production-kit-capacity-by-limiting-part",
    "recording-fragrance-product-launch-evidence-milestones",
    "comparing-wholesale-sample-budget-scenarios",
    "organizing-distributor-quotation-line-records",
    "building-a-fragrance-purchasing-decision-log-for-management"
])

class EditorialCoverage(unittest.TestCase):
    def test_exact_source_counts_and_destination_set(self):
        self.assertEqual(len(EXPECTED_DESTINATIONS), 196)
        self.assertEqual(set(MARKET_GUIDES), EXPECTED_DESTINATIONS)
        self.assertEqual(len(NEW_MARKETS), 127)
        self.assertEqual(len(NEW_LEARNING), 144)
        self.assertEqual(len(GUIDE_CONTENT), 300)
        self.assertTrue(NEW_LEARNING <= set(GUIDE_CONTENT))
        self.assertEqual(sum(g["cluster"] == "Research protocols (proposed)"
                             for g in GUIDE_CONTENT.values()), 40)
        self.assertEqual(sum("worksheet" in g for g in GUIDE_CONTENT.values()), 46)
        related_paths = {f"/collections/{slug(group)}/{slug(child)}/"
                         for group, children in GROUPS.items() for child in children}
        questions, intros, sections = set(), set(), set()
        for code in sorted(NEW_MARKETS):
            with self.subTest(code=code):
                entry = MARKET_GUIDES[code]
                self.assertIn(entry["name"], entry["title"])
                self.assertNotIn(entry["intro"], intros)
                intros.add(entry["intro"])
                self.assertRegex(entry["currency"], r"^[A-Z]{3}$")
                self.assertIn("Reference currency: " + entry["currency"], entry["sections"][2][1])
                self.assertIn("not measured keywords", entry["sections"][1][1])
                self.assertIn(entry["related"], related_paths)
                self.assertIn(["Destination checklist", f"/international/{code}/"], entry["buying_links"])
                self.assertIn(["Request sourcing", f"/contact/?country={code}"], entry["buying_links"])
                self.assertGreaterEqual(len(entry["sources"]), 3)
                self.assertTrue(all(url.startswith("https://") for _, url in entry["sources"]))
                self.assertEqual(sum(h.endswith("?") for h, _ in entry["sections"]), 3)
                for h, body in entry["sections"]:
                    if h.endswith("?"):
                        key = code + "-" + slug(h)
                        self.assertNotIn(key, questions)
                        questions.add(key)
                        self.assertTrue(body)
        self.assertEqual(len(questions), 381)
        for key in sorted(NEW_LEARNING):
            with self.subTest(key=key):
                entry = GUIDE_CONTENT[key]
                self.assertEqual(slug(entry["title"]), key)
                self.assertNotIn(entry["intro"], intros)
                intros.add(entry["intro"])
                self.assertNotIn("faq", entry)
                self.assertNotIn("worksheet", entry)
                self.assertGreater(len(" ".join(b for _, b in entry["sections"]).split()), 80)
                for _, b in entry["sections"]:
                    self.assertNotIn(b, sections)
                    sections.add(b)
                self.assertEqual(len(entry["sources"]), 2)
                self.assertTrue(all(url.startswith("https://") for _, url in entry["sources"]))
                self.assertIn(entry["related"].split("/")[2], GUIDE_CONTENT)

    def test_all_new_pages_and_discovery_fail_closed(self):
        from app import app
        from global_discovery import countries
        import release
        from resource_center import research, questions
        paths = {"/market-guides/" + c + "/" for c in NEW_MARKETS}
        paths |= {"/learn/" + k + "/" for k in NEW_LEARNING}
        self.assertTrue(EXPECTED_DESTINATIONS <= {c["code"] for c in countries()})
        client = app.test_client()
        # Every source resolves in staging and carries its actual, unique page title.
        for path in sorted(paths):
            resp = client.get(path)
            with self.subTest(path=path):
                self.assertEqual(resp.status_code, 200)
                self.assertEqual(resp.headers["X-Robots-Tag"], "noindex, nofollow")
                self.assertIn(release.COPY[path]["title"], unescape(resp.get_data(as_text=True)))
        with patch.dict(os.environ, PUBLIC_SITE="1", PUBLIC_ORIGIN="https://localhost"), \
             patch.dict(release.MANIFEST["reviews"], {}, clear=True):
            self.assertFalse(list(research()))
            self.assertFalse(list(questions()))
            for path in sorted(paths):
                self.assertFalse(release.available(path))
                self.assertEqual(client.get(path).status_code, 404)
            self.assertEqual(client.get("/api/discovery/v1/guides").json["items"], [])
            # Exact-digest fixture approvals only: these do not edit the manifest.
            def approved(path):
                return dict(reviewer="CI fixture", date=date.today().isoformat(),
                            sha256=release.digest(release.COPY[path]))
            for path in paths:
                release.MANIFEST["reviews"][path] = approved(path)
            self.assertEqual({row["url"] for row in research()}, paths)
            release.MANIFEST["reviews"]["/faq/"] = approved("/faq/")
            new_country_q = [r for r in questions() if r["source"] in paths]
            self.assertEqual(len(new_country_q), 381)
            decoded = client.get("/api/discovery/v1/guides").json["items"]
            self.assertTrue({"https://localhost" + p for p in paths}
                            <= {r["url"] for r in decoded})
            for path in ("/market-guides/cn/", "/market-guides/kp/",
                         "/market-guides/va/", "/learn/" + sorted(NEW_LEARNING)[0] + "/"):
                self.assertEqual(client.get(path).status_code, 200)
            changed = "/market-guides/cn/"
            with patch.dict(release.COPY[changed], intro="Draft content changed"):
                self.assertFalse(release.available(changed))
                self.assertEqual(client.get(changed).status_code, 404)
                self.assertNotIn(changed, {r["url"] for r in research()})
                self.assertNotIn(changed, {r["source"] for r in questions()})
