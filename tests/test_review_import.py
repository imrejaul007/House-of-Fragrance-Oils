import csv
import io
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

import release
import review_inventory as register


class EditorialImport(unittest.TestCase):
    def setUp(self):
        self.state=patch.dict(release.MANIFEST,reviews={})
        self.state.start()
        self.addCleanup(self.state.stop)
        self.export()

    def export(self):
        buf=io.StringIO()
        register.export(buf)
        self.rows={row['path']:row for row in csv.DictReader(io.StringIO(buf.getvalue()))}
        self.first=self.row('/samples/')
        self.other=self.row('/market-guides/sg/')

    def row(self,path):
        return dict(self.rows[path],decision='approve',reviewer='Test reviewer',date=date.today().isoformat())

    def parse(self,*rows):
        buf=io.StringIO()
        writer=csv.DictWriter(buf,register.COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
        buf.seek(0)
        return register.proposed(buf)[0]

    def test_round_trip(self):
        updated=self.parse(self.first,self.other,self.rows['seller'])
        self.assertEqual(len(updated['reviews']),2)
        self.assertFalse(release.MANIFEST['reviews'])
        with patch.dict(release.MANIFEST,updated):
            self.assertTrue(release.review('/samples/'))
            with self.assertRaises(ValueError):
                self.parse(self.first)
            self.export()
            withdrawn=self.parse(dict(self.first,decision='withdraw'))
            self.assertEqual(list(withdrawn['reviews']),['/market-guides/sg/'])

    def test_reject_entire_batch(self):
        for change in (dict(path='unknown'),dict(sha256='changed'),dict(date='2999-01-01'),
                       dict(date=''),dict(reviewer=' '),dict(decision='publish'),dict(kind='seller')):
            with self.subTest(change=change),self.assertRaises(ValueError):
                self.parse(self.first,dict(self.other,**change))
        with self.assertRaises(ValueError):
            self.parse(self.first,self.first)
        with patch.dict(release.SELLER,email=''),self.assertRaises(ValueError):
            self.export()
            self.parse(self.row('seller'))
        self.assertFalse(release.MANIFEST['reviews'])

    def test_file_compare_and_replace(self):
        with tempfile.TemporaryDirectory() as folder:
            target=Path(folder)/'release.json'
            target.write_text(json.dumps(release.MANIFEST))
            updated=self.parse(self.first)
            register.save(target,updated)
            with self.assertRaises(ValueError):
                register.save(target,self.parse(self.other))
            self.assertEqual(json.loads(target.read_text()),updated)
            self.assertEqual(list(target.parent.iterdir()),[target])
