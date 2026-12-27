import csv,hashlib,io,tempfile,unittest,zipfile
from pathlib import Path
from master_package import unpack, EXTRA_NAMES, legacy_review_summary, LEGACY_FIELDS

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

class LegacyReviewTests(unittest.TestCase):
    def archive(self, rows, fields=LEGACY_FIELDS):
        data=io.StringIO(newline="")
        writer=csv.DictWriter(data,fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
        out=io.BytesIO()
        with zipfile.ZipFile(out,"w") as z:
            z.writestr("legacy-751-reconciliation.csv",data.getvalue())
        return out.getvalue()

    def summary(self, raw, count=1):
        return legacy_review_summary(raw,expected_sha=hashlib.sha256(raw).hexdigest(),expected_count=count)

    def test_aggregate_no_private_identity(self):
        raw=self.archive([dict(legacy_snapshot="private-snapshot",legacy_source_row="1",legacy_source_code="private-code",
            legacy_source_label="private-label",review_status="NAME_ONLY_REVIEW")])
        result=self.summary(raw)
        self.assertEqual(result["review_status_counts"]["NAME_ONLY_REVIEW"],1)
        self.assertEqual(result["missing_evidence_counts"]["photo_evidence_reference"],1)
        self.assertEqual(result["publications"],0)
        self.assertNotIn("private-code",str(result))
        self.assertNotIn("private-label",str(result))
        with self.assertRaises(ValueError): self.summary(raw,count=2)
        with self.assertRaises(ValueError): legacy_review_summary(raw,expected_sha="0"*64,expected_count=1)

    def test_reject_duplicate_and_unknown_state(self):
        row=dict(legacy_snapshot="s",legacy_source_row="1",legacy_source_code="a",review_status="NO_EXACT_MATCH")
        with self.assertRaises(ValueError): self.summary(self.archive([row,row]),count=2)
        with self.assertRaises(ValueError): self.summary(self.archive([dict(row,review_status="APPROVED")]))

