import csv,io,os,uuid,unittest
from app import app
from readiness import catalogue_filter,write_catalogue_csv

class CatalogueCsv(unittest.TestCase):
    def test_spreadsheet_safety_and_validation(self):
        out=io.StringIO(newline='')
        write_catalogue_csv(out,[dict(id=1,slug='sample',name='=SUM(1,2)',department='fragrance-oils',collection='Floral',state='draft',gaps=['Description','Origin'])])
        row=list(csv.DictReader(io.StringIO(out.getvalue())))[0]
        self.assertEqual(row['name'],"'=SUM(1,2)")
        self.assertEqual(row['gaps'],'Description | Origin')
        with self.assertRaises(ValueError):catalogue_filter(department='unknown')
        with self.assertRaises(ValueError):catalogue_filter(state='archived')

@unittest.skipUnless(os.getenv("RUN_DB_TESTS")=="1" and os.getenv("PGDATABASE","").endswith("_test"),"disposable database only")
class CatalogueRegister(unittest.TestCase):
    def test_staff_export_and_summary(self):
        from database import db
        from manage import migrate
        migrate()
        key=uuid.uuid4().hex
        with db() as c:
            sid=c.execute("INSERT INTO staff(email,password_hash) VALUES(%s,'fixture') RETURNING id",(key+"@example.invalid",)).fetchone()['id']
            pid=c.execute("""INSERT INTO products(slug,name,state,collection_id)
                VALUES(%s,%s,'draft',(SELECT id FROM collections WHERE slug='floral' LIMIT 1)) RETURNING id""",(key,'='+key)).fetchone()['id']
        guest=app.test_client()
        self.assertEqual(guest.get('/staff/readiness/catalogue.csv',base_url='https://localhost').status_code,302)
        with guest.session_transaction() as s:s.update(staff=sid,ops_csrf='test-token')
        path='/staff/readiness/catalogue.csv?q='+key+'&department=fragrance-oils&state=draft'
        res=guest.get(path,base_url='https://localhost')
        self.assertEqual(res.status_code,200)
        self.assertIn('no-store',res.headers['Cache-Control'])
        rows=list(csv.DictReader(io.StringIO(res.data.decode('utf-8-sig'))))
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['slug'],key)
        self.assertEqual(rows[0]['name'],"'="+key)
        self.assertIn('Check IFRA',rows[0]['gaps'])
        self.assertEqual(len(list(csv.DictReader(io.StringIO(guest.get(path+'&after='+str(pid),base_url='https://localhost').data.decode('utf-8-sig'))))),0)
        self.assertEqual(guest.get('/staff/readiness/catalogue.csv?after=-1',base_url='https://localhost').status_code,400)
        html=guest.get('/staff/readiness/?q='+key+'&state=draft',base_url='https://localhost')
        self.assertEqual(html.status_code,200)
        self.assertIn(b'Gap breakdown',html.data)
        self.assertIn(key.encode(),html.data)
        self.assertEqual(guest.get('/staff/readiness/?department=unknown',base_url='https://localhost').status_code,400)
        with db() as c:c.execute("UPDATE products SET state='archived' WHERE id=%s",(pid,))
