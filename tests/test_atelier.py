"""Navigation, publishing and artwork regression checks."""
from pathlib import Path
import os
import unittest
from unittest.mock import patch

from PIL import Image
from app import app, SCENTS, note_art
from taxonomy import GROUPS, slug
from verify_public import Page
import pilot
import catalog

class Storefront(unittest.TestCase):
    def test_public_artwork(self):
        root=Path(__file__).resolve().parents[1]/'static'/'atelier'
        self.assertEqual(len(SCENTS),9)
        for key in [*SCENTS,*(slug(g) for g in GROUPS),*(ref.lower() for ref in pilot.OILS),
                    'citrus-studio-720','citrus-studio-1440','blotters']:
            with Image.open(root/(key+'.webp')) as image:
                image.verify()
        with Image.open(root/'share.jpg') as image:
            self.assertEqual(image.size,(1200,630))

    def test_scent_art_uses_exact_terms(self):
        self.assertEqual(note_art('Rose, tea rose, ROSE'),['trial-15','trial-16'])
        self.assertEqual(note_art('Rosewood, caramel, floral accord'),[])
        self.assertEqual(note_art(None),[])

    def test_directory_and_schema(self):
        with patch.dict(os.environ,PUBLIC_SITE='1',PUBLIC_ORIGIN='https://localhost'), patch('app.db'):
            client=app.test_client()
            for group,children in GROUPS.items():
                root='/collections/'+slug(group)+'/'
                html=client.get(root,base_url='https://localhost').get_data(as_text=True)
                page=Page()
                page.feed(html)
                self.assertEqual(page.h1,1)
                self.assertEqual(page.canonicals,['https://localhost'+root])
                schema=next(s for s in page.schemas if s['@type']=='CollectionPage')
                entries=schema['mainEntity']['itemListElement']
                self.assertEqual([item['name'] for item in entries],children)
                for child in children:
                    self.assertIn('href="'+root+slug(child)+'/"',html)
                self.assertTrue(any(s['@type']=='BreadcrumbList' for s in page.schemas))
                self.assertEqual(page.social_images,['https://localhost/static/atelier/share.jpg'])
                self.assertNotIn('/pilot/',html)

    def test_collection_brief(self):
        client=app.test_client()
        response=client.get('/contact/?collection=/collections/fragrance-oils/floral/')
        self.assertIn(b'availability for Floral.',response.data)
        self.assertNotIn(b'unknown-category',client.get('/contact/?collection=unknown-category').data)

    def test_no_offer_or_synthetic_photo(self):
        with patch.dict(os.environ,PUBLIC_ORIGIN='https://localhost'):
            item=catalog.schema(dict(name='Example',slug='example',description='Fixture',
                                    fragrance_family='Floral',notes_top='Rose'),
                                dict(images=[],variants=[],total=0),'/products/example/')
        self.assertEqual(item['additionalProperty'][1]['value'],'Rose')
        for field in ('image','offers','aggregateRating'):
            self.assertNotIn(field,item)
