import images, catalog_batch
from money import EXPONENTS
import argparse, csv, getpass, hashlib, re, base64, secrets
from werkzeug.security import generate_password_hash
from pathlib import Path
import psycopg
from taxonomy import GROUPS, slug

def migrate():
    with psycopg.connect() as c:
        c.execute('SELECT pg_advisory_xact_lock(812764321)')
        files=sorted((Path(__file__).resolve().parent/'db').glob('*.sql'))
        expected=[int(p.name.split('_',1)[0]) for p in files]
        if expected!=list(range(1,len(expected)+1)):
            raise RuntimeError('Migration files are not a contiguous sequence')
        exists=c.execute("SELECT to_regclass('public.schema_migrations') IS NOT NULL").fetchone()[0]
        applied=[r[0] for r in c.execute('SELECT version FROM schema_migrations ORDER BY version')] if exists else []
        if applied!=expected[:len(applied)]:
            raise RuntimeError('Database migration history is inconsistent with this release')
        for version,migration in zip(expected,files):
            if version not in applied:
                c.execute(migration.read_text())
                if version == 34:
                    from source_units import backfill_december
                    backfill_december(c)
        if [r[0] for r in c.execute('SELECT version FROM schema_migrations ORDER BY version')]!=expected:
            raise RuntimeError('Migration history verification failed')
        import pycountry
        for country in pycountry.countries:
            c.execute('INSERT INTO country_registry(code,name) VALUES(%s,%s) ON CONFLICT(code) DO UPDATE SET name=excluded.name',(country.alpha_2,country.name))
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
        count=0
        for row in csv.DictReader(f):
            count+=1
            key=row['slug'].strip()
            name=row['name'].strip()
            if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*',key) or not name or len(key)>120 or len(name)>200:
                raise ValueError('Invalid slug or name')
            co=c.execute("SELECT co.id FROM collections co JOIN departments d ON d.id=co.department_id WHERE d.slug=%s AND co.slug=%s",(row['department'],row['collection'])).fetchone()
            if not co: raise ValueError('Unknown collection for '+key)
            inserted=c.execute("INSERT INTO products(slug,name,collection_id,description,fragrance_family) VALUES(%s,%s,%s,%s,%s) ON CONFLICT(slug) DO NOTHING",(key,name,co[0],row.get('description',''),row.get('fragrance_family') or None))
            if not inserted.rowcount:raise ValueError(f'Duplicate product slug {key} at record {count}. Batch rolled back.')
        if not count:raise ValueError('Empty catalog')
    print(f'{count} draft products imported')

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

def attach_image(product,alt,filename):
    if not alt.strip() or len(alt)>200:raise SystemExit("Descriptive alt text required")
    path=Path(filename)
    if path.stat().st_size>15*1024*1024:raise SystemExit("Image too large")
    data=catalog_batch.clean_picture(path)
    digest=hashlib.sha256(data).hexdigest()
    with psycopg.connect() as c:
        row=c.execute("SELECT id FROM products WHERE slug=%s",(product,)).fetchone()
        if not row:raise SystemExit("Unknown product")
        stored=c.execute("INSERT INTO product_images(product_id,alt_text,content,sha256) VALUES(%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING id",(row[0],alt,data,digest)).fetchone()
        if stored:images.generate(c,stored[0],data)
    print("Image stored as pending approval")

def import_variants(filename):
    with open(filename,newline='',encoding='utf-8-sig') as f, psycopg.connect() as c:
        count=0
        for r in csv.DictReader(f):
            count+=1
            for field in ('product_slug','sku','pack_label'):r[field]=r[field].strip()
            p=c.execute("SELECT id,state FROM products WHERE slug=%s FOR SHARE",(r['product_slug'],)).fetchone()
            if not p or p[1]!='draft':raise ValueError("Import only to draft products")
            qty=int(r['available_qty']);price=int(r['price_minor']);cur=r['currency'].strip().upper()
            if not (0<=qty<=100000000 and 0<price<=100000000 and cur in EXPONENTS and not any(ch in r['sku'] for ch in '|\r\n\t') and 0<len(r['sku'])<=100 and 0<len(r['pack_label'])<=100):raise ValueError("Invalid variant")
            inserted=c.execute("INSERT INTO variants(product_id,sku,pack_label,price_minor,currency,available_qty,active) VALUES(%s,%s,%s,%s,%s,%s,false) ON CONFLICT(sku) DO NOTHING",(p[0],r['sku'],r['pack_label'],price,cur,qty))
            if not inserted.rowcount:raise ValueError(f'Duplicate SKU at record {count}. Batch rolled back.')
        if not count:raise ValueError('Empty variant file')
    print(f'{count} inactive packs imported. Review and activate individually.')

if __name__ == "__main__":
    p=argparse.ArgumentParser()
    sub=p.add_subparsers(dest='command',required=True)
    batch=sub.add_parser('catalog-batch',help='Validate catalogue files or apply them as one transaction')
    batch.add_argument('directory')
    batch.add_argument('--apply',action='store_true',help='Save the whole batch after validation')
    sub.add_parser('catalog-templates',help='Write missing CSV templates').add_argument('directory')
    source=sub.add_parser('source-intake',help='Preview or import a private source candidate snapshot')
    source.add_argument('reference');source.add_argument('filename')
    source.add_argument('--apply',action='store_true')
    source=sub.add_parser('source-intake-set',help='Preview or atomically import several private source snapshots')
    source.add_argument('--source',nargs=3,action='append',required=True,metavar=('REFERENCE','CSV','EXPECTED_ROWS'))
    source.add_argument('--expect-candidates',type=int,required=True)
    source.add_argument('--apply',action='store_true')
    source=sub.add_parser('source-link',help='Record an explicit reviewed source-to-product link')
    for name in ('reference','source_code','product_slug','review_reference'):source.add_argument(name)
    source=sub.add_parser('source-report',help='Export private candidate evidence gaps as CSV')
    source.add_argument('reference')
    source=sub.add_parser('source-link-batch',help='Preview or atomically record reviewed source-to-product links')
    source.add_argument('filename');source.add_argument('--apply',action='store_true')
    source=sub.add_parser('source-summary',help='Count private candidate evidence gaps for selected snapshots')
    source.add_argument('references',nargs='+');source.add_argument('--expect-candidates',type=int)
    source=sub.add_parser('source-link-template',help='Export blank review rows for unmapped candidates')
    source.add_argument('references',nargs='+')
    sub.add_parser('translation-coverage',help='Count approved, draft and missing translations in all supported locales')
    sub.add_parser('product-readiness',help='Read-only product, image, document and locale readiness report')
    manifest=sub.add_parser('evidence-manifest-validate',help='Validate a private approved-product evidence manifest')
    manifest.add_argument('path',nargs='?',default='-')
    sub.add_parser('evidence-manifest-template',help='Write a blank approved-product evidence manifest')
    translation=sub.add_parser('translation-worklist',help='Export a private read-only translator worklist')
    translation.add_argument('locale')
    translation.add_argument('--product-state',choices=('approved','draft'),default='approved')
    translation.add_argument('--after-id',type=int,default=0)
    translation.add_argument('--limit',type=int,default=1000)
    translation_import=sub.add_parser('translation-import',help='Preview or import private translation drafts from UTF-8 CSV on stdin')
    translation_import.add_argument('--apply',action='store_true',help='Commit all validated drafts; never approve any')
    sub.add_parser('migrate')
    sub.add_parser('grant-runtime')
    sub.add_parser('render-images')
    sub.add_parser('enquiries')
    v=sub.add_parser('import-variants');v.add_argument('filename')
    i=sub.add_parser('attach-image');i.add_argument('product');i.add_argument('alt');i.add_argument('filename')
    m=sub.add_parser('staff-mfa');m.add_argument('email')
    s=sub.add_parser('create-staff');s.add_argument('email')
    s=sub.add_parser('import-catalog');s.add_argument('filename')
    s=sub.add_parser('attach-document')
    for name in ('product','kind','revision','issuer','filename'): s.add_argument(name)
    a=p.parse_args()
    if a.command=='catalog-batch': catalog_batch.main(a.directory,a.apply)
    elif a.command=='catalog-templates': catalog_batch.templates(a.directory)
    elif a.command in ('source-intake','source-intake-set','source-link','source-report','source-link-batch','source-summary','source-link-template'):
        import source_intake
        source_intake.main(a)
    elif a.command in ('translation-coverage','translation-worklist'):
        import translation_coverage
        translation_coverage.main(a)
    elif a.command=='translation-import':
        import translation_batch
        translation_batch.main(a.apply)
    elif a.command in ('product-readiness','evidence-manifest-validate','evidence-manifest-template'):
        import product_readiness
        if a.command == 'product-readiness': product_readiness.main(['readiness'])
        elif a.command == 'evidence-manifest-template': product_readiness.main(['template'])
        else: product_readiness.main(['manifest-validate', a.path])
    elif a.command=='migrate': migrate()
    elif a.command=='render-images': images.backfill()
    elif a.command=='grant-runtime':
        from runtime_role import provision
        provision()
    elif a.command=='enquiries': enquiries()
    elif a.command=='create-staff': staff_create(a.email)
    elif a.command=='staff-mfa': staff_mfa(a.email)
    elif a.command=='import-catalog': import_catalog(a.filename)
    elif a.command=='import-variants': import_variants(a.filename)
    elif a.command=='attach-image': attach_image(a.product,a.alt,a.filename)
    else: attach_document(a.product,a.kind,a.revision,a.issuer,a.filename)
