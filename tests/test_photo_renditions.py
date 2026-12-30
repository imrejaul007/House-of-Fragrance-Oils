import io
import unittest
from unittest.mock import Mock
from PIL import Image
from images import WIDTHS, generate


class DisplayImages(unittest.TestCase):
    def render(self, source, **options):
        data = io.BytesIO()
        source.save(data, **options)
        db = Mock()
        generate(db, 34, data.getvalue())
        self.assertEqual(len(db.execute.call_args_list), len(WIDTHS))
        for size, call in zip(WIDTHS, db.execute.call_args_list):
            image_id, width, binary = call.args[1]
            self.assertEqual((image_id, width), (34, size))
            with Image.open(io.BytesIO(binary)) as result:
                self.assertEqual(result.format, "JPEG")
                self.assertEqual(result.mode, "RGB")
                self.assertLessEqual(max(result.size), size)
                yield result

    def test_alpha_and_indexed_png(self):
        for mode in ("RGBA", "P"):
            source = Image.new(mode, (320, 640))
            if mode == "P":
                source.info["transparency"] = 0
            for result in self.render(source, format="PNG"):
                self.assertGreater(min(result.getpixel((0, 0))), 250)

    def test_phone_orientation(self):
        exif = Image.Exif()
        exif[274] = 6
        for result in self.render(Image.new("RGB", (200, 100)), format="JPEG", exif=exif):
            self.assertGreater(result.height, result.width)
