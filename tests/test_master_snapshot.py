import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock
from master_snapshot import COUNTS, prepare, import_snapshot


class MasterSnapshotTest(unittest.TestCase):
    def test_unreviewed_bytes_rejected_before_extraction(self):
        with tempfile.TemporaryDirectory() as folder:
            archive = Path(folder) / "wrong.zip"
            archive.write_bytes(b"not the reviewed master")
            with self.assertRaisesRegex(ValueError, "Archive"):
                prepare(archive, folder)
            self.assertEqual(list(Path(folder).iterdir()), [archive])

    def test_preview_never_applies(self):
        db = MagicMock()
        with patch("master_snapshot.intake_set") as intake:
            import_snapshot(db, [])
            intake.assert_called_once_with(db, [], 14086, False)
            self.assertIn("READ ONLY", db.execute.call_args.args[0])

    def test_failed_readback_aborts_transaction(self):
        db = MagicMock()
        sources = [(str(i), None, n) for i, n in enumerate(COUNTS)]
        with patch("master_snapshot.intake_set"), patch("master_snapshot.source_summary", side_effect=ValueError):
            with self.assertRaises(ValueError):
                import_snapshot(db, sources, True)
            self.assertIs(db.transaction.return_value.__exit__.call_args.args[0], ValueError)
