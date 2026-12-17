"""Read-only publication and catalog diagnostics for staff."""
import os
from datetime import datetime
from flask import request
from operations import bp, db, staff_required, view
import release
from catalog import CURRENT, REPORT

CHECKS = f"""
WITH audit AS (
    SELECT p.id,p.name,p.slug,p.state,co.name AS collection,
        array_remove(ARRAY[
            CASE WHEN nullif(btrim(p.description),'') IS NULL THEN 'Description' END,
            CASE WHEN nullif(btrim(p.origin_country),'') IS NULL THEN 'Origin' END,
            CASE WHEN NOT EXISTS(SELECT 1 FROM variants v WHERE v.product_id=p.id AND v.active)
                THEN 'Active pack' END,
            CASE WHEN EXISTS(SELECT 1 FROM variants v WHERE v.product_id=p.id AND v.active
                    AND (v.price_minor IS NULL OR nullif(btrim(v.currency),'') IS NULL))
                THEN 'Pack pricing' END,
            CASE WHEN NOT EXISTS(SELECT 1 FROM product_images i WHERE i.product_id=p.id
                    AND i.approved_at IS NOT NULL AND nullif(btrim(i.alt_text),'') IS NOT NULL)
                THEN 'Approved photo and alt text' END,
            CASE WHEN NOT EXISTS(SELECT 1 FROM documents d WHERE d.product_id=p.id
                    AND d.verified_at IS NOT NULL AND d.content IS NOT NULL
                    AND (d.issued_on IS NULL OR d.issued_on<=current_date)
                    AND (d.expires_on IS NULL OR d.expires_on>=current_date))
                THEN 'Current documents' END,
            CASE WHEN EXISTS(SELECT 1 FROM documents d WHERE d.product_id=p.id
                    AND d.verified_at IS NOT NULL AND d.content IS NOT NULL
                    AND (d.issued_on IS NULL OR d.issued_on<=current_date)
                    AND d.expires_on BETWEEN current_date AND current_date+30)
                THEN 'Document due for renewal' END,
            CASE WHEN NOT EXISTS(SELECT 1 FROM variants v WHERE v.product_id=p.id
                     AND v.active AND v.available_qty>0) THEN 'No recorded stock' END,
            CASE WHEN EXISTS(SELECT 1 FROM {REPORT} WHERE t.product_id=p.id AND t.outcome='failed')
                THEN 'Failed application test' END
        ],NULL) || CASE WHEN dep.slug='fragrance-oils' OR EXISTS (
              SELECT 1 FROM product_collections pc JOIN collections cc ON cc.id=pc.collection_id
              JOIN departments dd ON dd.id=cc.department_id
              WHERE pc.product_id=p.id AND dd.slug='fragrance-oils')
            THEN ARRAY(SELECT 'Check '||k FROM unnest(ARRAY['SDS','IFRA','ALLERGEN','SPEC']) AS kinds(k)
                     WHERE NOT EXISTS(SELECT 1 FROM documents x WHERE x.product_id=p.id
                         AND x.kind=k AND {CURRENT}))
            ELSE ARRAY[]::text[] END AS gaps
    FROM products p JOIN collections co ON co.id=p.collection_id
    JOIN departments dep ON dep.id=co.department_id
    WHERE p.state IN ('approved','draft')
)
"""


def review_status():
    keys = ('seller','/about/','/policies/','/wholesale/','/samples/')
    missing = [k for k in keys if not release.review(k)]
    fields = release.seller_issues()
    try:
        valid_cutoff = datetime.fromisoformat(os.getenv('NOTIFY_SINCE','')).tzinfo is not None
    except ValueError:
        valid_cutoff = False
    return dict(origin=release.origin(), public=release.live(), missing=missing, fields=fields,
                approved=sum(bool(release.review(k)) for k in release.COPY),
                total=len(release.COPY), collection_total=len(release.COLLECTIONS),
                reviewed_collections=sum(bool(release.review(k)) for k in release.COLLECTIONS),
                mail=valid_cutoff and all(os.getenv(k) for k in ('SMTP_HOST','SMTP_FROM','SOURCING_INBOX')))


@bp.get('/staff/readiness/')
@staff_required
def readiness():
    q = request.args.get('q','').strip()[:120]
    offset = release.offset_arg(50)
    with db() as c:
        stats = c.execute(CHECKS + """
            SELECT count(*) AS products, count(*) FILTER(WHERE state='approved') AS approved,
                count(*) FILTER(WHERE cardinality(gaps)>0) AS flagged,
                count(*) FILTER(WHERE state='approved' AND cardinality(gaps)>0) AS published_flags
            FROM audit""").fetchone()
        rows = c.execute(CHECKS + """
            SELECT * FROM audit WHERE cardinality(gaps)>0 AND
                (name ILIKE %s OR slug ILIKE %s OR collection ILIKE %s OR array_to_string(gaps,',') ILIKE %s)
            ORDER BY state, id LIMIT 51 OFFSET %s""", ('%'+q+'%',)*4+(offset,)).fetchall()
    return view('Publication review', readiness=review_status(), stats=stats, issues=rows[:50],
                q=q, **release.paging(rows,offset,50,q=q))


@bp.get('/staff/readiness/phase-one.json')
@staff_required
def pilot_status():
    from phase_one import snapshot
    from flask import jsonify
    with db() as c:
        response = jsonify(snapshot(c))
    response.headers['Cache-Control'] = 'private, no-store'
    return response


@bp.get('/staff/readiness/editorial.csv')
@staff_required
def editorial_register():
    """Read-only review checklist. All columns are fixed names, paths and hashes."""
    import io
    from flask import Response
    from review_inventory import export
    output = io.StringIO(newline='')
    export(output)
    return Response(output.getvalue(), mimetype='text/csv',
                    headers={'Content-Disposition':'attachment; filename=house-editorial-review.csv'})


@bp.get('/staff/readiness/packs.json')
@staff_required
def pack_register():
    from flask import jsonify
    from phase_one import pack_records
    offset = release.offset_arg(100)
    with db() as c:
        records = list(pack_records(c, offset=offset, limit=101))
    return jsonify(items=records[:100],next_offset=offset+100 if len(records)>100 else None,
                   note='Pack stock is recorded inventory. Check the scope of each document and test before quoting.')


@bp.get('/staff/readiness/translations/')
@staff_required
def translation_queue():
    from flask import abort
    from localization import LOCALES
    lang=request.args.get('lang','fr')
    state=request.args.get('state','pending')
    if lang not in LOCALES or state not in ('missing','draft','reviewed','pending','all'):
        abort(404)
    q=request.args.get('q','').strip()[:120]
    offset=release.offset_arg(50)
    sql="""
        WITH queue AS (
            SELECT p.id,p.slug,p.name,p.state AS product_state,t.name AS translated,
                CASE WHEN t.product_id IS NULL THEN 'missing'
                     WHEN t.approved_at IS NULL THEN 'draft' ELSE 'reviewed' END AS status
            FROM products p LEFT JOIN product_translations t
                ON t.product_id=p.id AND t.locale=%s
            WHERE p.state IN ('approved','draft')
                AND (p.name ILIKE %s OR p.slug ILIKE %s OR t.name ILIKE %s)
        )
    """
    params=(lang,)+('%'+q+'%',)*3
    with db() as c:
        totals=c.execute(sql+"""SELECT count(*) FILTER (WHERE status='missing') AS missing,
            count(*) FILTER (WHERE status='draft') AS draft,
            count(*) FILTER (WHERE status='reviewed') AS reviewed FROM queue""",params).fetchone()
        entries=c.execute(sql+"""SELECT * FROM queue WHERE status=%s OR %s='all'
            OR (%s='pending' AND status!='reviewed')
            ORDER BY product_state,status,id LIMIT 51 OFFSET %s""",
            params+(state,state,state,offset)).fetchall()
    return view('Translation review',queue_rows=entries[:50],totals=totals,queue_lang=lang,
                languages=LOCALES,queue_state=state,q=q,
                **release.paging(entries,offset,50,lang=lang,state=state,q=q))
