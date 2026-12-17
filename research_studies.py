"""Actual observations and separate staff review; never seed invented studies."""
import json
import re
from datetime import date
from decimal import Decimal,InvalidOperation
from flask import abort,g,jsonify,redirect,request,session,url_for
from psycopg.types.json import Jsonb
from operations import bp,db,guard,staff_required,field,audit,view
import release

TOPICS=("Fragrance performance","Candle testing","Diffuser testing","Perfumery",
        "Soap and cosmetics","Laundry and home care","Packaging","Quality and analytical methods")

PUBLIC_FIELDS="""id,slug,title,abstract,topic,author_name,conducted_on,materials,method,
    results,limitations,references_text,dataset,reviewer_name,reviewed_at"""

def observations(raw):
    """One sample, metric, unit and finite numeric observation per row; no implied result."""
    try:
        rows=json.loads(raw)
    except (ValueError,TypeError):abort(400)
    if not isinstance(rows,list) or not 1<=len(rows)<=100:abort(400)
    out=[]
    for row in rows:
        if not isinstance(row,dict) or set(row)!={"sample","metric","unit","value"}:abort(400)
        values={}
        for key,limit in (("sample",100),("metric",100),("unit",40),("value",40)):
            val=row[key]
            if not isinstance(val,str) or not val.strip() or len(val.strip())>limit or "\x00" in val:abort(400)
            values[key]=val.strip()
        try:
            value=Decimal(values["value"])
            if not value.is_finite() or abs(value)>Decimal("1000000000000") or value.as_tuple().exponent < -12:abort(400)
        except InvalidOperation:abort(400)
        out.append(values)
    return out

def study(c,key):
    return c.execute("SELECT "+PUBLIC_FIELDS+" FROM research_studies WHERE slug=%s AND status='published'",(key,)).fetchone()

@bp.get("/research/studies/")
def study_hub():
    n=release.offset_arg(100)
    with db() as c:
        rows=c.execute("""SELECT slug,title,abstract,topic,conducted_on FROM research_studies
            WHERE status='published' ORDER BY slug LIMIT 101 OFFSET %s""",(n,)).fetchall()
    g.eligible=bool(rows)
    return view("Reviewed research studies",study_hub=True,studies=rows[:100],summary="Actual experimental observations and limitations, separately reviewed for publication.",
                **release.paging(rows,n))

@bp.get("/research/studies/<key>/")
def study_detail(key):
    with db() as c:
        row=study(c,key)
    if not row:abort(404)
    schema=None
    if release.origin() and release.indexable():
        canonical=release.absolute(request.path)
        schema={"@context":"https://schema.org","@type":"ScholarlyArticle","headline":row["title"],
                "description":release.summary(row["abstract"]),"url":canonical,
                "author":{"@type":"Person","name":row["author_name"]},
                "datePublished":row["reviewed_at"].date().isoformat(),
                "publisher":{"@type":"Organization","name":release.SELLER["name"]},
                "about":row["topic"]}
    return view(row["title"],study_record=row,summary=row["abstract"],structured=schema)

@bp.get("/research/studies/<key>/data.json")
def study_dataset(key):
    with db() as c:
        row=study(c,key)
    if not row:abort(404)
    response=jsonify(study=row["slug"],title=row["title"],conducted_on=row["conducted_on"].isoformat(),
        observations=row["dataset"],method=row["method"],limitations=row["limitations"],
        note="Observations apply only to documented test conditions; not a universal performance claim.")
    response.headers["Cache-Control"]="no-store"
    return response

@bp.route("/staff/studies/",methods=["GET","POST"])
@staff_required
def staff_studies():
    if request.method=="POST":
        guard()
        key=field("slug",120)
        topic=field("topic",80)
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*",key) or topic not in TOPICS:abort(400)
        try:conducted=date.fromisoformat(field("conducted_on",10))
        except ValueError:abort(400)
        if conducted>date.today() or request.form.get("confirm")!="yes":abort(400)
        dataset=observations(field("dataset",10000))
        values=(key,field("title",200),field("abstract",600),topic,field("author",200),conducted,
                field("materials",1800),field("method",3000),field("results",3000),field("limitations",1800),
                field("references",1800),field("evidence_reference",300),Jsonb(dataset),session["staff"])
        with db() as c:
            row=c.execute("""INSERT INTO research_studies(slug,title,abstract,topic,author_name,conducted_on,
                materials,method,results,limitations,references_text,evidence_reference,dataset,created_by)
                VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT(slug) DO NOTHING RETURNING id""",values).fetchone()
            if not row:abort(409)
            audit(c,"create_draft","research_study",row["id"])
        return redirect(url_for("ops.staff_study",sid=row["id"]),303)
    n=release.offset_arg(100)
    with db() as c:
        rows=c.execute("SELECT id,title,slug,status,conducted_on FROM research_studies ORDER BY id DESC LIMIT 101 OFFSET %s",(n,)).fetchall()
    return view("Research publication workspace",staff_studies=True,study_topics=TOPICS,studies=rows[:100],**release.paging(rows,n))

@bp.route("/staff/studies/<int:sid>/",methods=["GET","POST"])
@staff_required
def staff_study(sid):
    if request.method=="POST":
        guard()
        action=field("action",20)
        with db() as c:
            row=c.execute("SELECT * FROM research_studies WHERE id=%s FOR UPDATE",(sid,)).fetchone()
            if not row:abort(404)
            if action=="publish":
                if row["status"]!="draft" or row["created_by"]==session["staff"]:abort(409)
                if request.form.get("confirm")!="yes":abort(400)
                c.execute("""UPDATE research_studies SET status='published',reviewed_by=%s,reviewer_name=%s,
                    reviewed_at=now() WHERE id=%s""",(session["staff"],field("reviewer",200),sid))
            elif action=="withdraw":
                if row["status"]=="withdrawn":abort(409)
                c.execute("UPDATE research_studies SET status='withdrawn',withdrawal_reason=%s WHERE id=%s",(field("reason",500),sid))
            else:abort(400)
            audit(c,action,"research_study",sid)
        return redirect(url_for("ops.staff_study",sid=sid),303)
    with db() as c:
        row=c.execute("SELECT * FROM research_studies WHERE id=%s",(sid,)).fetchone()
    if not row:abort(404)
    return view("Review research study",study_record=row,staff_study=True)

def api_page(db,args):
    from answers import bounds
    n,size=bounds(args)
    q=args.get("query",args.get("q",""))
    topic=args.get("topic","")
    if not isinstance(q,str) or len(q)>120 or "\x00" in q or not isinstance(topic,str) or (topic and topic not in TOPICS):
        raise ValueError
    with db() as c:
        rows=c.execute("""SELECT slug,title,abstract,topic,author_name,conducted_on,reviewed_at
            FROM research_studies WHERE status='published' AND (%s='' OR topic=%s)
            AND (%s='' OR strpos(lower(title||' '||abstract),lower(%s))>0)
            ORDER BY slug LIMIT %s OFFSET %s""",(topic,topic,q.strip(),q.strip(),size+1,n)).fetchall()
    return dict(items=[dict(title=r["title"],summary=r["abstract"],topic=r["topic"],author=r["author_name"],
        conducted_on=r["conducted_on"].isoformat(),reviewed_on=r["reviewed_at"].date().isoformat(),
        url=release.absolute("/research/studies/"+r["slug"]+"/"),
        observations=release.absolute("/research/studies/"+r["slug"]+"/data.json"))
        for r in rows[:size]],next_offset=n+size if len(rows)>size else None)

@bp.get("/api/discovery/v1/studies")
def studies_api():
    try:return jsonify(api_page(db,request.args))
    except ValueError:abort(400)
