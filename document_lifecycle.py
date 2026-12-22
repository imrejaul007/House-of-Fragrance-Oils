"""Staff-only revision replacement. Never infer a replacement from dates or revision strings."""
from flask import abort, request, redirect, session, url_for
from operations import bp, db, staff_required, guard, field, number, audit, view
import release

REPLACEABLE=('SDS','IFRA','ALLERGEN','SPEC','ORIGIN')
RECORDS="""SELECT d.id,d.product_id,d.kind,d.issuer,d.revision,d.issued_on,d.expires_on,
    d.verified_at,d.reviewed_by,d.xmin::text AS version,
    (d.content IS NOT NULL) AS has_file,
    (d.verified_at IS NOT NULL AND d.content IS NOT NULL
       AND (d.issued_on IS NULL OR d.issued_on<=current_date)
       AND (d.expires_on IS NULL OR d.expires_on>=current_date)) AS current
    FROM documents d"""


def impact(c,did):
    return c.execute("""SELECT
        (SELECT count(*) FROM product_specs WHERE document_id=%s AND approved_at IS NOT NULL) AS approved_claims,
        (SELECT count(*) FROM application_tests WHERE evidence_document_id=%s AND approved_at IS NOT NULL) AS approved_tests,
        (SELECT count(*) FROM batches WHERE coa_document_id=%s) AS linked_batches""",(did,did,did)).fetchone()


def replaceable(old,new):
    return (old['id']!=new['id'] and old['kind'] in REPLACEABLE and
        bool(old['verified_at'] and old['has_file'] and new['current']) and
        all(old[k]==new[k] for k in ('product_id','kind','issuer')))


@bp.route('/staff/document/<int:did>/replacement/',methods=['GET','POST'])
@staff_required
def document_replacement(did):
    if request.method=='GET':
        n=release.offset_arg(50)
        with db() as c:
            old=c.execute(RECORDS+" WHERE d.id=%s",(did,)).fetchone()
            if not old:abort(404)
            history=c.execute("""SELECT s.*,d.revision,d.issuer FROM document_supersessions s
                JOIN documents d ON d.id=s.replacement_document_id WHERE s.old_document_id=%s""",(did,)).fetchone()
            prior=c.execute("""SELECT s.old_document_id,d.revision,s.decided_at
                FROM document_supersessions s JOIN documents d ON d.id=s.old_document_id
                WHERE s.replacement_document_id=%s ORDER BY s.decided_at DESC,s.old_document_id LIMIT 50""",(did,)).fetchall()
            counts=impact(c,did)
            candidates=[]
            if old['kind'] in REPLACEABLE and old['verified_at'] and old['has_file'] and not history:
                candidates=c.execute(RECORDS+""" WHERE d.product_id=%s AND d.kind=%s AND d.issuer=%s AND d.id<>%s
                    AND d.verified_at IS NOT NULL AND d.content IS NOT NULL
                    AND (d.issued_on IS NULL OR d.issued_on<=current_date)
                    AND (d.expires_on IS NULL OR d.expires_on>=current_date)
                    ORDER BY d.id DESC LIMIT 51 OFFSET %s""",(old['product_id'],old['kind'],old['issuer'],did,n)).fetchall()
            product=c.execute("SELECT name,slug FROM products WHERE id=%s",(old['product_id'],)).fetchone()
        return view('Document replacement review',replacement_old=old,replacement_candidates=candidates[:50],
                    replacement_history=history,replacement_prior=prior,replacement_impact=counts,
                    replacement_product=product,replacement_supported=old['kind'] in REPLACEABLE,
                    **release.paging(candidates,n,50))
    guard()
    if request.form.get('confirm')!='yes':abort(400)
    target=number('replacement_id',1,9223372036854775807)
    old_version=field('old_version',20)
    new_version=field('replacement_version',20)
    reason=field('reason',1200)
    if '\x00' in reason or target==did:abort(400)
    with db() as c:
        rows=c.execute(RECORDS+" WHERE d.id=ANY(%s) ORDER BY d.id FOR UPDATE",([did,target],)).fetchall()
        byid={row['id']:row for row in rows}
        if did not in byid or target not in byid:abort(404)
        old,new=byid[did],byid[target]
        if (old['version']!=old_version or new['version']!=new_version
                or not replaceable(old,new) or c.execute("""SELECT 1 FROM document_supersessions
                    WHERE old_document_id IN (%s,%s)""",(did,target)).fetchone()):
            abort(409)
        c.execute("""INSERT INTO document_supersessions(old_document_id,replacement_document_id,
            previous_verified_at,previous_reviewed_by,decided_by,reason)
            VALUES(%s,%s,%s,%s,%s,%s)""",(did,target,old['verified_at'],old['reviewed_by'],session['staff'],reason))
        # All existing current-document queries suppress the old record; original claim and
        # report links stay intact, never migrate automatically to new evidence.
        c.execute("UPDATE documents SET verified_at=NULL,reviewed_by=NULL WHERE id=%s",(did,))
        audit(c,'supersede','document',did)
    return redirect(url_for('ops.document_replacement',did=did),303)
