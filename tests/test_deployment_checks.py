import unittest
from deployment_checks import evaluate, bindings


class DeploymentChecks(unittest.TestCase):
    def setUp(self):
        self.sha = "a" * 40
        self.app = {"revision": self.sha, "running": True,
                    "ports": {"8000/tcp": [{"HostIp": "127.0.0.1", "HostPort": "8087"}]}}
        self.database = {"running": True, "ports": {"5432/tcp": None}}
        self.runtime = {"database": "house_fragrance_oils", "role": "house_fragrance_runtime",
                        "restricted_role": True, "schema_ready": True, "health_ready": True,
                        "staging_mode": True, "live_flags_disabled": True}

    def check(self):
        return evaluate(self.sha, self.app, self.database, self.runtime)

    def test_verified_staging(self):
        self.assertEqual(self.check(), [])
        self.assertEqual(bindings(None), [])

    def test_image_identity_and_public_ports(self):
        self.app["revision"] = "unknown"
        self.app["ports"]["8000/tcp"][0]["HostIp"] = "0.0.0.0"
        self.database["ports"]["5432/tcp"] = [{"HostIp": "127.0.0.1"}]
        self.assertEqual(set(self.check()), {"app_image_revision_mismatch",
            "app_not_loopback_only", "database_published_ports"})

    def test_unpublished_app_port(self):
        self.app["ports"] = {}
        self.assertIn("app_not_loopback_only", self.check())

    def test_runtime_failures(self):
        self.runtime.update(role="house_fragrance", restricted_role=False,
            schema_ready=False, health_ready=False, staging_mode=False,
            live_flags_disabled=False)
        self.assertEqual(set(self.check()), {"database_identity", "runtime_role_privilege",
            "migration_history", "application_health", "public_or_unknown_release_mode",
            "live_commerce_flags"})

    def test_stopped_containers_and_missing_runtime(self):
        self.app["running"] = False
        self.runtime.clear()
        self.assertIn("container_not_running", self.check())
        self.assertIn("migration_history", self.check())


if __name__ == "__main__":
    unittest.main()
