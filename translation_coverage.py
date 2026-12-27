"""Private catalogue translation coverage and translator worklists.

Never create translated claims, approve rows, or expose unreviewed text publicly.
"""
import csv
import hashlib
import json

from source_intake import safe_cell


def language_codes():
    from localization import LOCALES
    return tuple(LOCALES)


def source_hash(name, description):
    return hashlib.sha256(json.dumps([name,description],ensure_ascii=False,separators=(",", ":")).encode("utf-8")).hexdigest()


def coverage(connection):
    locales = language_codes()
    sql = """
        SELECT l.locale,s.state,count(p.id) AS eligible,
            count(p.id) FILTER (WHERE t.product_id IS NULL) AS missing,
            count(p.id) FILTER (WHERE t.product_id IS NOT NULL AND t.approved_at IS NULL) AS draft,
            count(p.id) FILTER (WHERE t.approved_at IS NOT NULL) AS reviewed
        FROM unnest(%s::text[]) l(locale)
        CROSS JOIN (VALUES ('draft'),('approved')) s(state)
        LEFT JOIN products p ON p.state=s.state
        LEFT JOIN product_translations t ON t.product_id=p.id AND t.locale=l.locale
        GROUP BY l.locale,s.state ORDER BY l.locale,s.state
    """
    rows = [dict(zip(("locale","product_state","eligible","missing","draft","reviewed"),row))
            for row in connection.execute(sql,(list(locales),))]
    return {"languages":len(locales), "coverage":rows,
        "note":"Counts cover recorded House draft and approved products, not private source rows or complete website UI translations."}


def worklist(connection, locale, output, product_state="approved", after_id=0, limit=1000):
    if locale not in language_codes() or product_state not in ("draft","approved") or after_id<0 or not 1<=limit<=10000:
        raise ValueError("Invalid translation worklist filters")
    writer=csv.writer(output,quoting=csv.QUOTE_ALL)
    writer.writerow(("product_id","product_slug","locale","product_state","source_name","source_description",
                     "source_sha256","translation_status","draft_name","draft_description","review_reference"))
    for pid,slug,state,name,description,tname,tdescription,status in connection.execute("""
        SELECT p.id,p.slug,p.state,p.name,coalesce(p.description,''),t.name,t.description,
               CASE WHEN t.product_id IS NULL THEN 'missing' ELSE 'draft' END
        FROM products p
        LEFT JOIN product_translations t ON t.product_id=p.id AND t.locale=%s
        WHERE p.state=%s AND p.id>%s AND t.approved_at IS NULL
        ORDER BY p.id LIMIT %s
    """,(locale,product_state,after_id,limit)):
        row=(pid,slug,locale,state,name,description,source_hash(name,description),status,tname or "",tdescription or "","")
        writer.writerow(safe_cell(value) for value in row)


def main(args):
    import psycopg
    import sys
    with psycopg.connect() as connection:
        connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        if args.command=="translation-coverage":
            result=coverage(connection)
        else:
            try:
                worklist(connection,args.locale,sys.stdout,args.product_state,args.after_id,args.limit)
            except ValueError as e:
                raise SystemExit(str(e)) from None
            return
    print(json.dumps(result,ensure_ascii=False,sort_keys=True))
