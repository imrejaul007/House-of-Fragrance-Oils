import unittest
from unittest.mock import patch
import deployment_capacity as cap

def space(dev, gib, inodes=100000):
    return dict(device=dev, available_bytes=gib * cap.GIB, free_inodes=inodes)

class DeploymentCapacity(unittest.TestCase):
    def test_new_database_budget(self):
        report=cap.evaluate(space(1,5),space(1,5))
        self.assertTrue(report["ready"])
        self.assertFalse(report["database_exists"])
        self.assertEqual(report["filesystems"][0]["required_bytes"],4*cap.GIB+512*cap.MIB)
        self.assertFalse(cap.evaluate(space(1,4),space(1,4))["ready"])

    def test_same_filesystem_aggregates_not_double_counts(self):
        db=dict(size_bytes=3*cap.GIB,space=space(1,20))
        report=cap.evaluate(space(1,18),space(1,19),db)
        row=report["filesystems"][0]
        self.assertEqual(len(report["filesystems"]),1)
        self.assertEqual(row["available_bytes"],18*cap.GIB)
        self.assertEqual(row["required_bytes"],16*cap.GIB)
        self.assertTrue(report["ready"])
        self.assertFalse(cap.evaluate(space(1,15),space(1,19),db)["ready"])

    def test_separate_destination_and_db_mount(self):
        db=dict(size_bytes=3*cap.GIB,space=space(3,5))
        report=cap.evaluate(space(1,10),space(2,4),db)
        self.assertEqual(len(report["filesystems"]),3)
        self.assertFalse(report["ready"]) # 3 GiB archive + reserve > 4 GiB
        self.assertTrue(cap.evaluate(space(1,10),space(2,5),db)["ready"])

    def test_backup_no_build_or_migration_budget(self):
        db=dict(size_bytes=3*cap.GIB,space=space(1,11))
        report=cap.evaluate(space(1,11),space(1,11),db,mode="backup")
        self.assertTrue(report["ready"])
        self.assertEqual(report["filesystems"][0]["required_bytes"],11*cap.GIB)
        self.assertEqual(set(report["filesystems"][0]["workloads"]),{"archive_allowance","isolated_restore_allowance"})

    def test_inodes_reserve_and_invalid_data(self):
        self.assertFalse(cap.evaluate(space(1,30,9999),space(2,30))["ready"])
        self.assertTrue(cap.evaluate(space(1,30,None),space(2,30))["ready"])
        self.assertFalse(cap.evaluate(space(1,30),space(2,30),reserve=31*cap.GIB)["ready"])
        with self.assertRaises(ValueError):cap.evaluate(space(1,30),space(2,30),reserve=0)
        with self.assertRaises(ValueError):cap.evaluate(space(1,30),space(2,30),mode="backup")
        with self.assertRaises(ValueError):cap.evaluate(space(1,-1),space(2,30))
        with self.assertRaises(ValueError):cap.evaluate(space(1,30),space(2,30),dict(size_bytes=0,space=space(1,30)))

    def test_remote_daemon_rejected_before_docker_info(self):
        with patch.dict("os.environ",{"DOCKER_HOST":"tcp://remote.example:2376","DOCKER_CONTEXT":""},clear=True),patch.object(cap,"command") as run:
            with self.assertRaises(RuntimeError):cap.local_docker_root()
            run.assert_not_called()

    def test_existing_volume_requires_correct_project_and_running_db(self):
        with patch.object(cap,"command",side_effect=[cap.VOLUME,"other-project"]):
            with self.assertRaises(RuntimeError):cap.database_observation()
        with patch.object(cap,"command",side_effect=[cap.VOLUME,cap.PROJECT,""]):
            with self.assertRaises(RuntimeError):cap.database_observation()
        with patch.object(cap,"command",return_value="other-volume"):
            self.assertIsNone(cap.database_observation())
