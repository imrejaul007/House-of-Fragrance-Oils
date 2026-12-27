import copy
import unittest
from legacy_staging_guard import check_metadata, legacy_files

ROOT = "/opt/house-fragrance-oils"

def sample():
    return {"Config":{"Env":["STRIPE_TEST_KEY="],
        "Labels":{"com.docker.compose.project":"house-fragrance-oils",
                  "com.docker.compose.service":"app",
                  "com.docker.compose.project.working_dir":ROOT}},
        "State":{"Running":True},"Mounts":[],
        "NetworkSettings":{"Ports":{"8000/tcp":[{"HostIp":"127.0.0.1","HostPort":"8087"}]}}}

class LegacyStagingTests(unittest.TestCase):
    def test_known_shape(self):
        check_metadata(sample(),ROOT)
    def test_flags_rejected(self):
        for setting in ("PUBLIC_SITE=1","PUBLIC_SITE=0","ENABLE_DIRECT_OFFERS=1",
                        "STRIPE_LIVE_KEY=secret","STRIPE_TEST_KEY=duplicate"):
            with self.subTest(setting=setting):
                c=sample(); c["Config"]["Env"].append(setting)
                with self.assertRaises(ValueError): check_metadata(c,ROOT)
    def test_unknown_image_and_mount_rejected(self):
        for field in ("label","mount","port","state","path"):
            c=sample()
            if field=="label": c["Config"]["Labels"]["org.opencontainers.image.revision"]="unknown"
            if field=="mount": c["Mounts"]=[{}]
            if field=="port": c["NetworkSettings"]["Ports"]["8000/tcp"][0]["HostIp"]="0.0.0.0"
            if field=="state": c["State"]["Running"]=False
            if field=="path": c["Config"]["Labels"]["com.docker.compose.project.working_dir"]="/other"
            with self.subTest(field=field), self.assertRaises(ValueError): check_metadata(c,ROOT)
    def test_legacy_tree(self):
        names=["app.py","payments.py","publishing.py","static/a.css","templates/a.html","docs/a.md"]
        tree=b"".join(("100644 blob "+"a"*40+"\t"+p+"\x00").encode() for p in names)
        self.assertEqual(set(legacy_files(tree)),set(names[:-1]))
        with self.assertRaises(ValueError): legacy_files(tree.replace(b"100644 blob",b"120000 blob",1))
        with self.assertRaises(ValueError): legacy_files(b"")
