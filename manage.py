import argparse, csv, getpass, hashlib, re, base64, secrets
from werkzeug.security import generate_password_hash
from pathlib import Path
import psycopg
from taxonomy import GROUPS, slug

def migrate():
    with psycopg.connect() as c:
        c.execute('SELECT pg_advisory_xact_lock(812764321)')
        for migration in sorted(Path('db').glob('*.sql')):
            c.execute(migration.read_text())
        for group, items in GROUPS.items():
            row=c.execute("INSERT INTO departments(slug,name) VALUES(%s,%s) ON CONFLICT(slug) DO UPDATE SET name=excluded.name RETURNING id",(slug(group),group)).fetchone()
            for item in items:
                c.execute("INSERT INTO collections(department_id,slug,name) VALUES(%s,%s,%s) ON CONFLICT(department_id,slug) DO UPDATE SET name=excluded.name",(row[0],slug(item),item))
    print("Migration and taxonomy applied")

def enquiries():
    with psycopg.connect() as c:
        for row in c.execute("SELECT id,created_at,status,country FROM enquiries ORDER BY created_at DESC LIMIT 100"):
            print(*row,sep=" | ")

def staff_create(email):
    email=email.strip().lower()
    password=getpass.getpass('New staff password: ')
    if len(password)<14 or len(password)>128 or '@' not in email or len(email)>254:
        raise SystemExit('Invalid email or password (14-128 chars)')
    with psycopg.connect() as c:
        c.execute("INSERT INTO staff(email,password_hash) VALUES(%s,%s)",(email,generate_password_hash(password)))
    print('Staff created')

def import_catalog(filename):
    # All imports are drafts; do not overwrite approved products.
    with open(filename,newline='',encoding='utf-8-sig') as f, psycopg.connect() as c:
        for row in csv.DictReader(f):
            key=row['slug'].strip()
            name=row['name'].strip()
            if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*',key) or not name or len(key)>120 or len(name)>200:
                raise ValueError('Invalid slug or name')
            co=c.execute("SELECT co.id FROM collections co JOIN departments d ON d.id=co.department_id WHERE d.slug=%s AND co.slug=%s",(row['department'],row['collection'])).fetchone()
            if not co: raise ValueError('Unknown collection for '+key)
            c.execute("INSERT INTO products(slug,name,collection_id,description,fragrance_family) VALUES(%s,%s,%s,%s,%s) ON CONFLICT(slug) DO NOTHING",(key,name,co[0],row.get('description',''),row.get('fragrance_family') or None))
    print('Draft import complete')

def attach_document(product,kind,revision,issuer,filename):
    data=Path(filename).read_bytes()
    if not data.startswith(b'%PDF-') or len(data)>8*1024*1024:
        raise SystemExit('Only PDF files up to 8 MiB accepted')
    with psycopg.connect() as c:
        p=c.execute('SELECT id FROM products WHERE slug=%s',(product,)).fetchone()
        if not p: raise SystemExit('Unknown product')
        digest=hashlib.sha256(data).hexdigest()
        c.execute("INSERT INTO documents(product_id,kind,revision,issuer,storage_key,sha256,content) VALUES(%s,%s,%s,%s,%s,%s,%s)",(p[0],kind,revision,issuer,digest+'.pdf',digest,data))
    print('Document stored as unverified; review in admin')

def staff_mfa(email):
    secret=base64.b32encode(secrets.token_bytes(20)).decode('ascii')
    with psycopg.connect() as c:
        row=c.execute("SELECT id FROM staff WHERE email=%s AND active",(email.lower(),)).fetchone()
        if not row:raise SystemExit("Staff account not found")
        c.execute("INSERT INTO staff_mfa(staff_id,secret) VALUES(%s,%s) ON CONFLICT(staff_id) DO UPDATE SET secret=excluded.secret,last_counter=-1",(row[0],secret))
    print("Enter this secret manually in an authenticator (time-based, SHA-1, 6 digits, 30 seconds). Keep private:",secret)

if __name__ == "__main__":
    p=argparse.ArgumentParser()
    sub=p.add_subparsers(dest='command',required=True)
    sub.add_parser('migrate')
    sub.add_parser('grant-runtime')
    sub.add_parser('enquiries')
    m=sub.add_parser('staff-mfa');m.add_argument('email')
    s=sub.add_parser('create-staff');s.add_argument('email')
    s=sub.add_parser('import-catalog');s.add_argument('filename')
    s=sub.add_parser('attach-document')
    for name in ('product','kind','revision','issuer','filename'): s.add_argument(name)
    a=p.parse_args()
    if a.command=='migrate': migrate()
    elif a.command=='grant-runtime':
        from runtime_role import provision
        provision()
    elif a.command=='enquiries': enquiries()
    elif a.command=='create-staff': staff_create(a.email)
    elif a.command=='staff-mfa': staff_mfa(a.email)
    elif a.command=='import-catalog': import_catalog(a.filename)
    else: attach_document(a.product,a.kind,a.revision,a.issuer,a.filename)
