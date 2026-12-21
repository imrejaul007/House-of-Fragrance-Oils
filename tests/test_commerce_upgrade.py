"""Protect the new catalogue hierarchy and prevent protocol/result confusion."""
import unittest
from pathlib import Path
from content_library import GUIDE_CONTENT

class CommerceUpgrade(unittest.TestCase):
    def test_home_shop_first(self):
        home=(Path(__file__).resolve().parents[1]/"templates/partials/store_home.html").read_text()
        self.assertIn('href="/shop/">Shop the catalog',home)
        self.assertLess(home.index("Shop by department"),home.index("Find your scent family"))
        self.assertLess(home.index("Recently added materials"),home.index("Project checklists"))
        self.assertIn("{% if featured %}",home)

    def test_research_protocols_are_not_results(self):
        rows=[g for g in GUIDE_CONTENT.values() if g["cluster"]=="Research protocols (proposed)"]
        self.assertEqual(len(rows),12)
        for row in rows:
            self.assertIn("no experiments or results are claimed",row["intro"])
            self.assertIn("Publication gate",dict(row["sections"]))
            self.assertTrue(row["sources"])
            self.assertTrue(row["worksheet"]["fields"])
