import os,unittest
from app import app
from launch_readiness import snapshot

@unittest.skipUnless(os.getenv("RUN_DB_TESTS")=="1" and os.getenv("PGDATABASE","").endswith("_test"),"disposable DB only")
class LaunchReadiness(unittest.TestCase):
    def test_readonly_snapshot(self):
        from manage import migrate
        from database import db
        migrate()
        with db() as c:
            c.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            result=snapshot(c)
        self.assertEqual(result["schema"]["actual"],result["schema"]["expected"])
        self.assertIn("seller_and_required_policy_review",result["code_gate_failures"])
        self.assertIn("private_master_intake",result["code_gate_failures"])
        self.assertEqual(result["counts"]["source_intakes"],0)
        self.assertEqual(result["counts"]["source_candidates"],0)
        self.assertEqual(result["content"]["learning"]["total"],300)
        self.assertEqual(result["content"]["markets"]["total"],196)
        self.assertEqual(result["content"]["projects"]["total"],100)
        self.assertEqual(result["content"]["localized_buying"]["total"],19)
        self.assertIn("external_acceptance_required",result)
        self.assertNotIn("STRIPE_LIVE_KEY",str(result))
        response=app.test_client().get("/staff/readiness/launch.json",base_url="https://localhost")
        self.assertEqual(response.status_code,302)

