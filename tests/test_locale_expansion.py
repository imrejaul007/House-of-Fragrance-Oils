"""Locale pack parity and public editorial boundary for the six added languages."""
from datetime import date
import os
import unittest
from unittest.mock import patch
from app import app
from localization import LOCALES, LABELS as PRODUCT_LABELS
from content_library import LOCALIZED_BUYING, read
import release

NEW=('tr','nl','ko','th','vi','id')

class LocaleExpansion(unittest.TestCase):
    def test_locale_packs(self):
        self.assertEqual(len(LOCALES),19)
        self.assertEqual(set(PRODUCT_LABELS),set(LOCALES))
        self.assertEqual(set(LOCALES),set(LOCALIZED_BUYING))
        enquiry=read('enquiry_labels.json')
        basket=read('basket_labels.json')
        self.assertEqual(set(enquiry),{'en',*LOCALES})
        self.assertEqual(set(basket),{'en',*LOCALES})
        client=app.test_client()
        for locale in NEW:
            with self.subTest(locale=locale):
                self.assertEqual(len(LOCALES[locale]),8)
                self.assertEqual(len(PRODUCT_LABELS[locale]),5)
                self.assertEqual(set(enquiry[locale]),set(enquiry['en']))
                self.assertEqual(set(basket[locale]),set(basket['en']))
                self.assertEqual(len(LOCALIZED_BUYING[locale]['sections']),6)
                self.assertTrue(all(v.strip() for v in enquiry[locale].values()))
                self.assertTrue(all(v.strip() for v in basket[locale].values()))
                self.assertEqual(client.get('/l/'+locale+'/buying-guide/').status_code,200)
                self.assertIn(enquiry[locale]['heading'].encode(),client.get('/contact/?lang='+locale).data)

    def test_release_boundary_and_exact_digest(self):
        client=app.test_client()
        with patch.dict(os.environ,PUBLIC_SITE='1',PUBLIC_ORIGIN='https://localhost'),patch.dict(release.MANIFEST['reviews'],{},clear=True):
            for locale in NEW:
                path='/l/'+locale+'/buying-guide/'
                self.assertEqual(client.get(path).status_code,404)
                release.MANIFEST['reviews'][path]=dict(reviewer='CI fixture',date=date.today().isoformat(),sha256=release.digest(release.COPY[path]))
                self.assertEqual(client.get(path).status_code,200)
                with patch.dict(LOCALIZED_BUYING[locale],intro='draft revision'):
                    self.assertEqual(client.get(path).status_code,404)
