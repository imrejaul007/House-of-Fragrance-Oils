"""Source-level brand asset checks, independent of the database."""
import re
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]


def luminance(color):
    rgb = [int(color[i:i+2], 16) / 255 for i in (1, 3, 5)]
    channels = [c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4 for c in rgb]
    return sum(c * w for c, w in zip(channels, (.2126, .7152, .0722)))


def contrast(a, b):
    low, high = sorted((luminance(a), luminance(b)))
    return (high + .05) / (low + .05)


class BrandSystem(unittest.TestCase):
    def setUp(self):
        self.css = (ROOT / "static/brand/tokens.css").read_text()
        self.palette = dict(re.findall(r"--hfo-([a-z-]+):\s*(#[0-9a-f]{6});", self.css))

    def test_text_contrast(self):
        for fg, bg in (("ink", "paper"), ("ink", "ivory"), ("ink", "sage"),
                       ("muted", "paper"), ("muted", "sage"), ("muted", "hero"),
                       ("brass", "paper"), ("brass", "sage"), ("paper", "forest"),
                       ("paper", "brass")):
            with self.subTest(fg=fg, bg=bg):
                self.assertGreaterEqual(contrast(self.palette[fg], self.palette[bg]), 4.5)
        self.assertGreaterEqual(contrast(self.palette["field-border"], self.palette["paper"]), 3)

    def test_public_templates_use_shared_tokens(self):
        for name in ("page", "maker", "localized", "operations"):
            html = (ROOT / "templates" / (name + ".html")).read_text()
            self.assertEqual(html.count("/static/brand/tokens.css"), 1)
            self.assertLess(html.index("/static/brand/tokens.css"),
                            html.index("/static/storefront.css"))
        for name in ("storefront.css", "atelier.css"):
            css = (ROOT / "static" / name).read_text()
            self.assertIsNone(re.search(r"--(?:brand|ink|muted|accent|paper|soft|line):", css))

    def test_mark_variants_keep_original_shape(self):
        original = (ROOT / "static/atelier/mark.svg").read_text()
        for name, color in (("mark-forest", "#492033"), ("mark-reverse", "#ffffff")):
            svg = (ROOT / "static/brand" / (name + ".svg")).read_text()
            self.assertEqual(svg, original.replace("#ba7441", color))
            ET.fromstring(svg)

    def test_packaging_proofs_stay_private_and_marked(self):
        proofs = sorted((ROOT / "docs/brand").glob("*.svg"))
        self.assertEqual(len(proofs), 4)
        for path in proofs:
            data = path.read_text()
            svg = ET.fromstring(data)
            self.assertTrue(svg.get("width").endswith("mm"))
            self.assertTrue(svg.get("height").endswith("mm"))
            self.assertIn("DESIGN PROOF — NOT FOR SALE", data)
            self.assertNotIn("<script", data.lower())
            self.assertFalse((ROOT / "static/brand" / path.name).exists())

    def test_print_uses_mark_without_removing_disclaimer(self):
        html = (ROOT / "templates/quote_print.html").read_text()
        self.assertIn("/static/brand/mark-forest.svg", html)
        self.assertIn("Not a tax invoice, payment receipt or proof of dispatch.", html)


if __name__ == "__main__":
    unittest.main()

