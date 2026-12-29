"""Validate catalogue CSVs and assets before importing the complete batch."""
import csv
import hashlib
import io
import json
import re
from collections import Counter
from datetime import date
from decimal import Decimal
from pathlib import Path

from PIL import Image, ImageOps
import psycopg
import pycountry
from money import EXPONENTS
import images

FORMATS = {
    'products': ('slug name department collection', 'description fragrance_family origin_country notes_top notes_middle notes_base'),
    'variants': ('product_slug sku pack_label price_minor currency available_qty', 'weight_g'),
    'collections': ('product_slug department collection', ''),
    'images': ('product_slug filename alt_text', 'sort_order sha256'),
    'translations': ('product_slug locale name description', ''),
    'documents': ('product_slug filename kind revision issuer', 'issued_on expires_on sha256'),
    'specifications': ('product_slug label value document_kind document_revision', ''),
}


def templates(directory):
    path = Path(directory)
    path.mkdir(parents=True, exist_ok=True)
    for name, columns in FORMATS.items():
        target = path / (name + '.csv')
        if not target.exists():
            with target.open('x', encoding='utf-8', newline='') as f:
                csv.writer(f).writerow(' '.join(columns).split())


def clean_picture(source):
    with Image.open(source) as original:
        if original.width * original.height > 25_000_000:
            raise ValueError('Image exceeds 25 million pixels')
        if getattr(original,'is_animated',False):
            raise ValueError('Use a single still image')
        picture = ImageOps.exif_transpose(original)
        if 'A' in picture.getbands() or 'transparency' in picture.info:
            rgba = picture.convert('RGBA')
            picture = Image.new('RGB',rgba.size,'white')
            picture.paste(rgba,mask=rgba.getchannel('A'))
        else:
            picture = picture.convert('RGB')
        picture.thumbnail((1800,1800))
        out = io.BytesIO()
        picture.save(out,format='JPEG',quality=85,optimize=True)
        return out.getvalue()


def local_file(root, filename):
    p = Path(filename)
    if p.is_absolute() or '..' in p.parts:
        raise ValueError('Use a relative path inside the import directory')
    target = (root / p).resolve()
    if not target.is_relative_to(root) or not target.is_file():
        raise ValueError('File missing or outside import directory')
    return target


def asset(root, row, photo):
    path = local_file(root,row['filename'])
    limit = (15 if photo else 8) * 1024 * 1024
    with path.open('rb') as f:
        data = f.read(limit+1)
    if not data or len(data)>limit:
        raise ValueError('Empty or oversized file')
    if row.get('sha256') and hashlib.sha256(data).hexdigest()!=row['sha256'].lower():
        raise ValueError('Source SHA-256 mismatch')
    if photo:
        data = clean_picture(io.BytesIO(data))
    elif not data.startswith(b'%PDF-'):
        raise ValueError('Expected a PDF')
    return data, hashlib.sha256(data).hexdigest()


def integer(s, name):
    if not re.fullmatch('[0-9]{1,9}',s) or int(s)>100_000_000:
        raise ValueError('Invalid '+name)
    return int(s)


def weight_grams(raw):
    """Recorded net pack weight, never inferred from volume or a pack label."""
    if not raw:return None
    if not re.fullmatch(r'[0-9]{1,9}(?:\.[0-9]{1,3})?',raw):
        raise ValueError('Invalid weight_g: use positive grams with at most three decimal places')
    weight=Decimal(raw)
    if not 0<weight<=100_000_000:
        raise ValueError('Invalid weight_g: out of range')
    return weight


def check_length(row):
    for col,limit in [('name',200),('description',4000),('fragrance_family',100),
                      ('sku',100),('pack_label',100),('alt_text',200),('revision',100),('issuer',200),
                      ('notes_top',500),('notes_middle',500),('notes_base',500),
                      ('label',100),('value',500),('document_revision',100)]:
        if len(row.get(col,''))>limit:
            raise ValueError(col+' exceeds '+str(limit)+' characters')


class Batch:
    def __init__(self,c,directory,apply):
        self.c,self.root,self.apply = c,directory,apply
        self.seen,self.products,self.documents = set(),{},{}
        self.counts,self.errors = {},[]
        self.collections = {(d,name):cid for d,name,cid in c.execute(
            'SELECT d.slug,co.slug,co.id FROM collections co JOIN departments d ON d.id=co.department_id')}

    def unique(self,*identity):
        if identity in self.seen:
            raise ValueError('Duplicate entry in this batch')
        self.seen.add(identity)

    def product(self,slug):
        if slug not in self.products:
            row = self.c.execute('SELECT id,state,collection_id FROM products WHERE slug=%s'
                                 + (' FOR UPDATE' if self.apply else ''),(slug,)).fetchone()
            if not row:
                raise ValueError('Unknown product slug')
            self.products[slug] = row
        return self.products[slug]

    def collection(self,r):
        co = self.collections.get((r['department'],r['collection']))
        if co is None:
            raise ValueError('Unknown department and collection combination')
        return co

    @staticmethod
    def same(actual,expected):
        if actual!=expected:
            raise ValueError('Existing record differs. Review individually before continuing.')
        return 'unchanged'

    def products_row(self,r,slug):
        self.unique('products',slug)
        co = self.collection(r)
        country = r.get('origin_country','').upper() or None
        if country and (len(country)!=2 or not pycountry.countries.get(alpha_2=country)):
            raise ValueError('Invalid origin country')
        notes=('notes_top','notes_middle','notes_base')
        attrs = (r['name'],co,r.get('description',''),r.get('fragrance_family') or None,country)
        note_values=tuple(r.get(key) or None for key in notes)
        row = self.c.execute("""SELECT id,state,name,collection_id,description,fragrance_family,origin_country,
            notes_top,notes_middle,notes_base FROM products WHERE slug=%s"""
            + (' FOR UPDATE' if self.apply else ''),(slug,)).fetchone()
        if row:
            self.products[slug] = (row[0],row[1],row[3])
            self.same(row[2:7],attrs)
            for index,key in enumerate(notes):
                if key in r:self.same(row[7+index],note_values[index])
            return 'unchanged'
        pid = None
        if self.apply:
            pid = self.c.execute("""INSERT INTO products(slug,name,collection_id,description,fragrance_family,origin_country,
                notes_top,notes_middle,notes_base) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
                (slug,*attrs,*note_values)).fetchone()[0]
        self.products[slug] = (pid,'draft',co)
        return 'new'

    def variants_row(self,r,slug):
        pid,state,_ = self.product(slug)
        sku = r['sku']
        self.unique('variants',sku)
        if any(ch in sku for ch in '|\r\n\t'):
            raise ValueError('SKU contains a quick-order separator')
        currency = r['currency'].upper() or None
        price = integer(r['price_minor'],'price_minor') if r['price_minor'] else None
        if (currency is None)!=(price is None) or (currency is not None and (currency not in EXPONENTS or price<=0)):
            raise ValueError('Supply a positive price with supported currency, or leave both blank for enquiry')
        weight=weight_grams(r.get('weight_g',''))
        attrs = (pid,r['pack_label'],price,currency,integer(r['available_qty'],'available_qty'))
        old = self.c.execute("""SELECT product_id,pack_label,price_minor,currency,available_qty,weight_g
            FROM variants WHERE sku=%s""",(sku,)).fetchone()
        if old:
            self.same(old[:5],attrs)
            if 'weight_g' in r:self.same(old[5],weight)
            return 'unchanged'
        if state!='draft':
            raise ValueError('New packs require a draft product')
        if self.apply:
            self.c.execute("""INSERT INTO variants(sku,product_id,pack_label,price_minor,currency,available_qty,weight_g,active)
                VALUES(%s,%s,%s,%s,%s,%s,%s,false)""",(sku,*attrs,weight))
        return 'new'

    def collections_row(self,r,slug):
        pid,state,primary = self.product(slug)
        co = self.collection(r)
        self.unique('collections',slug,co)
        if co==primary:
            raise ValueError('This is already the primary collection')
        if pid and self.c.execute('SELECT 1 FROM product_collections WHERE product_id=%s AND collection_id=%s',
                                  (pid,co)).fetchone():
            return 'unchanged'
        if state!='draft':
            raise ValueError('Use staff review for public collection assignments')
        if self.apply:
            self.c.execute('INSERT INTO product_collections(product_id,collection_id) VALUES(%s,%s)',(pid,co))
        return 'new'

    def images_row(self,r,slug):
        pid,_,_ = self.product(slug)
        data,digest = asset(self.root,r,True)
        self.unique('images',slug,digest)
        attrs = (r['alt_text'],integer(r.get('sort_order') or '0','sort_order'))
        old = self.c.execute('SELECT alt_text,sort_order FROM product_images WHERE product_id=%s AND sha256=%s',
                             (pid,digest)).fetchone()
        if old:
            return self.same(old,attrs)
        if self.apply:
            iid = self.c.execute("""INSERT INTO product_images(product_id,sha256,content,alt_text,sort_order)
                VALUES(%s,%s,%s,%s,%s) RETURNING id""",(pid,digest,data,*attrs)).fetchone()[0]
            images.generate(self.c,iid,data)
        return 'new'

    def translations_row(self,r,slug):
        from content_library import LOCALIZED_BUYING
        pid,_,_ = self.product(slug)
        lang = r['locale'].lower()
        if lang not in LOCALIZED_BUYING:
            raise ValueError('Unknown catalog language')
        self.unique('translations',slug,lang)
        old = self.c.execute("""SELECT name,description FROM product_translations
                                WHERE product_id=%s AND locale=%s"""
                             + (' FOR UPDATE' if self.apply else ''),(pid,lang)).fetchone()
        text = (r['name'],r['description'])
        if old:
            return self.same(old,text)
        if self.apply:
            self.c.execute("""INSERT INTO product_translations(product_id,locale,name,description)
                              VALUES(%s,%s,%s,%s)""",(pid,lang,*text))
        return 'new'

    def documents_row(self,r,slug):
        pid,_,_ = self.product(slug)
        kind,revision = r['kind'].upper(),r['revision']
        self.unique('documents',slug,kind,revision)
        if kind not in ('SDS','IFRA','COA','ALLERGEN','SPEC','ORIGIN','TEST'):
            raise ValueError('Unknown document type')
        start,end = (date.fromisoformat(r[k]) if r.get(k) else None for k in ('issued_on','expires_on'))
        if start and end and start>end:
            raise ValueError('Expiry precedes issue date')
        data,digest = asset(self.root,r,False)
        attrs = (digest,r['issuer'],start,end)
        old = self.c.execute("""SELECT id,sha256,issuer,issued_on,expires_on FROM documents
            WHERE product_id=%s AND kind=%s AND revision=%s""",(pid,kind,revision)).fetchone()
        if old:
            self.same(old[1:],attrs)
            self.documents[(slug,kind,revision)]=old[0]
            return 'unchanged'
        did=None
        if self.apply:
            did=self.c.execute("""INSERT INTO documents(product_id,kind,revision,storage_key,content,sha256,issuer,issued_on,expires_on)
                VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
                (pid,kind,revision,digest+'.pdf',data,*attrs)).fetchone()[0]
        self.documents[(slug,kind,revision)]=did
        return 'new'

    def specifications_row(self,r,slug):
        pid,_,_=self.product(slug)
        label,value,kind,revision=r['label'],r['value'],r['document_kind'].upper(),r['document_revision']
        self.unique('specifications',slug,label)
        key=(slug,kind,revision)
        if key in self.documents:
            did=self.documents[key]  # None represents a planned document in preview.
        else:
            row=self.c.execute("""SELECT id FROM documents WHERE product_id=%s AND kind=%s AND revision=%s""",
                               (pid,kind,revision)).fetchone()
            if not row:raise ValueError('No matching source document for this product, kind and revision')
            did=row[0]
        old=self.c.execute("""SELECT value,document_id FROM product_specs WHERE product_id=%s AND label=%s""",
                           (pid,label)).fetchone()
        if old:return self.same(old,(value,did))
        if self.apply:
            self.c.execute("""INSERT INTO product_specs(product_id,label,value,document_id,approved_at)
                VALUES(%s,%s,%s,%s,NULL)""",(pid,label,value,did))
        return 'new'

    def read(self,name,path):
        required,optional = (set(s.split()) for s in FORMATS[name])
        counts = self.counts[name] = Counter(new=0,unchanged=0,invalid=0)
        with path.open(encoding='utf-8-sig',newline='') as f:
            reader = csv.DictReader(f,strict=True)
            cols = reader.fieldnames or []
            if len(cols)!=len(set(cols)) or not required.issubset(cols) or set(cols)-required-optional:
                self.errors.append(dict(file=path.name,line=1,error='Check required, duplicate and unknown headers'))
                return
            for row in reader:
                try:
                    if None in row or None in row.values():
                        raise ValueError('Column count mismatch')
                    r = {k:v.strip() for k,v in row.items()}
                    nonempty=required-({'price_minor','currency'} if name=='variants' else set())
                    if any(not r[k] for k in nonempty) or any('\x00' in v for v in r.values()):
                        raise ValueError('Empty required field or invalid character')
                    check_length(r)
                    slug = r.get('slug',r.get('product_slug',''))
                    if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*',slug) or len(slug)>120:
                        raise ValueError('Invalid product slug')
                    outcome = getattr(self,name+'_row')(r,slug)
                    counts[outcome]+=1
                except (ValueError,OSError,Image.DecompressionBombError,SyntaxError) as e:
                    counts['invalid']+=1
                    hint = str(e) if isinstance(e,ValueError) else 'Cannot read or decode asset'
                    self.errors.append(dict(file=path.name,line=reader.line_num,error=hint))


def run(directory,apply=False):
    root = Path(directory).resolve(strict=True)
    if not root.is_dir():
        raise ValueError('Expected a catalogue directory')
    with psycopg.connect() as c:
        if apply:
            c.execute('SELECT pg_advisory_xact_lock(812764322)')
        else:
            c.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
        batch = Batch(c,root,apply)
        for name in FORMATS:
            filename = name+'.csv'
            if (root/filename).exists():
                batch.read(name,local_file(root,filename))
        if not batch.counts or not any(sum(counts.values()) for counts in batch.counts.values()):
            batch.errors.append(dict(error='No catalogue records found'))
        if batch.errors:
            c.rollback()
    return dict(applied=apply and not batch.errors,counts=batch.counts,errors=batch.errors)


def main(directory,apply=False):
    try:
        report = run(directory,apply)
    except (ValueError,OSError,csv.Error,psycopg.Error) as error:
        report = dict(applied=False,errors=[dict(error=type(error).__name__,detail=str(error).splitlines()[0])])
    print(json.dumps(report,indent=2))
    if report['errors']:
        raise SystemExit(1)
