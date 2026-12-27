import hashlib,io,tempfile,unittest,zipfile
from pathlib import Path
from master_package import unpack, EXTRA_NAMES

def example(csv_data=b"source_row,source_code,source_label\n1,id-1,Draft\n",extra=None):
    out=io.BytesIO()
    with zipfile.ZipFile(out,"w") as z:
        for n in EXTRA_NAMES: z.writestr(n,"private")
        z.writestr("master-s01-intake.csv",csv_data)
        if extra: z.writestr(extra,"bad")
    return out.getvalue()

class MasterPackageTests(unittest.TestCase):
    def check(self, raw, counts=(1,), digest=None):
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp)
            files=unpack(raw,dest,expected_sha=digest or hashlib.sha256(raw).hexdigest(),counts=counts)
            return files,[p.name for p in dest.iterdir()]
    def test_only_intake_materialized(self):
        files,names=self.check(example())
        self.assertEqual(files[0][0],"master-20261208-s01")
        self.assertEqual(names,["master-s01-intake.csv"])
    def test_checksum(self):
        with self.assertRaises(ValueError): self.check(example(),digest="0"*64)
    def test_traversal(self):
        with self.assertRaises(ValueError): self.check(example(extra="../unsafe"))
    def test_count_and_sequence(self):
        with self.assertRaises(ValueError): self.check(example(),counts=(2,))
        with self.assertRaises(ValueError): self.check(example(b"source_row,source_code,source_label\n2,id-2,Draft\n"))
    def test_reject_extra_fields(self):
        with self.assertRaises(ValueError): self.check(example(b"source_row,source_code,source_label,price\n1,id-1,Draft,1\n"))
