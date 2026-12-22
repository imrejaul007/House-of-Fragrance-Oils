import os
import unittest
from unittest.mock import patch

from jinja2 import Environment, FileSystemLoader, StrictUndefined
from content_library import GUIDE_CONTENT, COLLECTIONS
from taxonomy import GROUPS, slug
import pilot


class EditorialPilot(unittest.TestCase):
    def test_source_set_integrity(self):
        oils = pilot.OILS
        self.assertEqual(len(oils), 24)
        self.assertEqual(len(pilot.GROUPS), 2)
        self.assertCountEqual([r for g in pilot.groups() for r in g['members']], oils.keys())
        for g in pilot.groups():
            self.assertEqual(len(g['oils']), 12)
            brief = pilot.request_brief(g['key'])
            for item in g['oils']:
                self.assertIn(item['ref'], brief['request'])
                self.assertIn(item['name'], pilot.request_brief(item['ref'])['request'])
                self.assertIn(item['family'], GROUPS['Fragrance oils'])
                self.assertFalse({'sku','price','stock','ingredients'} & set(item))
        self.assertIsNone(pilot.request_brief('invalid'))

    def test_draft_import(self):
        rows = list(pilot.draft_rows())
        self.assertEqual(len({r['slug'] for r in rows}), 24)
        for r in rows:
            self.assertIn(r['collection'], [slug(n) for n in GROUPS['Fragrance oils']])
            self.assertNotIn('sku', r)

    def test_worksheets(self):
        env = Environment(loader=FileSystemLoader('templates'), autoescape=True)
        for items, count in ((GUIDE_CONTENT,26),(COLLECTIONS['collections'],8)):
            covered = [v for v in items.values() if 'worksheet' in v]
            self.assertEqual(len(covered), count)
            for v in covered:
                sheet = v['worksheet']
                self.assertTrue(all(len(r)==len(sheet['headers'])==3 for r in sheet['rows']))
                if 'sections' in v:
                    if v.get('cluster')=='Research protocols (proposed)':
                        self.assertIn('Publication gate',dict(v['sections']))
                        self.assertGreater(len(' '.join(p for _,p in v['sections']).split()),120)
                    else:
                        self.assertGreater(len(' '.join(p for _,p in v['sections']).split()),350)
                    self.assertEqual(len(sheet['fields']), 3)
                else:
                    self.assertEqual(len(v['questions']), 2)
                text = env.get_template('partials/worksheet.html').render(
                    sheet=sheet, approved_link=lambda _:False)
                self.assertNotIn('class="trial-next"',text)
                self.assertIn('scope="row"',text)

    def test_staging_cards(self):
        env = Environment(loader=FileSystemLoader('templates'), undefined=StrictUndefined, autoescape=True)
        html = env.get_template('partials/pilot.html').render(pilot_groups=pilot.groups())
        self.assertEqual(html.count('class="trial-card"'),24)
        self.assertEqual(html.count('/contact/?trial='),26)


@unittest.skipUnless(os.environ.get('RUN_DB_TESTS')=='1' and
                     os.environ.get('PGDATABASE','').endswith('_test'),'isolated PostgreSQL only')
class PilotIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from manage import migrate
        migrate()

    def test_private_pilot(self):
        from app import app
        client=app.test_client()
        for key in ('','candle/','fine/'):
            r=client.get('/pilot/'+key)
            self.assertEqual(r.status_code,200)
            self.assertIn('noindex',r.headers['X-Robots-Tag'])
        self.assertEqual(client.get('/pilot/bogus/').status_code,404)
        self.assertIn(b'TRIAL-01',client.get('/contact/?trial=candle').data)
        self.assertEqual(client.get('/staff/readiness/phase-one.json').status_code,302)
        with patch.dict(os.environ,PUBLIC_SITE='1',PUBLIC_ORIGIN='https://localhost'):
            self.assertEqual(client.get('/pilot/').status_code,404)
            self.assertNotIn(b'TRIAL-01',client.get('/contact/?trial=candle').data)

    def test_scoped_outcomes_and_expiry(self):
        from database import db
        import catalog, uuid
        key='trial-'+uuid.uuid4().hex
        with db() as c:
            try:
                p=c.execute("""INSERT INTO products(slug,name,collection_id,state,description)
                    VALUES (%s,%s,(SELECT id FROM collections WHERE slug='floral' LIMIT 1),
                    'approved','Isolated test') RETURNING id""",(key,key)).fetchone()['id']
                d=c.execute("""INSERT INTO documents(product_id,kind,revision,issuer,storage_key,sha256,content,verified_at)
                    VALUES(%s,'TEST','1','Fixture','fixture.pdf',%s,%s,now()) RETURNING id""",
                    (p,'e'*64,b'%PDF-1.4 CI only')).fetchone()['id']
                for use,outcome in [('Wax','failed'),('Spray','passed'),('Soap','inconclusive')]:
                    c.execute("""INSERT INTO application_tests(product_id,application,method,result,
                        evidence_document_id,approved_at,outcome,substrate)
                        VALUES (%s,%s,'Example','Observation',%s,now(),%s,'Test base')""",(p,use,d,outcome))
                self.assertFalse(catalog.search(c,key,application='Wax',outcome='passed'))
                self.assertTrue(catalog.search(c,key,application='Wax',outcome='failed'))
                self.assertTrue(catalog.search(c,key,application='Spray',outcome='passed'))
                c.execute("UPDATE documents SET expires_on=current_date-1 WHERE id=%s",(d,))
                self.assertFalse(catalog.search(c,key,outcome='passed'))
            finally:
                c.rollback()

    def test_ten_enquiries_and_mail_recovery(self):
        from database import db
        import phase_one,notify_enquiries,uuid
        from datetime import datetime, timezone
        # Use future-dated fixtures to exclude all other test enquiries.
        since=datetime(2098,1,1,tzinfo=timezone.utc)
        ids=[uuid.uuid4() for _ in range(10)]
        try:
            with db() as c:
                for eid in ids:
                    c.execute("""INSERT INTO enquiries(id,name,email,country,request,created_at)
                      VALUES(%s,'Fixture','pilot@example.invalid','CI','Test',%s)""",(eid,since))
                self.assertEqual(c.execute("SELECT count(*) AS n FROM enquiries WHERE id=ANY(%s)",(ids,)).fetchone()['n'],10)
                self.assertIn('weekly',phase_one.snapshot(c))
                list(phase_one.pack_records(c))
            with patch.dict(os.environ,SOURCING_INBOX='staff@example.invalid'), patch('notify_enquiries.send_email') as mail:
                mail.side_effect=OSError('simulated delivery failure')
                with self.assertRaises(OSError):
                    notify_enquiries.deliver('staff',since)
                mail.side_effect=None
                for _ in ids:
                    self.assertTrue(notify_enquiries.deliver('staff',since))
                self.assertFalse(notify_enquiries.deliver('staff',since))
                self.assertEqual(mail.call_count,11)
            with db() as c:
                self.assertEqual(c.execute("""SELECT count(*) AS n FROM enquiries
                    WHERE id=ANY(%s) AND staff_notified_at IS NOT NULL""",(ids,)).fetchone()['n'],10)
        finally:
            with db() as c:
                c.execute('DELETE FROM enquiries WHERE id=ANY(%s)',(ids,))
