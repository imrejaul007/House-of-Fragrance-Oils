import unittest
from xml.etree import ElementTree
from jinja2 import Environment, FileSystemLoader
import house_media as media


class HouseMediaTest(unittest.TestCase):
    def test_sizes(self):
        for key in media.PACKS:
            self.assertEqual(media.pack_key(key), key)
            svg = media.illustration('Jasmine & <Amber> "Rose"', key)
            root = ElementTree.fromstring(svg)
            self.assertIn('Jasmine & <Amber>', root[0].text)
            self.assertIn("data:image/webp;base64,", svg)
            self.assertNotIn('<Amber>', svg)
        for label in ('2 kg', '10 × 12 ml', '500', '25 L', '5 g', 'kit 1 L', '100 ml + 50 ml', '0.5kg'):
            self.assertIsNone(media.pack_key(label))
        self.assertEqual(media.pack_key('1 kg'), '1kg')
        self.assertEqual(media.pack_key('1000 g'), '1kg')
        self.assertNotEqual(media.pack_key('1 kg'), media.pack_key('1 L'))
        self.assertEqual(media.pack_key('1000 ml'), '1l')
        self.assertEqual(media.pack_key('1 litre'), '1l')

    def test_media_files(self):
        designs = media.ALL_KITS + list(media.SUPPLIES.values()) + media.PACKAGING
        self.assertEqual(len(set(designs)), 15)
        for design in designs:
            self.assertEqual((media.ROOT / (design+'.webp')).read_bytes()[8:12], b'WEBP')
        self.assertEqual(media.collection_art('kits','perfume-making-kits'), ['perfume-making-kit'])
        self.assertEqual(media.collection_art('wax','beeswax'), [])

    def test_gallery(self):
        env = Environment(loader=FileSystemLoader(str(media.ROOT.parents[1]/'templates')), autoescape=True)
        env.tests['house_size'] = media.pack_key
        template = env.get_template('partials/house_packs.html')
        product = dict(name='Fig', dept='fragrance-oils', collection='woody')
        packs = [dict(id=1, pack_label='100 ml', sku='TEST'), dict(id=2, pack_label='1kg', sku='KG'), dict(id=3, pack_label='2kg', sku='OTHER')]
        result = template.render(product=product, variants=packs)
        self.assertIn('/pack-art/1.svg', result)
        self.assertIn('/pack-art/2.svg', result)
        self.assertNotIn('/pack-art/3.svg', result)
        product['collection'] = 'discovery-sets'
        self.assertNotIn('/pack-art/', template.render(product=product, variants=packs))
