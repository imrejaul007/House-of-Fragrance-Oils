import os,unittest
from unittest.mock import patch
import psycopg
from manage import migrate
from runtime_role import provision,ROLE
@unittest.skipUnless(os.environ.get("RUN_DB_TESTS")=="1" and os.environ.get("PGDATABASE","").endswith("_test"),"requires isolated CI DB")
class RuntimePermissions(unittest.TestCase):
    def test_runtime_has_data_not_schema_privileges(self):
        migrate()
        password='disposable_test_only_very_long_runtime_password'
        with patch.dict(os.environ,{'RUNTIME_DB_PASSWORD':password}):provision()
        with psycopg.connect(user=ROLE,password=password) as c:
            self.assertGreaterEqual(c.execute("SELECT count(*) FROM collections").fetchone()[0],62)
            self.assertFalse(c.execute("SELECT has_table_privilege(current_user,'staff','INSERT')").fetchone()[0])
            self.assertFalse(c.execute("SELECT has_table_privilege(current_user,'audit_events','UPDATE')").fetchone()[0])
            self.assertFalse(c.execute("SELECT has_schema_privilege(current_user,'public','CREATE')").fetchone()[0])
            self.assertTrue(c.execute("SELECT has_table_privilege(current_user,'product_collections','DELETE')").fetchone()[0])
            self.assertFalse(c.execute("SELECT has_table_privilege(current_user,'products','DELETE')").fetchone()[0])
            self.assertTrue(c.execute("SELECT has_table_privilege(current_user,'enquiries','INSERT')").fetchone()[0])
