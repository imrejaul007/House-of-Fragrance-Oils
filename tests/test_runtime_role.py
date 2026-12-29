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
            self.assertTrue(c.execute("SELECT has_table_privilege(current_user,'document_supersessions','INSERT')").fetchone()[0])
            self.assertFalse(c.execute("SELECT has_table_privilege(current_user,'document_supersessions','UPDATE')").fetchone()[0])
            self.assertFalse(c.execute("SELECT has_table_privilege(current_user,'document_supersessions','DELETE')").fetchone()[0])
            self.assertIsNotNone(c.execute("SELECT * FROM source_unit_totals").fetchone())
            for table in ('source_intakes','source_candidates','source_candidate_links','source_unit_basis','source_unit_confirmations'):
                for action in ('SELECT','INSERT','UPDATE','DELETE'):
                    self.assertFalse(c.execute("SELECT has_table_privilege(current_user,%s,%s)",(table,action)).fetchone()[0])
            self.assertFalse(c.execute("SELECT has_schema_privilege(current_user,'public','CREATE')").fetchone()[0])
            self.assertTrue(c.execute("SELECT has_table_privilege(current_user,'product_collections','DELETE')").fetchone()[0])
            self.assertTrue(c.execute("SELECT has_table_privilege(current_user,'formulas','DELETE')").fetchone()[0])
            self.assertTrue(c.execute("SELECT has_table_privilege(current_user,'formula_versions','DELETE')").fetchone()[0])
            self.assertFalse(c.execute("SELECT has_table_privilege(current_user,'products','DELETE')").fetchone()[0])
            self.assertTrue(c.execute("SELECT has_table_privilege(current_user,'enquiries','INSERT')").fetchone()[0])
        # Execute the worker queries as the actual least-privilege user. Even an
        # empty query fails if it tries to lock an append-only table for update.
        from datetime import datetime,timezone
        from psycopg.rows import dict_row
        from notify_enquiries import deliver_message,deliver_quote,deliver_stock,deliver
        def runtime_db():
            return psycopg.connect(user=ROLE,password=password,row_factory=dict_row)
        since=datetime(2099,1,1,tzinfo=timezone.utc)
        with patch('notify_enquiries.db',runtime_db),patch('notify_enquiries.send_email') as mail:
            for handler in (deliver_message,deliver_quote,deliver_stock):
                self.assertFalse(handler(since))
            for target in ('staff','buyer'):
                self.assertFalse(deliver(target,since))
            mail.assert_not_called()
