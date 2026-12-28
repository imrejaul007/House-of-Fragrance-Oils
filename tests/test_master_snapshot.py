import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock
from master_snapshot import COUNTS, prepare, import_snapshot, resolve_snapshots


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
        with patch("master_snapshot.resolve_snapshots", return_value=sources), patch("master_snapshot.intake_set"), patch("master_snapshot.source_summary", side_effect=ValueError):
            with self.assertRaises(ValueError):
                import_snapshot(db, sources, True)
            self.assertIs(db.transaction.return_value.__exit__.call_args.args[0], ValueError)

    @patch("master_snapshot.parse", return_value=([(1, "T1", "Test")], "abc"))
    def test_legacy_reference_is_reused(self, parse_file):
        db = MagicMock()
        db.execute.return_value.fetchall.return_value = [("legacy", "abc", 1)]
        self.assertEqual(resolve_snapshots(db, [("new", "input", 1)]), [("legacy", "input", 1)])

    @patch("master_snapshot.parse", return_value=([(1, "T1", "Test")], "abc"))
    def test_ambiguous_or_changed_sources_are_blocked(self, parse_file):
        db = MagicMock()
        for rows in [[("new", "other", 1)], [("old", "abc", 1), ("new", "abc", 1)]]:
            db.execute.return_value.fetchall.return_value = rows
            with self.assertRaises(ValueError):
                resolve_snapshots(db, [("new", "input", 1)])
