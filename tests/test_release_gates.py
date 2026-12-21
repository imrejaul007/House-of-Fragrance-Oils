import unittest
from release_gates import migration_status, classify_catalogue_issues


class MigrationStatusTests(unittest.TestCase):
    def test_exact_contiguous_history(self):
        report = migration_status([1, 2, 3], [1, 2, 3])
        self.assertTrue(report["ready"])
        self.assertEqual(report["missing"], [])
        self.assertEqual(report["unexpected"], [])

    def test_missing_and_extra_versions(self):
        report = migration_status([1, 2, 3], [1, 4])
        self.assertFalse(report["ready"])
        self.assertEqual(report["missing"], [2, 3])
        self.assertEqual(report["unexpected"], [4])

    def test_missing_registry_and_invalid_expected_sequence(self):
        self.assertFalse(migration_status([1], [], registry_present=False)["ready"])
        self.assertFalse(migration_status([1, 3], [1, 3])["ready"])
        self.assertFalse(migration_status([], [])["ready"])
        self.assertFalse(migration_status([1, 2], [2, 1])["ready"])


class CatalogueIssueTests(unittest.TestCase):
    def test_blockers_are_approved_product_flags_only(self):
        report = classify_catalogue_issues([
            {"issue": "Check IFRA", "records": 4, "approved_records": 1},
            {"issue": "Pack pricing", "records": 2, "approved_records": 2},
            {"issue": "Origin", "records": 5, "approved_records": 0},
            {"issue": "Failed application test", "records": 1, "approved_records": 1},
            {"issue": "No recorded stock", "records": 3, "approved_records": 2},
            {"issue": "Document due for renewal", "records": 1, "approved_records": 1},
        ])
        self.assertEqual([x["issue"] for x in report["blocking"]],
                         ["Pack pricing", "Check IFRA"])
        self.assertEqual(len(report["advisory"]), 3)
        self.assertEqual(report["blocking"][1]["approved_records"], 1)

    def test_empty_and_unknown_flags(self):
        self.assertEqual(classify_catalogue_issues([]),
                         {"blocking": [], "advisory": []})
        self.assertEqual(classify_catalogue_issues([
            {"issue": "Future review flag", "approved_records": 1}
        ])["blocking"], [])
