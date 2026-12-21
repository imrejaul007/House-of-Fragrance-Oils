"""Common catalog search and product evidence for the site and read-only clients."""
import release
from urllib.parse import urlencode

CURRENT = """x.verified_at IS NOT NULL AND x.content IS NOT NULL
    AND (x.issued_on IS NULL OR x.issued_on<=current_date)
    AND (x.expires_on IS NULL OR x.expires_on>=current_date)"""
REPORT = """application_tests t JOIN documents x ON x.id=t.evidence_document_id
    AND x.product_id=t.product_id AND x.kind='TEST' AND t.approved_at IS NOT NULL AND """ + CURRENT
MEMBERSHIP = """ FROM products p JOIN collections co ON co.id=p.collection_id
    JOIN departments d ON d.id=co.department_id WHERE """
ALIASES = (('oudh','oud','agarwood'), ('vanila','vanilla'), ('lavendar','lavender'),
           ('sandlewood','sandalwood'), ('bergamont','bergamot'), ('candles','candle'),
           ('diffusers','diffuser'), ('soaps','soap'), ('jasmine','jasmin'))


def scope(department, collection=''):
    if not department:
        return ('FALSE' if collection else 'TRUE'), []
    if department=='fragrance-oils' and collection=='all-fragrance-oils':
        collection=''
    return """((d.slug=%s AND (%s='' OR co.slug=%s)) OR EXISTS(
        SELECT 1 FROM product_collections pc JOIN collections cc ON cc.id=pc.collection_id
        JOIN departments dd ON dd.id=cc.department_id WHERE pc.product_id=p.id
        AND dd.slug=%s AND (%s='' OR cc.slug=%s)))""", [department,collection,collection]*2


def facets(c,department='',collection=''):
    where,params=scope(department,collection)
    return c.execute("""WITH scoped AS MATERIALIZED (SELECT p.id,p.fragrance_family,p.origin_country """
        +MEMBERSHIP+release.product_condition()+' AND '+where+""")
        SELECT ARRAY(SELECT DISTINCT fragrance_family FROM scoped WHERE btrim(fragrance_family)<>'' ORDER BY 1) families,
        ARRAY(SELECT DISTINCT btrim(origin_country) FROM scoped WHERE btrim(origin_country) ~ '^[A-Z]{2}
        ARRAY(SELECT DISTINCT v.pack_label FROM scoped s JOIN variants v ON v.product_id=s.id AND v.active ORDER BY 1) packs,
        ARRAY(SELECT DISTINCT x.kind FROM scoped s JOIN documents x ON x.product_id=s.id WHERE """+CURRENT+""" ORDER BY 1) kinds,
        ARRAY(SELECT DISTINCT t.application FROM """+REPORT+""" JOIN scoped s ON t.product_id=s.id ORDER BY 1) applications""",params).fetchone()


def search(c,q='',family='',department='',application='',available=False,evidence=False,sort='name',
           offset=0,limit=100,outcome='',pack='',document='',collection='',origin='',photo=False,with_total=False):
    where,params=scope(department,collection)
    checks=[release.product_condition(),where]
    if family:
        checks.append('p.fragrance_family=%s')
        params.append(family)
    if origin:
        checks.append('p.origin_country=%s')
        params.append(origin)
    if photo:
        checks.append("EXISTS(SELECT 1 FROM product_images i WHERE i.product_id=p.id AND i.approved_at IS NOT NULL AND btrim(i.alt_text)<>'')")
    if q:
        # Treat wildcard characters literally. Exact pack codes always bypass token expansion.
        words=[]
        params.append(q)
        for token in dict.fromkeys(q.lower().split()):
            synonyms=next((group for group in ALIASES if token in group),(token,))
            words.append('('+' OR '.join('strpos(texts.haystack,%s)>0' for _ in synonyms)+')')
            params.extend(synonyms)
        checks.append("""(EXISTS(SELECT 1 FROM variants v WHERE v.product_id=p.id AND v.active
            AND strpos(lower(v.sku),lower(%s))>0) OR ("""+' AND '.join(words or ['FALSE'])+'))')
    if application or outcome:
        checks.append('EXISTS(SELECT 1 FROM '+REPORT+""" WHERE t.product_id=p.id
            AND (%s='' OR t.application=%s) AND (%s='' OR t.outcome=%s))""")
        params.extend([application,application,outcome,outcome])
    pack_clause=" AND replace(lower(v.pack_label),' ','')=replace(lower(%s),' ','')" if pack else ''
    if available or pack:
        checks.append('EXISTS(SELECT 1 FROM variants v WHERE v.product_id=p.id AND v.active'
                      +pack_clause+(' AND v.available_qty>0' if available else '')+')')
        if pack:params.append(pack)
    if evidence or document:
        checks.append('EXISTS(SELECT 1 FROM documents x WHERE x.product_id=p.id AND '+CURRENT+
                      (' AND x.kind=%s' if document else '')+')')
        if document:params.append(document.upper())
    corpus=""" CROSS JOIN LATERAL (SELECT lower(concat_ws(' ',p.name,p.description,p.fragrance_family,
        p.notes_top,p.notes_middle,p.notes_base,(SELECT string_agg(t.application,' ') FROM """+REPORT+"""
        WHERE t.product_id=p.id))) AS haystack OFFSET 0) texts""" if q else ''
    ordering={'new':'p.created_at DESC,p.id DESC', 'name_desc':'p.name DESC,p.id DESC',
              'stock':'has_stock DESC,p.name,p.id'}.get(sort,'p.name,p.id')
    ranking_params=[]
    if sort=='relevance' and q:
        ordering="""CASE WHEN lower(p.name)=lower(%s) THEN 0
            WHEN strpos(lower(p.name),lower(%s))=1 THEN 1
            WHEN strpos(lower(p.name),lower(%s))>0 THEN 2 ELSE 3 END,p.name,p.id"""
        ranking_params=[q,q,q]
    total_column='count(*) OVER() AS result_total, ' if with_total else ''
    # With a pack filter, a different pack must never supply the card's stock signal.
    sql="SELECT "+total_column+"""d.slug AS dept,p.slug,p.name,p.description,p.fragrance_family,p.origin_country,
        ARRAY(SELECT code.sku FROM variants code WHERE code.product_id=p.id AND code.active ORDER BY code.sku LIMIT 100) AS skus,
        (SELECT json_build_object('id',id,'alt',alt_text) FROM product_images WHERE product_id=p.id AND approved_at IS NOT NULL AND trim(alt_text)<>'' ORDER BY sort_order,id LIMIT 1) AS cover,
        EXISTS(SELECT 1 FROM variants v WHERE v.product_id=p.id AND v.active AND v.available_qty>0"""+pack_clause+""") AS has_stock,
        EXISTS(SELECT 1 FROM documents x WHERE x.product_id=p.id AND """+CURRENT+""") AS has_docs
        FROM products p JOIN collections co ON co.id=p.collection_id JOIN departments d ON d.id=co.department_id"""+corpus+"""
        WHERE """+' AND '.join(checks)+"""
        ORDER BY EXISTS(SELECT 1 FROM variants v WHERE v.product_id=p.id AND v.active AND v.sku=%s) DESC,
        EXISTS(SELECT 1 FROM variants v WHERE v.product_id=p.id AND v.active AND lower(v.sku)=lower(%s)) DESC, """+ordering+" LIMIT %s OFFSET %s"
    return c.execute(sql,([pack] if pack else [])+params+[q,q]+ranking_params+[limit+1,offset]).fetchall()


def card_facts(c,products,pack='',available=False):
    if not products:return
    rows=c.execute("""SELECT p.slug,p.notes_top,p.notes_middle,p.notes_base,
        ARRAY(SELECT DISTINCT x.kind FROM documents x WHERE x.product_id=p.id AND """+CURRENT+""" ORDER BY 1) kinds,
        chosen.pack_label AS pack,chosen.price_minor AS pack_price_minor,chosen.currency AS pack_currency
        FROM products p LEFT JOIN LATERAL (
            SELECT v.pack_label,v.price_minor,v.currency FROM variants v
            WHERE v.product_id=p.id AND v.active
            AND (%s='' OR replace(lower(v.pack_label),' ','')=replace(lower(%s),' ',''))
            AND (NOT %s OR v.available_qty>0) ORDER BY weight_g NULLS LAST,v.id LIMIT 1
        ) chosen ON true WHERE p.slug=ANY(%s)""",(pack,pack,available,[p['slug'] for p in products]))
    by_slug={p['slug']:p for p in products}
    for row in rows:
        notes=[n.strip() for key in ('notes_top','notes_middle','notes_base')
               for n in (row[key] or '').split(',') if n.strip()]
        by_slug[row['slug']].update(notes=list(dict.fromkeys(notes))[:2],kinds=row['kinds'],pack=row['pack'],
                                    pack_price_minor=row['pack_price_minor'],pack_currency=row['pack_currency'])


def application_matrix(tests):
    """Group only identical recorded application/base labels. Never generalize a pass."""
    groups={}
    for t in tests:
        key=(t['application'],t.get('substrate') or '')
        groups.setdefault(key,[]).append(t)
    return [dict(application=application,substrate=substrate or None,
                 outcomes=sorted(set(t['outcome'] for t in items)),
                 records=len(items),
                 sources=sorted(set(t['evidence_document_id'] for t in items)))
            for (application,substrate),items in sorted(groups.items())]


def details(c,p,offset=0):
    # Pipeline independent reads on the same connection in one network exchange.
    with c.pipeline():
        variants=c.execute("SELECT id,sku,pack_label,weight_g,available_qty,price_minor,currency FROM variants WHERE product_id=%s AND active ORDER BY weight_g NULLS LAST,id",(p['id'],))
        tiers=c.execute("""SELECT t.variant_id,t.minimum_qty,t.unit_price_minor,v.currency FROM wholesale_tiers t
            JOIN variants v ON v.id=t.variant_id WHERE v.product_id=%s AND v.active
            AND v.currency IS NOT NULL AND v.price_minor IS NOT NULL AND t.retired_at IS NULL
            ORDER BY t.variant_id,t.minimum_qty""",(p['id'],))
        docs=c.execute("SELECT id,kind,issuer,revision,issued_on,expires_on FROM documents WHERE product_id=%s AND verified_at IS NOT NULL AND content IS NOT NULL AND (issued_on IS NULL OR issued_on<=current_date) AND (expires_on IS NULL OR expires_on>=current_date)",(p['id'],))
        tests=c.execute("SELECT t.application,t.method,t.result,t.outcome,t.substrate,t.approved_at AS reviewed,d.revision,t.evidence_document_id FROM application_tests t JOIN documents d ON d.id=t.evidence_document_id AND d.product_id=t.product_id AND d.kind='TEST' WHERE t.product_id=%s AND t.approved_at IS NOT NULL AND d.verified_at IS NOT NULL AND d.content IS NOT NULL AND (d.issued_on IS NULL OR d.issued_on<=current_date) AND (d.expires_on IS NULL OR d.expires_on>=current_date)",(p['id'],))
        reviews=c.execute("SELECT r.rating,r.body,count(*) OVER() AS total,round(avg(r.rating) OVER(),2) AS average FROM reviews r JOIN order_items i ON i.id=r.order_item_id JOIN variants v ON v.id=i.variant_id WHERE v.product_id=%s AND r.published_at IS NOT NULL ORDER BY r.published_at DESC,r.id DESC LIMIT 51 OFFSET %s",(p['id'],offset))
        batches=c.execute("SELECT b.batch_code,b.coa_document_id FROM batches b JOIN documents d ON d.id=b.coa_document_id AND d.product_id=b.product_id AND d.kind='COA' WHERE b.product_id=%s AND d.verified_at IS NOT NULL AND d.content IS NOT NULL AND (d.issued_on IS NULL OR d.issued_on<=current_date) AND (d.expires_on IS NULL OR d.expires_on>=current_date)",(p['id'],))
        images=c.execute("SELECT id,alt_text FROM product_images WHERE product_id=%s AND approved_at IS NOT NULL AND trim(alt_text)<>'' ORDER BY sort_order,id",(p['id'],))
        specs=c.execute("SELECT s.label,s.value,s.document_id FROM product_specs s JOIN documents d ON d.id=s.document_id AND d.product_id=s.product_id WHERE s.product_id=%s AND d.verified_at IS NOT NULL AND d.content IS NOT NULL AND (d.issued_on IS NULL OR d.issued_on<=current_date) AND (d.expires_on IS NULL OR d.expires_on>=current_date) ORDER BY s.label",(p['id'],))

    rows=reviews.fetchall()
    packs=variants.fetchall()
    by_pack={}
    for tier in tiers.fetchall():
        by_pack.setdefault(tier['variant_id'],[]).append(tier)
    for pack in packs:
        pack['tiers']=by_pack.get(pack['id'],[])
    evidence=tests.fetchall()
    return dict(variants=packs,docs=docs.fetchall(),tests=evidence,application_matrix=application_matrix(evidence),
                reviews=rows[:50],total=rows[0]['total'] if rows else 0,
                average=float(rows[0]['average']) if rows else None,more=len(rows)>50,
                batches=batches.fetchall(),images=images.fetchall(),specs=specs.fetchall())

def schema(p,data,path):
    url=release.absolute(path)
    if not release.origin():return None
    item={'@context':'https://schema.org','@type':'Product','@id':release.absolute('/products/'+p['slug']+'/')+'#product',
          'name':p['name'],'description':p['description'],'url':url}
    if p.get('category'):item['category']=p['category']
    properties=[{'@type':'PropertyValue','name':label,'value':p[key]}
                for key,label in [('fragrance_family','Scent family'),('notes_top','Top notes'),
                                  ('notes_middle','Middle notes'),('notes_base','Base notes')] if p.get(key)]
    if properties:item['additionalProperty']=properties
    if data['images']:item['image']=[release.absolute('/media/'+str(i['id'])+'.jpg') for i in data['images']]
    if len(data['variants'])==1:item['sku']=data['variants'][0]['sku']
    if data['total']:item['aggregateRating']={'@type':'AggregateRating','ratingValue':data['average'],'reviewCount':data['total']}
    return item

def lookup(c,sku):
    row=c.execute("""SELECT p.id,p.slug,p.name,p.description,p.origin_country,p.fragrance_family,p.notes_top,p.notes_middle,p.notes_base
        FROM products p JOIN variants v ON v.product_id=p.id
        WHERE v.active AND v.sku=%s AND """+release.product_condition(),(sku,)).fetchone()
    if not row:return None
    data=details(c,row)
    row.pop('id')
    row.update(url=release.absolute('/products/'+row['slug']+'/'),sku=sku,availability='confirm by enquiry',
               quote=release.absolute('/contact/?'+urlencode(dict(product=row['slug'],sku=sku))),
               images=[dict(url=release.absolute('/media/'+str(i['id'])+'.jpg'),alt=i['alt_text']) for i in data['images']],
               packs=[dict(sku=v['sku'],pack=v['pack_label']) for v in data['variants']],
               specifications=[dict(label=s['label'],value=s['value'],source=release.absolute('/documents/'+str(s['document_id'])+'/')) for s in data['specs']],
               application_matrix=[dict(application=m['application'],substrate=m['substrate'],outcomes=m['outcomes'],records=m['records'],sources=[release.absolute('/documents/'+str(i)+'/') for i in m['sources']]) for m in data['application_matrix']],
               documents=[dict(kind=d['kind'],issuer=d['issuer'],revision=d['revision'],
                    issued_on=str(d['issued_on']) if d['issued_on'] else None,
                    expires_on=str(d['expires_on']) if d['expires_on'] else None,
                    url=release.absolute('/documents/'+str(d['id'])+'/')) for d in data['docs']],
               applications=[dict(application=t['application'],method=t['method'],result=t['result'],
                    outcome=t['outcome'],substrate=t['substrate'],reviewed=t['reviewed'].isoformat(),
                    revision=t['revision'],
                    source=release.absolute('/documents/'+str(t['evidence_document_id'])+'/')) for t in data['tests']])
    return row
 ORDER BY 1) origins,
        ARRAY(SELECT DISTINCT v.pack_label FROM scoped s JOIN variants v ON v.product_id=s.id AND v.active ORDER BY 1) packs,
        ARRAY(SELECT DISTINCT x.kind FROM scoped s JOIN documents x ON x.product_id=s.id WHERE """+CURRENT+""" ORDER BY 1) kinds,
        ARRAY(SELECT DISTINCT t.application FROM """+REPORT+""" JOIN scoped s ON t.product_id=s.id ORDER BY 1) applications""",params).fetchone()


def search(c,q='',family='',department='',application='',available=False,evidence=False,sort='name',
           offset=0,limit=100,outcome='',pack='',document='',collection=''):
    where,params=scope(department,collection)
    checks=[release.product_condition(),where]
    if family:
        checks.append('p.fragrance_family=%s')
        params.append(family)
    if q:
        # Treat wildcard characters literally. Exact pack codes always bypass token expansion.
        words=[]
        params.append(q)
        for token in dict.fromkeys(q.lower().split()):
            synonyms=next((group for group in ALIASES if token in group),(token,))
            words.append('('+' OR '.join('strpos(texts.haystack,%s)>0' for _ in synonyms)+')')
            params.extend(synonyms)
        checks.append("""(EXISTS(SELECT 1 FROM variants v WHERE v.product_id=p.id AND v.active
            AND strpos(lower(v.sku),lower(%s))>0) OR ("""+' AND '.join(words or ['FALSE'])+'))')
    if application or outcome:
        checks.append('EXISTS(SELECT 1 FROM '+REPORT+""" WHERE t.product_id=p.id
            AND (%s='' OR t.application=%s) AND (%s='' OR t.outcome=%s))""")
        params.extend([application,application,outcome,outcome])
    pack_clause=" AND replace(lower(v.pack_label),' ','')=replace(lower(%s),' ','')" if pack else ''
    if available or pack:
        checks.append('EXISTS(SELECT 1 FROM variants v WHERE v.product_id=p.id AND v.active'
                      +pack_clause+(' AND v.available_qty>0' if available else '')+')')
        if pack:params.append(pack)
    if evidence or document:
        checks.append('EXISTS(SELECT 1 FROM documents x WHERE x.product_id=p.id AND '+CURRENT+
                      (' AND x.kind=%s' if document else '')+')')
        if document:params.append(document.upper())
    corpus=""" CROSS JOIN LATERAL (SELECT lower(concat_ws(' ',p.name,p.description,p.fragrance_family,
        p.notes_top,p.notes_middle,p.notes_base,(SELECT string_agg(t.application,' ') FROM """+REPORT+"""
        WHERE t.product_id=p.id))) AS haystack OFFSET 0) texts""" if q else ''
    ordering='p.created_at DESC,p.id DESC' if sort=='new' else 'p.name,p.id'
    # With a pack filter, a different pack must never supply the card's stock signal.
    sql="""SELECT d.slug AS dept,p.slug,p.name,p.description,p.fragrance_family,p.origin_country,
        ARRAY(SELECT code.sku FROM variants code WHERE code.product_id=p.id AND code.active ORDER BY code.sku LIMIT 100) AS skus,
        (SELECT json_build_object('id',id,'alt',alt_text) FROM product_images WHERE product_id=p.id AND approved_at IS NOT NULL AND trim(alt_text)<>'' ORDER BY sort_order,id LIMIT 1) AS cover,
        EXISTS(SELECT 1 FROM variants v WHERE v.product_id=p.id AND v.active AND v.available_qty>0"""+pack_clause+""") AS has_stock,
        EXISTS(SELECT 1 FROM documents x WHERE x.product_id=p.id AND """+CURRENT+""") AS has_docs
        FROM products p JOIN collections co ON co.id=p.collection_id JOIN departments d ON d.id=co.department_id"""+corpus+"""
        WHERE """+' AND '.join(checks)+"""
        ORDER BY EXISTS(SELECT 1 FROM variants v WHERE v.product_id=p.id AND v.active AND v.sku=%s) DESC,
        EXISTS(SELECT 1 FROM variants v WHERE v.product_id=p.id AND v.active AND lower(v.sku)=lower(%s)) DESC, """+ordering+" LIMIT %s OFFSET %s"
    return c.execute(sql,([pack] if pack else [])+params+[q,q,limit+1,offset]).fetchall()


def card_facts(c,products,pack='',available=False):
    if not products:return
    rows=c.execute("""SELECT p.slug,p.notes_top,p.notes_middle,p.notes_base,
        ARRAY(SELECT DISTINCT x.kind FROM documents x WHERE x.product_id=p.id AND """+CURRENT+""" ORDER BY 1) kinds,
        chosen.pack_label AS pack,chosen.price_minor AS pack_price_minor,chosen.currency AS pack_currency
        FROM products p LEFT JOIN LATERAL (
            SELECT v.pack_label,v.price_minor,v.currency FROM variants v
            WHERE v.product_id=p.id AND v.active
            AND (%s='' OR replace(lower(v.pack_label),' ','')=replace(lower(%s),' ',''))
            AND (NOT %s OR v.available_qty>0) ORDER BY weight_g NULLS LAST,v.id LIMIT 1
        ) chosen ON true WHERE p.slug=ANY(%s)""",(pack,pack,available,[p['slug'] for p in products]))
    by_slug={p['slug']:p for p in products}
    for row in rows:
        notes=[n.strip() for key in ('notes_top','notes_middle','notes_base')
               for n in (row[key] or '').split(',') if n.strip()]
        by_slug[row['slug']].update(notes=list(dict.fromkeys(notes))[:2],kinds=row['kinds'],pack=row['pack'],
                                    pack_price_minor=row['pack_price_minor'],pack_currency=row['pack_currency'])


def application_matrix(tests):
    """Group only identical recorded application/base labels. Never generalize a pass."""
    groups={}
    for t in tests:
        key=(t['application'],t.get('substrate') or '')
        groups.setdefault(key,[]).append(t)
    return [dict(application=application,substrate=substrate or None,
                 outcomes=sorted(set(t['outcome'] for t in items)),
                 records=len(items),
                 sources=sorted(set(t['evidence_document_id'] for t in items)))
            for (application,substrate),items in sorted(groups.items())]


def details(c,p,offset=0):
    # Pipeline independent reads on the same connection in one network exchange.
    with c.pipeline():
        variants=c.execute("SELECT id,sku,pack_label,weight_g,available_qty,price_minor,currency FROM variants WHERE product_id=%s AND active ORDER BY weight_g NULLS LAST,id",(p['id'],))
        tiers=c.execute("""SELECT t.variant_id,t.minimum_qty,t.unit_price_minor,v.currency FROM wholesale_tiers t
            JOIN variants v ON v.id=t.variant_id WHERE v.product_id=%s AND v.active
            AND v.currency IS NOT NULL AND v.price_minor IS NOT NULL AND t.retired_at IS NULL
            ORDER BY t.variant_id,t.minimum_qty""",(p['id'],))
        docs=c.execute("SELECT id,kind,issuer,revision,issued_on,expires_on FROM documents WHERE product_id=%s AND verified_at IS NOT NULL AND content IS NOT NULL AND (issued_on IS NULL OR issued_on<=current_date) AND (expires_on IS NULL OR expires_on>=current_date)",(p['id'],))
        tests=c.execute("SELECT t.application,t.method,t.result,t.outcome,t.substrate,t.approved_at AS reviewed,d.revision,t.evidence_document_id FROM application_tests t JOIN documents d ON d.id=t.evidence_document_id AND d.product_id=t.product_id AND d.kind='TEST' WHERE t.product_id=%s AND t.approved_at IS NOT NULL AND d.verified_at IS NOT NULL AND d.content IS NOT NULL AND (d.issued_on IS NULL OR d.issued_on<=current_date) AND (d.expires_on IS NULL OR d.expires_on>=current_date)",(p['id'],))
        reviews=c.execute("SELECT r.rating,r.body,count(*) OVER() AS total,round(avg(r.rating) OVER(),2) AS average FROM reviews r JOIN order_items i ON i.id=r.order_item_id JOIN variants v ON v.id=i.variant_id WHERE v.product_id=%s AND r.published_at IS NOT NULL ORDER BY r.published_at DESC,r.id DESC LIMIT 51 OFFSET %s",(p['id'],offset))
        batches=c.execute("SELECT b.batch_code,b.coa_document_id FROM batches b JOIN documents d ON d.id=b.coa_document_id AND d.product_id=b.product_id AND d.kind='COA' WHERE b.product_id=%s AND d.verified_at IS NOT NULL AND d.content IS NOT NULL AND (d.issued_on IS NULL OR d.issued_on<=current_date) AND (d.expires_on IS NULL OR d.expires_on>=current_date)",(p['id'],))
        images=c.execute("SELECT id,alt_text FROM product_images WHERE product_id=%s AND approved_at IS NOT NULL AND trim(alt_text)<>'' ORDER BY sort_order,id",(p['id'],))
        specs=c.execute("SELECT s.label,s.value,s.document_id FROM product_specs s JOIN documents d ON d.id=s.document_id AND d.product_id=s.product_id WHERE s.product_id=%s AND d.verified_at IS NOT NULL AND d.content IS NOT NULL AND (d.issued_on IS NULL OR d.issued_on<=current_date) AND (d.expires_on IS NULL OR d.expires_on>=current_date) ORDER BY s.label",(p['id'],))

    rows=reviews.fetchall()
    packs=variants.fetchall()
    by_pack={}
    for tier in tiers.fetchall():
        by_pack.setdefault(tier['variant_id'],[]).append(tier)
    for pack in packs:
        pack['tiers']=by_pack.get(pack['id'],[])
    evidence=tests.fetchall()
    return dict(variants=packs,docs=docs.fetchall(),tests=evidence,application_matrix=application_matrix(evidence),
                reviews=rows[:50],total=rows[0]['total'] if rows else 0,
                average=float(rows[0]['average']) if rows else None,more=len(rows)>50,
                batches=batches.fetchall(),images=images.fetchall(),specs=specs.fetchall())

def schema(p,data,path):
    url=release.absolute(path)
    if not release.origin():return None
    item={'@context':'https://schema.org','@type':'Product','@id':release.absolute('/products/'+p['slug']+'/')+'#product',
          'name':p['name'],'description':p['description'],'url':url}
    if p.get('category'):item['category']=p['category']
    properties=[{'@type':'PropertyValue','name':label,'value':p[key]}
                for key,label in [('fragrance_family','Scent family'),('notes_top','Top notes'),
                                  ('notes_middle','Middle notes'),('notes_base','Base notes')] if p.get(key)]
    if properties:item['additionalProperty']=properties
    if data['images']:item['image']=[release.absolute('/media/'+str(i['id'])+'.jpg') for i in data['images']]
    if len(data['variants'])==1:item['sku']=data['variants'][0]['sku']
    if data['total']:item['aggregateRating']={'@type':'AggregateRating','ratingValue':data['average'],'reviewCount':data['total']}
    return item

def lookup(c,sku):
    row=c.execute("""SELECT p.id,p.slug,p.name,p.description,p.origin_country,p.fragrance_family,p.notes_top,p.notes_middle,p.notes_base
        FROM products p JOIN variants v ON v.product_id=p.id
        WHERE v.active AND v.sku=%s AND """+release.product_condition(),(sku,)).fetchone()
    if not row:return None
    data=details(c,row)
    row.pop('id')
    row.update(url=release.absolute('/products/'+row['slug']+'/'),sku=sku,availability='confirm by enquiry',
               quote=release.absolute('/contact/?'+urlencode(dict(product=row['slug'],sku=sku))),
               images=[dict(url=release.absolute('/media/'+str(i['id'])+'.jpg'),alt=i['alt_text']) for i in data['images']],
               packs=[dict(sku=v['sku'],pack=v['pack_label']) for v in data['variants']],
               specifications=[dict(label=s['label'],value=s['value'],source=release.absolute('/documents/'+str(s['document_id'])+'/')) for s in data['specs']],
               application_matrix=[dict(application=m['application'],substrate=m['substrate'],outcomes=m['outcomes'],records=m['records'],sources=[release.absolute('/documents/'+str(i)+'/') for i in m['sources']]) for m in data['application_matrix']],
               documents=[dict(kind=d['kind'],issuer=d['issuer'],revision=d['revision'],
                    issued_on=str(d['issued_on']) if d['issued_on'] else None,
                    expires_on=str(d['expires_on']) if d['expires_on'] else None,
                    url=release.absolute('/documents/'+str(d['id'])+'/')) for d in data['docs']],
               applications=[dict(application=t['application'],method=t['method'],result=t['result'],
                    outcome=t['outcome'],substrate=t['substrate'],reviewed=t['reviewed'].isoformat(),
                    revision=t['revision'],
                    source=release.absolute('/documents/'+str(t['evidence_document_id'])+'/')) for t in data['tests']])
    return row
