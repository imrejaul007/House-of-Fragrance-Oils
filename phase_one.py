"""Read-only operating snapshot. No customer records, credentials or seller values."""
from content_library import GUIDE_CONTENT, COLLECTIONS
from pilot import OILS, GROUPS
from taxonomy import slug

REQUIRED = ('seller','/about/','/policies/','/samples/','/wholesale/')


def checks():
    import release
    guides = ['/learn/'+k+'/' for k,v in GUIDE_CONTENT.items() if v.get('worksheet')]
    pages = ['/collections/fragrance-oils/'+slug(k)+'/'
             for k,v in COLLECTIONS['collections'].items() if v.get('worksheet')]
    return dict(https_origin_configured=bool(release.origin()),
                public_mode=release.live(),seller_fields_missing=release.seller_issues(),
                approvals_missing=[k for k in REQUIRED if not release.review(k)],
                pilot_pages_unreviewed=[k for k in guides+pages if not release.review(k)],
                proposed_oils=len(OILS),proposed_sets=len(GROUPS))


def snapshot(c):
    counts = c.execute("""
    WITH oils AS (
        SELECT p.id,p.state FROM products p
        JOIN collections co ON co.id=p.collection_id
        JOIN departments d ON d.id=co.department_id
        WHERE p.state IN ('draft','approved') AND (d.slug='fragrance-oils' OR EXISTS (
            SELECT 1 FROM product_collections pc JOIN collections cc ON cc.id=pc.collection_id
            JOIN departments dd ON dd.id=cc.department_id
            WHERE pc.product_id=p.id AND dd.slug='fragrance-oils'))
    )
    SELECT (SELECT count(*) FROM oils) AS oil_records,
           (SELECT count(*) FROM oils WHERE state='approved') AS approved_oils,
           (SELECT count(*) FROM variants v JOIN oils o ON o.id=v.product_id
            WHERE v.active AND o.state='approved') AS active_oil_packs,
           (SELECT count(*) FROM variants v JOIN oils o ON o.id=v.product_id
            WHERE v.active AND o.state='approved' AND v.available_qty>0) AS packs_with_recorded_stock,
           (SELECT count(*) FROM enquiries WHERE created_at >= now()-interval '30 days'
            AND status='new' AND staff_notified_at IS NULL) AS recent_unnotified,
           (SELECT max(version) FROM schema_migrations) AS schema_version
    """).fetchone()
    from measurement import weekly
    return dict(**checks(), inventory_and_inbox=dict(counts),weekly=weekly(c))


def pack_records(c, offset=0, limit=None):
    from catalog import REPORT
    # Each row describes a pack. Multiple collection memberships never multiply packs.
    return c.execute(f"""
        SELECT p.slug,p.name,p.state,v.sku,v.pack_label,v.active,v.available_qty,v.price_minor,v.currency,
               ARRAY(SELECT DISTINCT t.application FROM {REPORT}
                     WHERE t.product_id=p.id AND t.outcome='passed' ORDER BY t.application) AS passed_applications,
               ARRAY(SELECT DISTINCT t.application FROM {REPORT}
                     WHERE t.product_id=p.id AND t.outcome='failed' ORDER BY t.application) AS failed_applications,
               (coalesce(v.price_minor,0)>0 AND nullif(trim(v.currency),'') IS NOT NULL) AS priced,
               EXISTS(SELECT 1 FROM product_images i WHERE i.product_id=p.id
                      AND i.approved_at IS NOT NULL AND trim(i.alt_text)<>'') AS has_photo_with_alt,
               ARRAY(SELECT DISTINCT d.kind FROM documents d WHERE d.product_id=p.id
                     AND d.verified_at IS NOT NULL AND d.content IS NOT NULL
                     AND (d.issued_on IS NULL OR d.issued_on<=current_date)
                     AND (d.expires_on IS NULL OR d.expires_on>=current_date)
                     ORDER BY d.kind) AS document_kinds
        FROM products p LEFT JOIN variants v ON v.product_id=p.id
        WHERE p.state IN ('approved','draft') ORDER BY p.slug,v.sku LIMIT %s OFFSET %s
    """, (limit,offset))


if __name__=='__main__':
    import argparse, json
    parser=argparse.ArgumentParser()
    parser.add_argument('--database',action='store_true')
    parser.add_argument('--packs',action='store_true',help='Export private JSON Lines from the configured database')
    args=parser.parse_args()
    if not (args.database or args.packs):
        print(json.dumps(checks(),indent=2))
    else:
        from database import db
        with db() as c:
            c.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
            if args.packs:
                for row in pack_records(c):
                    print(json.dumps(row,default=str))
            else:
                print(json.dumps(snapshot(c),indent=2,default=str))
