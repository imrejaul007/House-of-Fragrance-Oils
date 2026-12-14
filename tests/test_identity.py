import os,unittest,time,uuid
from unittest.mock import patch
import psycopg
from werkzeug.security import generate_password_hash
from app import app
from manage import migrate
from identity import totp
class TotpTest(unittest.TestCase):
    def test_rfc_vector(self):
        self.assertEqual(totp('GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ',1),'287082')
@unittest.skipUnless(os.environ.get("RUN_DB_TESTS")=="1" and os.environ.get("PGDATABASE","").endswith("_test"),"disposable DB only")
class IdentityTest(unittest.TestCase):
    def test_email_and_reset(self):
        migrate();app.config['TESTING']=True
        email=uuid.uuid4().hex+'@example.invalid'
        client=app.test_client()
        def get(path):return client.get(path,base_url='https://localhost')
        def post(path,data):
            with client.session_transaction() as s:data={**data,'csrf':s['ops_csrf']}
            return client.post(path,data=data,base_url='https://localhost')
        get('/account/')
        self.assertEqual(post('/account/',{'mode':'register','email':email,'name':'CI','password':'unverified-password-123'}).status_code,302)
        get('/account/security/')
        with patch.dict(os.environ,{'SMTP_HOST':'test.invalid','SMTP_FROM':'ci@example.invalid'}),patch('identity.send_email') as mail:
            self.assertEqual(post('/account/security/',{'purpose':'verify','action':'request','email':email}).status_code,200)
            code=mail.call_args.args[2].split('code is ')[1].split('.')[0]
            self.assertEqual(post('/account/security/',{'purpose':'verify','action':'complete','email':email,'code':code,'password':'owner-password-123'}).status_code,200)
            get('/account/')
            self.assertEqual(post('/account/',{'mode':'login','email':email,'password':'unverified-password-123'}).status_code,400)
            self.assertEqual(post('/account/',{'mode':'login','email':email,'password':'owner-password-123'}).status_code,302)
            get('/account/security/')
            self.assertEqual(post('/account/security/',{'purpose':'reset','action':'request','email':email}).status_code,200)
            code=mail.call_args.args[2].split('code is ')[1].split('.')[0]
            self.assertEqual(post('/account/security/',{'purpose':'reset','action':'complete','email':email,'code':code,'password':'new-owner-password-123'}).status_code,200)
            get('/account/security/')
            self.assertEqual(post('/account/security/',{'purpose':'reset','action':'complete','email':email,'code':code,'password':'different-password-123'}).status_code,400)
    def test_mfa_replay(self):
        migrate();email=uuid.uuid4().hex+'@example.invalid';secret='GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ';password='ci-only-password-123'
        with psycopg.connect() as c:
            sid=c.execute('INSERT INTO staff(email,password_hash) VALUES(%s,%s) RETURNING id',(email,generate_password_hash(password))).fetchone()[0]
            c.execute('INSERT INTO staff_mfa(staff_id,secret) VALUES(%s,%s)',(sid,secret))
        def login(code):
            client=app.test_client();client.get('/staff/login/',base_url='https://localhost')
            with client.session_transaction() as s:token=s['ops_csrf']
            return client.post('/staff/login/',data={'csrf':token,'email':email,'password':password,'otp':code},base_url='https://localhost')
        code=totp(secret,int(time.time())//30)
        self.assertEqual(login(code).status_code,302)
        self.assertEqual(login(code).status_code,401)
