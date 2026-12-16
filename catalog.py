"""Common catalog search and product evidence for the site and read-only clients."""
import release
from urllib.parse import urlencode

def search(c,q='',family='',department='',application='',available=False,evidence=False,sort='name',offset=0,limit=100,outcome=''):
    ordering={'name':'p.name,p.id','new':'p.created_at DESC,p.id DESC'}.get(sort,'p.name,p.id')
    params=['%'+q+'%','%'+q+'%','%'+q+'%','%'+q+'%','%'+q+'%','%'+q+'%',family,family,department,department,department,application,outcome,application,application,outcome,outcome,available,evidence,q,limit+1,offset]
    return c.execute("""SELECT p.slug,p.name,p.description,p.fragrance_family,p.origin_country,
        ARRAY(SELECT code.sku FROM variants code WHERE code.product_id=p.id AND code.active ORDER BY code.sku LIMIT 100) AS skus,
        (SELECT json_build_object('id',id,'alt',alt_text) FROM product_images WHERE product_id=p.id AND approved_at IS NOT NULL ORDER BY sort_order,id LIMIT 1) AS cover,
        EXISTS(SELECT 1 FROM variants v WHERE v.product_id=p.id AND v.active AND v.available_qty>0) AS has_stock,
        EXISTS(SELECT 1 FROM documents x WHERE x.product_id=p.id AND x.verified_at IS NOT NULL AND x.content IS NOT NULL AND (x.issued_on IS NULL OR x.issued_on<=current_date) AND (x.expires_on IS NULL OR x.expires_on>=current_date)) AS has_docs
        FROM products p JOIN collections co ON co.id=p.collection_id JOIN departments d ON d.id=co.department_id
        WHERE """+release.product_condition()+""" AND (p.name ILIKE %s OR p.description ILIKE %s OR p.notes_top ILIKE %s OR p.notes_middle ILIKE %s OR p.notes_base ILIKE %s OR EXISTS(SELECT 1 FROM variants v WHERE v.product_id=p.id AND v.active AND v.sku ILIKE %s))
        AND (%s='' OR p.fragrance_family=%s)
        AND (%s='' OR d.slug=%s OR EXISTS(SELECT 1 FROM product_collections pc JOIN collections cc ON cc.id=pc.collection_id JOIN departments dd ON dd.id=cc.department_id WHERE pc.product_id=p.id AND dd.slug=%s))
        AND ((%s='' AND %s='') OR EXISTS(SELECT 1 FROM application_tests t JOIN documents x ON x.id=t.evidence_document_id AND x.product_id=t.product_id AND x.kind='TEST' WHERE t.product_id=p.id AND (%s='' OR t.application=%s) AND (%s='' OR t.outcome=%s) AND t.approved_at IS NOT NULL AND x.verified_at IS NOT NULL AND x.content IS NOT NULL AND (x.issued_on IS NULL OR x.issued_on<=current_date) AND (x.expires_on IS NULL OR x.expires_on>=current_date)))
        AND (NOT %s OR EXISTS(SELECT 1 FROM variants v WHERE v.product_id=p.id AND v.active AND v.available_qty>0))
        AND (NOT %s OR EXISTS(SELECT 1 FROM documents x WHERE x.product_id=p.id AND x.verified_at IS NOT NULL AND x.content IS NOT NULL AND (x.issued_on IS NULL OR x.issued_on<=current_date) AND (x.expires_on IS NULL OR x.expires_on>=current_date)))
        ORDER BY EXISTS(SELECT 1 FROM variants exact WHERE exact.sku=%s AND exact.active AND exact.product_id=p.id) DESC, """+ordering+" LIMIT %s OFFSET %s",params).fetchall()

def details(c,p,offset=0):
    # Pipeline independent reads on the same connection in one network exchange.
    with c.pipeline():
        variants=c.execute("SELECT id,sku,pack_label,available_qty FROM variants WHERE product_id=%s AND active ORDER BY weight_g NULLS LAST,id",(p['id'],))
        docs=c.execute("SELECT id,kind,issuer,revision,issued_on,expires_on FROM documents WHERE product_id=%s AND verified_at IS NOT NULL AND content IS NOT NULL AND (issued_on IS NULL OR issued_on<=current_date) AND (expires_on IS NULL OR expires_on>=current_date)",(p['id'],))
        tests=c.execute("SELECT t.application,t.method,t.result,t.outcome,t.substrate,t.approved_at AS reviewed,d.revision,t.evidence_document_id FROM application_tests t JOIN documents d ON d.id=t.evidence_document_id AND d.product_id=t.product_id AND d.kind='TEST' WHERE t.product_id=%s AND t.approved_at IS NOT NULL AND d.verified_at IS NOT NULL AND d.content IS NOT NULL AND (d.issued_on IS NULL OR d.issued_on<=current_date) AND (d.expires_on IS NULL OR d.expires_on>=current_date)",(p['id'],))
        reviews=c.execute("SELECT r.rating,r.body,count(*) OVER() AS total,round(avg(r.rating) OVER(),2) AS average FROM reviews r JOIN order_items i ON i.id=r.order_item_id JOIN variants v ON v.id=i.variant_id WHERE v.product_id=%s AND r.published_at IS NOT NULL ORDER BY r.published_at DESC,r.id DESC LIMIT 51 OFFSET %s",(p['id'],offset))
        batches=c.execute("SELECT b.batch_code,b.coa_document_id FROM batches b JOIN documents d ON d.id=b.coa_document_id AND d.product_id=b.product_id AND d.kind='COA' WHERE b.product_id=%s AND d.verified_at IS NOT NULL AND d.content IS NOT NULL AND (d.issued_on IS NULL OR d.issued_on<=current_date) AND (d.expires_on IS NULL OR d.expires_on>=current_date)",(p['id'],))
        images=c.execute("SELECT id,alt_text FROM product_images WHERE product_id=%s AND approved_at IS NOT NULL ORDER BY sort_order,id",(p['id'],))
        specs=c.execute("SELECT s.label,s.value,s.document_id FROM product_specs s JOIN documents d ON d.id=s.document_id AND d.product_id=s.product_id WHERE s.product_id=%s AND d.verified_at IS NOT NULL AND d.content IS NOT NULL AND (d.issued_on IS NULL OR d.issued_on<=current_date) AND (d.expires_on IS NULL OR d.expires_on>=current_date) ORDER BY s.label",(p['id'],))

    rows=reviews.fetchall()
    return dict(variants=variants.fetchall(),docs=docs.fetchall(),tests=tests.fetchall(),
                reviews=rows[:50],total=rows[0]['total'] if rows else 0,
                average=float(rows[0]['average']) if rows else None,more=len(rows)>50,
                batches=batches.fetchall(),images=images.fetchall(),specs=specs.fetchall())

def schema(p,data,path):
    url=release.absolute(path)
    if not release.origin():return None
    item={'@context':'https://schema.org','@type':'Product','@id':release.absolute('/products/'+p['slug']+'/')+'#product',
          'name':p['name'],'description':p['description'],'url':url}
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
               documents=[dict(kind=d['kind'],issuer=d['issuer'],revision=d['revision'],
                    issued_on=str(d['issued_on']) if d['issued_on'] else None,
                    expires_on=str(d['expires_on']) if d['expires_on'] else None,
                    url=release.absolute('/documents/'+str(d['id'])+'/')) for d in data['docs']],
               applications=[dict(application=t['application'],method=t['method'],result=t['result'],
                    outcome=t['outcome'],substrate=t['substrate'],reviewed=t['reviewed'].isoformat(),
                    revision=t['revision'],
                    source=release.absolute('/documents/'+str(t['evidence_document_id'])+'/')) for t in data['tests']])
    return row
