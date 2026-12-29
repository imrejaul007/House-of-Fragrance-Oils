import measurement
from money import EXPONENTS
import basket_support
import release
import hashlib, hmac, os, re, secrets, uuid
from functools import wraps
from flask import g, Blueprint, abort, request, session, redirect, url_for, render_template, jsonify, Response
from werkzeug.security import check_password_hash, generate_password_hash
import psycopg
from psycopg.rows import dict_row

bp=Blueprint('ops',__name__)
from database import db
def csrf():
    if 'ops_csrf' not in session: session['ops_csrf']=secrets.token_urlsafe(32)
    return session['ops_csrf']
def guard():
    token=session.get('ops_csrf','')
    submitted=request.form.getlist('csrf')
    # Duplicate, non-ASCII and oversized form values are malformed input. In
    # particular compare_digest raises TypeError on non-ASCII str input.
    if (not isinstance(token,str) or not token or not token.isascii() or len(token)>128
        or len(submitted)!=1 or not submitted[0].isascii() or not submitted[0]
        or len(submitted[0])>128 or not hmac.compare_digest(token,submitted[0])):
        abort(400)
def view(title,**kw): return render_template('operations.html',title=title,csrf=csrf(),**kw)
def field(name,n=200,required=True):
    v=request.form.get(name,'').strip()
    if len(v)>n or (required and not v): abort(400)
    return v
def number(name,low=0,high=100000000):
    try: v=int(request.form.get(name,''))
    except ValueError: abort(400)
    if not low<=v<=high: abort(400)
    return v
def audit(c,action,kind,key):
    c.execute('INSERT INTO audit_events(staff_id,action,object_type,object_id) VALUES(%s,%s,%s,%s)',(session['staff'],action,kind,str(key)))
def staff_required(fn):
    @wraps(fn)
    def wrapped(*a,**kw):
        with db() as c:
            s=c.execute('SELECT id FROM staff WHERE id=%s AND active',(session.get('staff'),)).fetchone()
        if not s: return redirect(url_for('ops.staff_login'))
        return fn(*a,**kw)
    return wrapped
def customer_required(fn):
    @wraps(fn)
    def wrapped(*a,**kw):
        if not valid_customer(): return redirect(url_for('ops.account'))
        return fn(*a,**kw)
    return wrapped
def valid_customer():
    if not session.get('customer'):return False
    with db() as c:r=c.execute("SELECT auth_version FROM customers WHERE id=%s",(session['customer'],)).fetchone()
    if not r or r['auth_version']!=session.get('auth_version'):
        session.pop('customer',None);session.pop('auth_version',None);return False
    return True
def attempt(c,scope):
    # Trust no forwarded IP headers. A reverse proxy must also rate-limit auth.
    key=hashlib.sha256((scope+'|'+(request.remote_addr or '')).encode()).hexdigest()
    row=c.execute("""INSERT INTO login_limits(key_hash,attempts,expires_at) VALUES(%s,1,now()+interval '15 minutes')
    ON CONFLICT(key_hash) DO UPDATE SET attempts=CASE WHEN login_limits.expires_at<now() THEN 1 ELSE login_limits.attempts+1 END,
    expires_at=CASE WHEN login_limits.expires_at<now() THEN now()+interval '15 minutes' ELSE login_limits.expires_at END RETURNING attempts""",(key,)).fetchone()
    return row['attempts']<=12
def auth_email():
    v=field('email',254).lower()
    if not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+',v): abort(400)
    return v
@bp.route('/staff/login/',methods=['GET','POST'])
def staff_login():
    if request.method=='POST':
        guard(); email=auth_email(); password=field('password',128)
        with db() as c:
            allowed=attempt(c,'staff')
            s=c.execute('SELECT id,password_hash FROM staff WHERE email=%s AND active',(email,)).fetchone()
            from identity import mfa_check
            valid=bool(allowed and s and check_password_hash(s['password_hash'],password) and mfa_check(c,s['id'],request.form.get('otp','')))
        if not allowed: abort(429)
        if not valid: return view('Staff sign in',login=True,error='Invalid credentials'),401
        session.clear();session['staff']=s['id']
        return redirect(url_for('ops.admin'))
    return view('Staff sign in',login=True)
@bp.post('/logout/')
def logout():
    guard();session.clear();return redirect('/')
@bp.get('/staff/')
@staff_required
def admin():
    q=request.args.get('q','').strip()[:120]
    try: offset=max(0,min(100000,int(request.args.get('offset',0))))
    except ValueError:abort(400)
    with db() as c:
        products=c.execute("SELECT id,slug,name,state,description,fragrance_family,origin_country,notes_top,notes_middle,notes_base FROM products WHERE name ILIKE %s OR slug ILIKE %s ORDER BY id DESC LIMIT 101 OFFSET %s",('%'+q+'%','%'+q+'%',offset)).fetchall()
        image_rows=c.execute("SELECT i.id,i.alt_text,i.approved_at,p.name,i.xmin::text AS version FROM product_images i JOIN products p ON p.id=i.product_id ORDER BY i.id DESC LIMIT 100").fetchall()
        enquiries=c.execute("SELECT id,name,email,country,request,status,staff_notified_at,receipt_sent_at FROM enquiries ORDER BY created_at DESC LIMIT 100").fetchall()
        collections=c.execute("SELECT co.id,d.name||' / '||co.name AS label FROM collections co JOIN departments d ON d.id=co.department_id ORDER BY label").fetchall()
        docs=c.execute("SELECT d.id,d.kind,d.revision,d.issuer,d.verified_at,p.name FROM documents d JOIN products p ON p.id=d.product_id ORDER BY d.id DESC LIMIT 100").fetchall()
        orders=c.execute("SELECT id,status,currency,destination FROM orders ORDER BY created_at DESC LIMIT 100").fetchall()
        pending_reviews=c.execute('SELECT id,rating,body,published_at FROM reviews ORDER BY created_at DESC LIMIT 100').fetchall()
        markets=c.execute("SELECT country_code,country_name,approved_at FROM market_profiles ORDER BY country_name").fetchall()
        articles=c.execute('SELECT id,slug,language_code,title,approved_at FROM articles ORDER BY updated_at DESC LIMIT 100').fetchall()
        funnel=measurement.dashboard(c)
        weekly=measurement.weekly(c)
        metrics=c.execute("SELECT event,sum(count) AS total FROM metrics_daily WHERE day>=current_date-29 GROUP BY event").fetchall()
        wholesale_rows=c.execute('SELECT w.*,c.email FROM wholesale_accounts w JOIN customers c ON c.id=w.customer_id ORDER BY w.customer_id DESC LIMIT 100').fetchall()
        reward_rows=c.execute("SELECT r.*,c.email FROM redemption_requests r JOIN customers c ON c.id=r.customer_id WHERE r.status='requested' ORDER BY r.created_at LIMIT 100").fetchall()
    from localization import LOCALES
    return view('Staff dashboard',admin=True,locale_options=LOCALES,wholesale_rows=wholesale_rows,reward_rows=reward_rows,products=products[:100],q=q,image_rows=image_rows,next_admin=url_for('ops.admin',q=q,offset=offset+100) if len(products)>100 else None,enquiries=enquiries,collections=collections,docs=docs,orders=orders,markets=markets,metrics=metrics,weekly=weekly,funnel=funnel,pending_reviews=pending_reviews,articles=articles)
@bp.post('/staff/product/')
@staff_required
def product_create():
    guard(); key=field('slug',120)
    if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*',key): abort(400)
    with db() as c:
        p=c.execute("INSERT INTO products(slug,name,collection_id,description,fragrance_family) VALUES(%s,%s,%s,%s,%s) RETURNING id",(key,field('name'),number('collection_id',1),field('description',4000,False),field('family',100,False) or None)).fetchone()
        audit(c,'create_draft','product',p['id'])
    return redirect(url_for('ops.admin'))
@bp.post('/staff/product/<int:pid>/state/')
@staff_required
def product_state(pid):
    guard();state=field('state',20)
    if state not in ('draft','approved','archived') or (state=='approved' and request.form.get('confirm')!='yes'): abort(400)
    with db() as c:
        if not c.execute("UPDATE products SET state=%s WHERE id=%s RETURNING id",(state,pid)).fetchone(): abort(404)
        audit(c,state,'product',pid)
    return redirect(url_for('ops.admin'))
@bp.post('/staff/product/<int:pid>/variant/')
@staff_required
def variant(pid):
    guard();currency=field('currency',3).upper()
    sku=field('sku',100)
    if currency not in EXPONENTS or any(ch in sku for ch in '|\r\n\t'): abort(400)
    with db() as c:
        v=c.execute("""INSERT INTO variants(product_id,sku,pack_label,price_minor,currency,available_qty,active)
        VALUES(%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(sku) DO NOTHING RETURNING id""",(pid,sku,field('pack_label',100),number('price_minor',1),currency,number('stock'),request.form.get('active')=='yes')).fetchone()
        if not v: abort(409)
        audit(c,'create','variant',v['id'])
    return redirect(url_for('ops.admin'))
@bp.post('/staff/document/<int:did>/verify/')
@staff_required
def doc_verify(did):
    from datetime import date
    guard()
    withdraw=request.form.get('withdraw')=='yes'
    if not withdraw and request.form.get('confirm')!='yes':abort(400)
    with db() as c:
        d=c.execute("SELECT issued_on,expires_on,xmin::text AS version FROM documents WHERE id=%s AND content IS NOT NULL FOR UPDATE",(did,)).fetchone()
        if not d:abort(404)
        if request.form.get('version',d['version'])!=d['version']:abort(409)
        if not withdraw and c.execute('SELECT 1 FROM document_supersessions WHERE old_document_id=%s',(did,)).fetchone():abort(409)
        if withdraw:
            c.execute("UPDATE documents SET verified_at=NULL,reviewed_by=NULL WHERE id=%s",(did,))
        else:
            def validity(name):
                if name not in request.form:return d[name]
                raw=field(name,10,False)
                if not raw:return None
                try:return date.fromisoformat(raw)
                except ValueError:abort(400)
            start,end=validity('issued_on'),validity('expires_on')
            today=c.execute("SELECT current_date AS today").fetchone()['today']
            if (start and start>today) or (end and end<today):abort(400)
            c.execute("UPDATE documents SET issued_on=%s,expires_on=%s,verified_at=now(),reviewed_by=%s WHERE id=%s",(start,end,session['staff'],did))
        audit(c,'withdraw' if withdraw else 'verify','document',did)
    return redirect(url_for('ops.catalog_records',section='documents') if 'version' in request.form else url_for('ops.admin'))
@bp.get('/staff/document/<int:did>/')
@staff_required
def doc_preview(did):
    with db() as c: d=c.execute("SELECT content FROM documents WHERE id=%s",(did,)).fetchone()
    if not d or not d['content']: abort(404)
    return Response(bytes(d['content']),mimetype='application/pdf',headers={'Content-Disposition':'attachment; filename="review-document.pdf"','Cache-Control':'no-store'})
@bp.get('/documents/<int:did>/')
def document(did):
    with db() as c:
        d=c.execute("""SELECT d.content FROM documents d JOIN products p ON p.id=d.product_id
        WHERE d.id=%s AND """+release.product_condition()+""" AND d.verified_at IS NOT NULL AND (d.issued_on IS NULL OR d.issued_on<=current_date) AND (d.expires_on IS NULL OR d.expires_on>=current_date)""",(did,)).fetchone()
    if not d or not d['content']: abort(404)
    return Response(bytes(d['content']),mimetype='application/pdf',headers={'Content-Disposition':'attachment; filename="technical-document.pdf"','Cache-Control':'no-store'})
@bp.post('/staff/enquiry/<uuid:eid>/')
@staff_required
def enquiry_status(eid):
    guard(); status=field('status',20)
    if status not in ('new','reviewed','quoted','closed'): abort(400)
    with db() as c:
        if not c.execute('UPDATE enquiries SET status=%s WHERE id=%s RETURNING id',(status,eid)).fetchone(): abort(404)
        audit(c,status,'enquiry',eid)
    return redirect(url_for('ops.admin'))
@bp.route('/account/',methods=['GET','POST'])
def account():
    if request.method=='POST':
        guard();email=auth_email();password=field('password',128);mode=field('mode',20)
        with db() as c:
            allowed=attempt(c,'customer')
            if allowed and mode=='register':
                if len(password)<12: abort(400)
                customer=c.execute('INSERT INTO customers(email,name,password_hash) VALUES(%s,%s,%s) ON CONFLICT(email) DO NOTHING RETURNING id,auth_version',(email,field('name',120),generate_password_hash(password))).fetchone()
            elif allowed and mode=='login':
                customer=c.execute('SELECT id,password_hash,auth_version FROM customers WHERE email=%s',(email,)).fetchone()
                if not customer or not customer['password_hash'] or not check_password_hash(customer['password_hash'],password): customer=None
            else: customer=None
        if not allowed: abort(429)
        if not customer: return view('Customer account',account_form=True,error='Unable to sign in or register'),400
        basket=session.get('basket',{});choice=session.get('metrics_choice','no');session.clear();session['metrics_choice']=choice;session['customer']=customer['id'];session['auth_version']=customer['auth_version'];session['basket']=basket
        return redirect(url_for('ops.account'))
    if not valid_customer(): return view('Customer account',account_form=True)
    with db() as c:
        orders=c.execute("SELECT o.id,o.status,o.currency,o.created_at FROM orders o JOIN customers c ON c.id=o.customer_id WHERE o.customer_id=%s AND c.verified_at IS NOT NULL ORDER BY o.created_at DESC LIMIT 100",(session['customer'],)).fetchall()
        points=c.execute('SELECT coalesce(sum(points),0) AS total FROM loyalty_ledger WHERE customer_id=%s',(session['customer'],)).fetchone()
        profile=c.execute('SELECT name,email,verified_at FROM customers WHERE id=%s',(session['customer'],)).fetchone()
    return view('My account',account=True,orders=orders,points=points['total'],profile=profile)
@bp.post('/basket/add/')
def add():
    guard();vid=number('variant_id',1);qty=number('quantity',1,10000)
    with db() as c:
        chosen=c.execute("SELECT v.id,v.product_id,v.sku,v.pack_label,v.weight_g,p.slug,p.name FROM variants v JOIN products p ON p.id=v.product_id WHERE v.id=%s AND v.active AND "+release.product_condition(),(vid,)).fetchone()
        if not chosen:abort(404)
        # Card forms bind the rendered SKU, pack label and product to the chosen id.
        # Other existing pack forms remain supported.
        fields={'card_product':'slug','card_sku':'sku','card_pack':'pack_label'}
        if any(key in request.form for key in fields):
            if any(len(request.form.getlist(key))!=1 or request.form[key]!=chosen[column] for key,column in fields.items()):
                abort(409)
        if 'pack_identity' in request.form:
            proofs=request.form.getlist('pack_identity')
            if len(proofs)!=1 or not basket_support.current_pack(chosen,session['ops_csrf'],proofs[0]):
                abort(409)
    basket=session.get('basket',{})
    if len(basket)>=30 and str(vid) not in basket:return limit_error()
    total=basket.get(str(vid),0)+qty
    if total>10000:return limit_error()
    basket[str(vid)]=total
    session['basket']=basket
    measurement.record('basket_add')
    return return_to_basket()
@bp.post('/basket/remove/')
def remove():
    guard();b=session.get('basket',{});b.pop(str(number('variant_id',1)),None);session['basket']=b
    return return_to_basket()
def basket_rows(c, lang='en', lock=False):
    b=session.get('basket',{})
    if not b:return []
    query="""SELECT v.id,v.sku,v.pack_label,v.price_minor,v.currency,v.available_qty,
        p.id AS product_id,coalesce(t.name,p.name) AS name,p.slug,t.locale,
        EXISTS (SELECT 1 FROM collections co JOIN departments d ON d.id=co.department_id
          WHERE co.id=p.collection_id AND co.slug!='discovery-sets' AND d.slug='fragrance-oils') AS oil_art,
        (SELECT id FROM product_images WHERE product_id=p.id AND approved_at IS NOT NULL
         AND trim(alt_text)<>'' ORDER BY sort_order,id LIMIT 1) AS image_id
      FROM variants v JOIN products p ON p.id=v.product_id
      LEFT JOIN product_translations t ON t.product_id=p.id AND t.locale=%s AND t.approved_at IS NOT NULL
      WHERE v.id=ANY(%s) AND v.active AND """+release.product_condition()+" ORDER BY v.id"
    if lock:query+=" FOR SHARE OF p,v"
    rows=c.execute(query,(lang,[int(k) for k in b])).fetchall()
    for row in rows:
        row['quantity']=b[str(row['id'])]
        prefix='/l/'+lang if row['locale'] else ''
        row['product_url']=prefix+'/products/'+row['slug']+'/'
    return rows


def return_to_basket():
    return redirect(basket_support.basket_url(basket_support.language(request.form.get('lang'))))


@bp.get('/basket/export.<kind>')
def basket_export(kind):
    if kind not in ('csv','json'):abort(404)
    with db() as c:
        rows=basket_rows(c,basket_support.language(request.args.get('lang')))
    return basket_support.download(rows,kind)


@bp.get('/basket/')
def basket():
    from localization import LOCALES, LABELS
    from enquiries import LABELS as ENQUIRY
    lang=basket_support.language(request.args.get('lang'))
    session.setdefault('basket_nonce',secrets.token_urlsafe(24))
    with db() as c:rows=basket_rows(c,lang)
    missing=sorted(set(session.get('basket',{}))-{str(r['id']) for r in rows})
    context=dict(missing=missing,total_packs=sum(r['quantity'] for r in rows),
                 locale=lang,basket_ui=basket_support.LABELS[lang])
    if lang!='en':
        return render_template('localized.html',title=context['basket_ui']['title'],
            ui=LOCALES[lang],labels=LABELS[lang],packs=rows,csrf=csrf(),
            notice=ENQUIRY[lang]['flow_disclaimer'],**context)
    from bundle_offers import enabled as bundle_enabled
    return view('Quote basket',basket=True,rows=rows,signed_in=valid_customer(),
                bundle_available=bundle_enabled() and 2<=len(rows)<=15 and not missing,
                reference_estimate=basket_support.reference_estimate(rows) if not missing else None,
                snapshot=basket_support.signature(rows,session['basket_nonce'],lang),**context)


@bp.post('/basket/request/')
@customer_required
def basket_request():
    guard();destination=field('destination',200);notes=field('notes',2000,False)
    with db() as c:
        rows=basket_rows(c,lock=True)
        if not rows or len(rows)!=len(session.get('basket',{})): abort(409)
        customer=c.execute('SELECT name,email FROM customers WHERE id=%s',(session['customer'],)).fetchone()
        if not customer: abort(403)
        nonce=session.get('basket_nonce')
        basket_support.check_snapshot(rows,nonce,'en',request.form.get('snapshot',''))
        key=hashlib.sha256(('basket:'+str(session['customer'])+':'+nonce).encode()).hexdigest()
        created=c.execute("""INSERT INTO enquiries(id,name,email,country,request,channel,landing,market,submission_key)
            VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(submission_key) DO NOTHING RETURNING id""",
            (uuid.uuid4(),customer['name'],customer['email'],destination,notes or 'Basket quote',*measurement.attribution(),key)).fetchone()
        if created:
            eid=created['id']
            for r in rows:
                c.execute('INSERT INTO enquiry_items(enquiry_id,variant_id,quantity) VALUES(%s,%s,%s)',(eid,r['id'],r['quantity']))
        else:
            eid=c.execute("SELECT id FROM enquiries WHERE submission_key=%s",(key,)).fetchone()['id']
    if created:measurement.record('basket_quote')
    session.pop('basket',None)
    session.pop('basket_nonce',None)
    session['last_enquiry']=str(eid)
    session['enquiry_lang']='en'
    return redirect(url_for('receipt'),303)
@bp.route('/staff/market/',methods=['POST'])
@staff_required
def market_save():
    guard();code=field('code',2).upper();currency=field('currency',3,False).upper()
    if not re.fullmatch('[A-Z]{2}',code) or (currency and not re.fullmatch('[A-Z]{3}',currency)):abort(400)
    approved=request.form.get('confirm')=='yes'
    with db() as c:
        c.execute("""INSERT INTO market_profiles(country_code,country_name,currency,sourcing_summary,shipping_summary,customs_summary,approved_at)
        VALUES(%s,%s,%s,%s,%s,%s,CASE WHEN %s THEN now() ELSE NULL END) ON CONFLICT(country_code) DO UPDATE SET country_name=excluded.country_name,currency=excluded.currency,sourcing_summary=excluded.sourcing_summary,shipping_summary=excluded.shipping_summary,customs_summary=excluded.customs_summary,approved_at=excluded.approved_at""",(code,field('name',100),currency or None,field('sourcing',4000),field('shipping',2000,False),field('customs',2000,False),approved))
        audit(c,'save','market',code)
    return redirect(url_for('ops.admin'))
@bp.get('/markets/')
@bp.get('/markets/<code>/')
def markets(code=None):
    with db() as c:
        if code:
            market=c.execute('SELECT * FROM market_profiles WHERE country_code=%s AND approved_at IS NOT NULL',(code.upper(),)).fetchone()
            if not market:abort(404)
            return view(market['country_name']+' sourcing',market=market)
        rows=c.execute('SELECT country_code,country_name FROM market_profiles WHERE approved_at IS NOT NULL ORDER BY country_name').fetchall()
    g.eligible=bool(rows)
    return view('International markets',markets=rows)

@bp.post('/basket/update/')
def basket_update():
    guard();vid=number('variant_id',1);qty=number('quantity',1,10000)
    b=session.get('basket',{})
    if str(vid) not in b:abort(404)
    with db() as c:
        if not c.execute("SELECT v.id FROM variants v JOIN products p ON p.id=v.product_id WHERE v.id=%s AND v.active AND "+release.product_condition(),(vid,)).fetchone():abort(409)
    b[str(vid)]=qty;session['basket']=b
    return return_to_basket()

@bp.post('/basket/clear-unavailable/')
def basket_clear_unavailable():
    guard()
    with db() as c:rows=basket_rows(c)
    session['basket']={str(r['id']):r['quantity'] for r in rows}
    return return_to_basket()

@bp.post('/basket/product-packs/')
def basket_product_packs():
    guard()
    products=request.form.getlist('product')
    ids=request.form.getlist('variant_id')
    quantities=request.form.getlist('quantity')
    proofs=request.form.getlist('pack_identity')
    if (len(products)!=1 or not products[0] or len(products[0])>200
            or not 1<=len(ids)<=30 or len(ids)!=len(quantities) or len(ids)!=len(proofs)
            or len(set(ids))!=len(ids)):
        abort(400)
    wanted={}
    for key,qty,proof in zip(ids,quantities,proofs):
        if (not re.fullmatch('[1-9][0-9]{0,18}',key) or int(key)>9223372036854775807
                or (qty and not re.fullmatch('[0-9]{1,5}',qty)) or (qty and int(qty)>10000)):
            abort(400)
        if qty and int(qty)>0:
            wanted[key]=(int(qty),proof)
    if not wanted:
        return view('Choose pack quantities',message='No packs were added. Return to the product and enter at least one quantity.'),422
    with db() as c:
        rows=c.execute("""SELECT v.id,v.product_id,v.sku,v.pack_label,v.weight_g,p.slug,p.name
            FROM variants v JOIN products p ON p.id=v.product_id
            WHERE p.slug=%s AND v.id=ANY(%s) AND v.active AND """+release.product_condition(),
            (products[0],[int(key) for key in wanted])).fetchall()
    if (len(rows)!=len(wanted) or any(not basket_support.current_pack(
            row,session['ops_csrf'],wanted[str(row['id'])][1]) for row in rows)):
        return view('Review your pack choices',message='A selected pack or its material changed. No packs were added. Refresh the product page and review the current pack details.'),409
    basket=dict(session.get('basket',{}))
    for key,(qty,_) in wanted.items():
        basket[key]=basket.get(key,0)+qty
        if basket[key]>10000:return limit_error()
    if len(basket)>30:return limit_error()
    session['basket']=basket
    measurement.record('basket_bulk_add')
    return redirect(url_for('ops.basket'),303)


@bp.post('/basket/compare/')
def basket_compare():
    guard()
    products=request.form.getlist('product')
    ids=request.form.getlist('variant_id')
    quantities=request.form.getlist('quantity')
    if not (1<=len(products)<=4 and len(products)==len(ids)==len(quantities)
            and len(set(products))==len(products)):abort(400)
    wanted={}
    for product,key,n in zip(products,ids,quantities):
        if not key:continue
        if not (re.fullmatch('[1-9][0-9]{0,18}',key) and int(key)<=9223372036854775807
                and re.fullmatch('[0-9]{1,5}',n) and 1<=int(n)<=10000
                and key not in wanted):abort(400)
        wanted[key]=(product,int(n))
    if not wanted:
        return view('Choose a pack',message='Use Back and choose at least one pack to add to your quote basket.'),422
    with db() as c:
        rows=c.execute("""SELECT v.id,p.slug FROM variants v JOIN products p ON p.id=v.product_id
            WHERE v.id=ANY(%s) AND v.active AND """+release.product_condition(),
            ([int(key) for key in wanted],)).fetchall()
    if {str(r['id']):r['slug'] for r in rows}!={k:v[0] for k,v in wanted.items()}:
        return view('Review your comparison',message='A selected pack changed or is unavailable. No packs were added. Refresh the comparison and check your choices.'),409
    basket=dict(session.get('basket',{}))
    for key,(_,qty) in wanted.items():
        basket[key]=basket.get(key,0)+qty
        if basket[key]>10000:return limit_error()
    if len(basket)>30:return limit_error()
    session['basket']=basket
    measurement.record('basket_bulk_add')
    return redirect(url_for('ops.basket'),303)


@bp.post('/basket/bulk/')
def basket_bulk():
    guard()
    raw=field('lines',8000)
    wanted={}
    for line in raw.splitlines():
        if not line.strip():continue
        if line.count('|')!=1:abort(400)
        sku,qty=(v.strip() for v in line.split('|'))
        if not sku or len(sku)>100 or not qty.isascii() or not qty.isdigit() or len(qty)>5:abort(400)
        n=int(qty)
        if not 1<=n<=10000:abort(400)
        wanted[sku]=wanted.get(sku,0)+n
        if wanted[sku]>10000 or len(wanted)>30:return limit_error()
    if not wanted:abort(400)
    with db() as c:
        rows=c.execute("SELECT v.id,v.sku FROM variants v JOIN products p ON p.id=v.product_id WHERE v.sku=ANY(%s) AND v.active AND "+release.product_condition(),(list(wanted),)).fetchall()
    if len(rows)!=len(wanted):
        missing=sorted(set(wanted)-{r['sku'] for r in rows})
        return view('Quick order',quick_order=True,rows=[],q='',bulk_input=raw,error='No basket changes made. Unavailable or unknown SKU: '+', '.join(missing)),409
    b=dict(session.get('basket',{}))
    for r in rows:
        key=str(r['id']);n=b.get(key,0)+wanted[r['sku']]
        if n>10000:return limit_error()
        b[key]=n
    if len(b)>30:return limit_error()
    session['basket']=b
    measurement.record('basket_bulk_add')
    return redirect(url_for('ops.basket'))

def limit_error():
    return view('Basket limit',message='No changes were made. The quote basket accepts 30 different SKUs and up to 10,000 packs of each SKU. Review your existing quantity before adding more.'),400
