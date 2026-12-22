"""Pack snapshots and private exports shared by the basket and enquiry form."""
import csv
import hashlib
import hmac
import io
import json
from flask import abort, current_app, jsonify, Response, session, url_for
from content_library import read

LABELS = read('basket_labels.json')


def language(value):
    return value if value in LABELS else 'en'


def basket_url(lang):
    return url_for('ops.basket',lang=lang) if lang!='en' else url_for('ops.basket')


def signature(rows, token, lang):
    # Bind the visible product and pack identity to the browser's form token.
    # A changed price or stock count does not constitute an offer.
    items = [[r[key] for key in ('id','product_id','slug','name','sku','pack_label','quantity')]
             for r in rows]
    body = json.dumps([token,lang,items],separators=(',',':')).encode()
    return hmac.new(current_app.secret_key.encode(),body,hashlib.sha256).hexdigest()


def pack_signature(row, token):
    """Bind a product-page pack form to material and pack identity, not price or stock."""
    values=[row[key] for key in ('id','product_id','slug','name','sku','pack_label')]
    values.append(str(row.get('weight_g')) if row.get('weight_g') is not None else None)
    body=json.dumps(['product-pack-v1',token,values],separators=(',',':')).encode()
    return hmac.new(current_app.secret_key.encode(),body,hashlib.sha256).hexdigest()


def current_pack(row, token, submitted):
    return (isinstance(submitted,str) and len(submitted)==64 and submitted.isascii()
            and hmac.compare_digest(pack_signature(row,token),submitted))


def check_snapshot(rows, token, lang, submitted):
    if (not rows or len(rows)!=len(session.get('basket',{})) or not token
            or not submitted.isascii() or not hmac.compare_digest(signature(rows,token,lang),submitted)):
        abort(409)


def spreadsheet_value(value):
    if not isinstance(value,str):
        return value
    # Spreadsheet programs may execute formulas even in quoted CSV fields.
    if value.lstrip(' \t\r\n\ufeff').startswith(('=','+','-','@','＝','＋','－','＠')) or value.startswith(('\t','\r','\n')):
        return "'"+value
    return value


def reference_estimate(rows):
    """Base pack merchandise arithmetic only; never mix currencies or fill missing prices."""
    if not rows:return None
    currency=rows[0].get('currency')
    if not currency or any(r.get('currency')!=currency or r.get('price_minor') is None for r in rows):
        return None
    return dict(currency=currency,total_minor=sum(r['price_minor']*r['quantity'] for r in rows))


def download(rows, kind):
    if not rows or len(rows)!=len(session.get('basket',{})):
        abort(409)
    fields=('sku','pack_label','quantity','name','slug')
    items=[{k:row[k] for k in fields} for row in rows]
    if kind=='csv':
        output=io.StringIO(newline='')
        writer=csv.writer(output,quoting=csv.QUOTE_ALL)
        writer.writerow(fields)
        for item in items:
            writer.writerow(spreadsheet_value(item[k]) for k in fields)
        response=Response(output.getvalue().encode('utf-8-sig'),mimetype='text/csv')
    elif kind=='json':
        response=jsonify(items=items,request_submitted=False,stock_reserved=False)
    else:
        abort(404)
    response.headers['Content-Disposition']=f'attachment; filename="house-quote-request.{kind}"'
    return response
