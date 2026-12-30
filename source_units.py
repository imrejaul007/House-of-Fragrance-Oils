"""Maintenance only. Reconcile source units without inferring sellable packs."""
import argparse
import csv
from datetime import date
from decimal import Decimal
import io
import json
import re
import sys
from zipfile import ZipFile

FIELDS = ("candidate_id","pdf_page","amount","unit","evidence","reviewer","reviewed_on")
BASIS = {"kg": "kg", "L; 500ml; 250ml; 100ml": "volume",
         "unit-not-stated": "unit-not-stated", "no-price-listed": "no-price-listed"}


def index_rows(verified_archive, resolved):
    """After exact archive verification, align each index row to the resolved snapshot."""
    with ZipFile(io.BytesIO(verified_archive)) as archive:
        reader = csv.DictReader(io.StringIO(archive.read("master-private-identity-index.csv").decode("utf-8-sig")))
        result = []
        for section, (reference, _, count) in enumerate(resolved, 1):
            for number in range(1, count + 1):
                item = next(reader, None)
                code = f"M261208-S{section:02d}-R{number:06d}"
                if not item or item["master_candidate_id"] != code or item["source_row"] != str(number):
                    raise ValueError("Source index identity mismatch")
                basis = BASIS.get(item["unit_as_documented"])
                page = int(item["pdf_page"])
                if basis is None or not 1 <= page <= 385:
                    raise ValueError("Unknown basis or page")
                result.append((reference,code,page,basis,bool(item["product_label"].strip())))
        if next(reader, None) is not None:
            raise ValueError("Source index overflow")
        return result


def reconcile(db, rows, apply=False):
    """Store the verified basis in the parent snapshot transaction, preserving reviews."""
    expected = {(ref,code):(page,basis,named) for ref,code,page,basis,named in rows}
    if not expected or len(expected) != len(rows):
        raise ValueError("Missing or repeated candidate")
    stored = {(r[0],r[1]):tuple(r[2:]) for r in db.execute(
        "SELECT reference,source_code,pdf_page,basis,has_name FROM source_unit_basis "
        "WHERE reference=ANY(%s)", (sorted({r[0] for r in rows}),))}
    if any(expected.get(key) != item for key,item in stored.items()):
        raise ValueError("Existing source unit evidence conflicts with this snapshot")
    pending = [row for row in rows if row[:2] not in stored]
    if apply and pending:
        with db.cursor() as cur:
            with cur.copy("COPY source_unit_basis (reference,source_code,pdf_page,basis,has_name) FROM STDIN") as copy:
                for row in pending:
                    copy.write_row(row)
    return dict(rows=len(rows),new=len(pending),applied=apply,
                listed=sum(r[3] in ("kg","volume") for r in rows),
                omitted=sum(r[3]=="unit-not-stated" for r in rows),
                names_only=sum(r[3]=="no-price-listed" for r in rows))


def review_pages():
    """Derive the original unresolved candidate list from the verified section layout."""
    pages = {}
    for section, (_, basis, first, last, special) in enumerate(DECEMBER_LAYOUT, 1):
        if basis not in ("unit-not-stated", "no-price-listed"):
            continue
        n = 0
        for page in range(first, last + 1):
            for _ in range(special.get(page, 37)):
                n += 1
                pages[f"M261208-S{section:02d}-R{n:06d}"] = page
    return pages


def read_return(stream, *, validate_layout=False, full_sheet=False):
    pages = review_pages() if validate_layout or full_sheet else None
    reader = csv.reader(stream,strict=True)
    if next(reader,None) != list(FIELDS):
        raise ValueError("Use the exact unit confirmation columns")
    seen, rows = set(), []
    for n,row in enumerate(reader,2):
        if len(row)!=len(FIELDS) or n>100001:
            raise ValueError(f"Invalid return shape at line {n}")
        code,page,amount,unit,evidence,reviewer,day = row
        if (not re.fullmatch(r"M261208-S0[1-6]-R[0-9]{6}",code) or code in seen
                or not re.fullmatch(r"[1-9][0-9]{0,2}",page)):
            raise ValueError(f"Invalid or repeated candidate at line {n}")
        if pages is not None and pages.get(code) != int(page):
            raise ValueError(f"Unexpected candidate or changed PDF page at line {n}")
        seen.add(code)
        if not any(row[2:]):
            continue
        if (not re.fullmatch(r"(?:0|[1-9][0-9]{0,8})(?:\.[0-9]{1,3})?",amount)
                or Decimal(amount)<=0 or unit not in {"g","kg","ml","L"}
                or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}",day)
                or date.fromisoformat(day)>date.today()
                or not 1<=len(evidence)<=200 or not 1<=len(reviewer)<=120
                or any(not v.isprintable() or v!=v.strip() or v.casefold() in
                       {"unknown","pending","n/a","none","tbd","-"} for v in (evidence,reviewer))):
            raise ValueError(f"Missing or invalid evidence at line {n}")
        rows.append((code,int(page),Decimal(amount),unit,evidence,reviewer,date.fromisoformat(day)))
    if full_sheet and len(seen) != len(pages):
        raise ValueError(f"Original sheet missing {len(pages)-len(seen)} candidates")
    if not rows and not full_sheet:
        raise ValueError("No completed confirmations")
    return rows


def confirm(db, rows, apply=False):
    with db.transaction():
        if apply:
            db.execute("SELECT pg_advisory_xact_lock(812764322)")
        matched = {}
        for ref,code,page,basis,*existing in db.execute("""
            SELECT b.reference,b.source_code,b.pdf_page,b.basis,
                   u.amount,u.unit,u.evidence,u.reviewer,u.reviewed_on
            FROM source_unit_basis b LEFT JOIN source_unit_confirmations u USING(reference,source_code)
            WHERE b.source_code=ANY(%s)""",([r[0] for r in rows],)):
            if code in matched:
                raise ValueError("Ambiguous source identity")
            matched[code]=(ref,page,basis,tuple(existing))
        pending=[]
        for code,page,*proof in rows:
            found=matched.get(code)
            if not found or page!=found[1] or found[2] not in ("unit-not-stated","no-price-listed"):
                raise ValueError("Unknown candidate, wrong page or already documented unit")
            if found[3][0] is None:
                pending.append((found[0],code,*proof))
            elif tuple(proof)!=found[3]:
                raise ValueError("Conflicting evidence. No overwrite allowed")
        if apply and pending:
            with db.cursor() as cur:
                cur.executemany("""INSERT INTO source_unit_confirmations
                    (reference,source_code,amount,unit,evidence,reviewer,reviewed_on)
                    VALUES (%s,%s,%s,%s,%s,%s,%s)""",pending)
    return dict(completed=len(rows),new=len(pending),applied=apply,publications=0)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group(required=True)
    for opt in ("export","check","apply","audit-sheet"):
        group.add_argument("--"+opt,action="store_true")
    args=parser.parse_args()
    if not args.export:
        stream = io.TextIOWrapper(sys.stdin.buffer, encoding="utf-8-sig", newline="")
        try:
            rows = read_return(stream, validate_layout=True, full_sheet=args.audit_sheet)
        except (ValueError, csv.Error) as exc:
            parser.error(str(exc))
        if args.audit_sheet:
            total = len(review_pages())
            print(json.dumps(dict(expected=total, filled=len(rows), blank=total-len(rows),
                                  database_checked=False, applied=False)))
            return
    import psycopg
    with psycopg.connect() as db:
        if not args.apply:
            db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        if args.export:
            writer=csv.writer(sys.stdout)
            writer.writerow(FIELDS)
            for code,page in db.execute("""SELECT b.source_code,b.pdf_page FROM source_unit_basis b
                LEFT JOIN source_unit_confirmations u USING (reference,source_code)
                WHERE b.basis IN ('unit-not-stated','no-price-listed') AND u.unit IS NULL
                ORDER BY b.source_code"""):
                writer.writerow([code,page]+[""]*5)
            return
        result=confirm(db,rows,args.apply)
    print(json.dumps(result))



# Verified section digests and page geometry only. No names, supplier codes,
# stock counts or prices. Earlier installations used two reference formats.
DECEMBER_LAYOUT = (
    ("f35af5918aba5316b75f2b5968c74f8dd1109eb5e4a608a45396cb589e78697d", "kg", 1, 51, {1:34,51:32}),
    ("03a44e6722207bdef5610064fa9aa33af9e0ba2ca3c51b421273ed2373f38d58", "kg", 52, 117, {52:34,78:36,107:34,108:36,117:8}),
    ("793faaaf75dcc429a46c7d66c92338f98151bdd1f1d2938d802167275abedaed", "unit-not-stated", 118, 161, {118:34,161:28}),
    ("6b6794231264a9eb9f5ca05643de59d3a7fa162a2a4db76d0b8d22bb740b6008", "unit-not-stated", 162, 205, {162:34,205:15}),
    ("4c2c91f4fb08f088bfde96f6129bf444e6b2a708f771a20a3214a5dc8635bbb9", "volume", 206, 280, {206:34,216:34,227:34,250:36,271:35,280:2}),
    ("dbbbcdb60c7ee7b4cabf329b3bc424b1d96b3d915d175697cbaa6575c8fd4068", "no-price-listed", 281, 385, {281:34,385:10}),
)


def backfill_december(db):
    """Classify only an already imported, byte-for-byte verified complete set."""
    import hashlib
    db.execute("SELECT pg_advisory_xact_lock(812764322)")
    snapshots = list(db.execute(
        "SELECT reference,sha256,row_count FROM source_intakes WHERE sha256=ANY(%s)",
        ([entry[0] for entry in DECEMBER_LAYOUT],)))
    if len(snapshots) != len(DECEMBER_LAYOUT) or len({s[1] for s in snapshots}) != len(snapshots):
        return None
    records = []
    for section,(digest,basis,first,last,special) in enumerate(DECEMBER_LAYOUT,1):
        ref,_,count = next(s for s in snapshots if s[1]==digest)
        raw = list(db.execute("SELECT source_row,source_code,source_label FROM source_candidates "
                              "WHERE reference=%s ORDER BY source_row",(ref,)))
        actual = hashlib.sha256(json.dumps(raw,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()
        pages = [p for p in range(first,last+1) for _ in range(special.get(p,37))]
        if actual!=digest or len(raw)!=count or count!=len(pages):
            raise ValueError("Existing December snapshot failed integrity verification")
        for (n,code,_),page in zip(raw,pages):
            records.append((ref,code,page,basis,(section,n)!=(5,1855)))
    return reconcile(db,records,apply=True)


if __name__=="__main__":
    main()
