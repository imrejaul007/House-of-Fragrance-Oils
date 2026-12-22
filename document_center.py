"""Read-only document finder; same product and document visibility as downloads."""
from flask import abort, request, g, jsonify
import release
from catalog import CURRENT

KINDS=("SDS","IFRA","COA","ALLERGEN","SPEC","ORIGIN","TEST")
PAGE=30

def search(c,q="",kind="",batch="",offset=0,limit=PAGE,issuer="",revision=""):
    conditions=[release.product_condition(),CURRENT]
    args=[]
    if kind:
        conditions.append("x.kind=%s")
        args.append(kind)
    if q:
        conditions.append("""(strpos(lower(p.name),lower(%s))>0 OR
            strpos(lower(p.slug),lower(%s))>0 OR EXISTS(SELECT 1 FROM variants v
            WHERE v.product_id=p.id AND v.active AND strpos(lower(v.sku),lower(%s))>0))""")
        args.extend([q,q,q])
    if issuer:
        conditions.append("lower(x.issuer)=lower(%s)")
        args.append(issuer)
    if revision:
        conditions.append("lower(x.revision)=lower(%s)")
        args.append(revision)
    if batch:
        conditions.append("""EXISTS(SELECT 1 FROM batches b WHERE b.product_id=p.id
            AND b.coa_document_id=x.id AND lower(b.batch_code)=lower(%s))""")
        args.append(batch)
    return c.execute("""SELECT x.id,x.kind,x.issuer,x.revision,x.issued_on,x.expires_on,
        p.name,p.slug FROM documents x JOIN products p ON p.id=x.product_id WHERE """
        +" AND ".join(conditions)+" ORDER BY lower(p.name),p.id,x.kind,x.id LIMIT %s OFFSET %s",
        (*args,limit+1,offset)).fetchall()

def api_page(db,args):
    from answers import bounds
    n,size=bounds(args)
    def clean(key):
        v=args.get(key,"")
        if not isinstance(v,str) or len(v)>120 or "\x00" in v:raise ValueError
        return v.strip()
    q,kind,batch=clean("query") or clean("q"),clean("kind").upper(),clean("batch")
    if kind and kind not in KINDS:raise ValueError
    issuer,revision=clean("issuer"),clean("revision")
    with db() as c:
        rows=search(c,q,kind,batch,n,size,issuer=issuer,revision=revision)
    return dict(items=[dict(product=r["name"],product_url=release.absolute("/products/"+r["slug"]+"/"),
        kind=r["kind"],issuer=r["issuer"],revision=r["revision"],
        issued_on=str(r["issued_on"]) if r["issued_on"] else None,
        expires_on=str(r["expires_on"]) if r["expires_on"] else None,
        url=release.absolute("/documents/"+str(r["id"])+"/")) for r in rows[:size]],
        next_offset=n+size if len(rows)>size else None,
        note="Current reviewed records only; confirm applicability for the exact material.")

def register(app,page,db):
    @app.get("/api/discovery/v1/documents")
    def documents_api():
        try:return jsonify(api_page(db,request.args))
        except ValueError:abort(400)

    @app.get("/documents/")
    def document_center():
        q=request.args.get("q","").strip()
        kind=request.args.get("kind","").strip().upper()
        batch=request.args.get("batch","").strip()
        issuer=request.args.get("issuer","").strip()
        revision=request.args.get("revision","").strip()
        offset=request.args.get("offset","0")
        if len(q)>120 or len(batch)>120 or len(issuer)>120 or len(revision)>120 or "\x00" in q+batch+issuer+revision or (kind and kind not in KINDS):
            abort(400)
        if not offset.isascii() or not offset.isdigit() or len(offset)>5 or int(offset)%PAGE or int(offset)>9990:
            abort(400)
        n=int(offset)
        # Unfiltered visits show a bounded first page. Query variants remain noindex.
        with db() as c:
            rows=search(c,q,kind,batch,n,issuer=issuer,revision=revision)
        if n and not rows:
            abort(404)
        g.eligible=bool(rows)
        return page("Technical document finder",
            summary="Find current reviewed documents by material, active pack code, document type, exact issuer, revision or batch reference.",
            document_finder=True,document_rows=rows[:PAGE],document_kinds=KINDS,
            q=q,kind=kind,batch=batch,issuer=issuer,revision=revision,document_offset=n,
            document_previous=max(0,n-PAGE) if n else None,
            document_next=n+PAGE if len(rows)>PAGE and n+PAGE<=9990 else None)
