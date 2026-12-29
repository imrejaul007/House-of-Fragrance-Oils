"""Quote requests carry validated catalog references and safe, editable destination fields."""
import hashlib, re, secrets, uuid
from flask import abort, redirect, request, session, url_for
import pycountry
import measurement, release, basket_support
from operations import basket_rows
from localization import LOCALES
from content_library import read
from projects import PROJECTS, available as project_available

LABELS=read('enquiry_labels.json')

DETAILS={'application':('Application',120),'city':('City',100),'postal':('Postal code',24),
         'currency':('Preferred currency',3),'documents':('Documents requested',250)}

def register(app,page,db):
    @app.get('/contact/received/')
    def receipt():
        if not session.get('last_enquiry'):abort(404)
        with db() as c:
            row=c.execute("SELECT status FROM enquiries WHERE id=%s",(session['last_enquiry'],)).fetchone()
        if not row:abort(404)
        lang=session.get('enquiry_lang','en')
        return page(LABELS[lang]['receipt'],lang=lang,receipt_status=LABELS[lang]['flow_'+row['status']],
            labels=LABELS[lang],receipt_ref=session['last_enquiry'])

    @app.route('/contact/',methods=['GET','POST'])
    def contact():
        posted=request.method=='POST'
        fields=(request.form if posted else request.args)
        pending=session.get('enquiry_tokens',[])
        if posted:
            submitted=fields.getlist('csrf')
            if (len(submitted)!=1 or not submitted[0] or len(submitted[0])>128
                or not submitted[0].isascii() or submitted[0] not in pending):
                abort(400)
            token=submitted[0]
        else:
            token=('basket.' if fields.get('basket')=='1' else '')+secrets.token_urlsafe(24)
            session['enquiry_tokens']=(pending+[token])[-8:]
        data={k:fields.get(k,'').strip() if posted else '' for k in ('name','email','country','request')}
        for key in DETAILS:data[key]=fields.get(key,'').strip() if posted else ''
        if not posted:
            purpose=fields.get('purpose')
            if purpose=='samples':
                data.update(request='Please quote paid evaluation samples. Confirm the exact grade, sample size, minimum order, availability and delivery cost before dispatch.',
                            documents='Current SDS, IFRA statement for the intended use and allergen disclosure')
            elif purpose=='wholesale':
                data['request']='Please quote wholesale quantities and confirm pack codes, volume breaks, minimums, lead time and freight to my destination.'
            elif purpose in ('launch','distribution'):
                data['request']=('I would like to discuss distribution in my market.' if purpose=='distribution'
                                 else 'Please help me plan my fragrance oil business from US$5,000.')
            elif purpose=='tests':
                data['request']='Please confirm whether a reviewed test is available for my application and base. Include the method, result and relevant report.'
            if not release.live() and fields.get('trial'):
                import pilot
                selected=fields.getlist('member') if 'choose' in fields or 'member' in fields else None
                brief=pilot.request_brief(fields['trial'],selected)
                if brief is None and selected is not None and fields['trial'] in pilot.GROUPS:
                    return page('Select trial samples',pilot_groups=pilot.groups(fields['trial']),
                                trial_error='Choose at least one candidate from this set. Select each reference only once.'),422
                if brief is None:
                    abort(404)
                data.update(brief)
            collection=fields.get('collection','')
            if collection in release.COLLECTIONS:
                from taxonomy import GROUPS, slug
                label=next(name for group,children in GROUPS.items() for name in [group,*children]
                           if slug(name)==collection.rstrip('/').split('/')[-1])
                data['request']=f'Please confirm sample options, pack sizes and availability for {label}.'
            project=PROJECTS.get(fields.get('project'))
            if project and project_available(fields.get('project')):data['application']=project[0]
            code=fields.get('country','')
            country=pycountry.countries.get(alpha_2=code.upper()) if len(code)==2 else None
            data['country']=country.name if country else ''
        product=fields.get('product','').strip()[:120]
        if not posted and product and fields.get('files')=='1':
            data['request']='Please send the current technical documents and confirm which batches they cover.'
        sku=fields.get('sku','').strip()[:100]
        lang=fields.get('lang','en')
        if lang not in LOCALES:lang='en'
        qty=fields.get('quantity','1')
        is_basket=token.startswith('basket.')
        rows=[]
        snapshot=''
        if is_basket:
            if product or sku or 'quantity' in fields:abort(400)
            with db() as c:rows=basket_rows(c,lang)
            if not rows or len(rows)!=len(session.get('basket',{})):
                if posted:abort(409)
                return redirect(basket_support.basket_url(lang))
            snapshot=basket_support.signature(rows,token,lang)
            if posted:basket_support.check_snapshot(rows,token,lang,fields.get('snapshot',''))
        elif 'snapshot' in fields:abort(400)
        def form(error='',status=200):
            return page(LABELS[lang]['heading'],labels=LABELS[lang],contact=True,csrf=token,fields=data,selected=product,
                selected_sku=sku,qty=qty,lang=lang,error=error,
                basket_packs=rows,snapshot=snapshot,basket_url=basket_support.basket_url(lang)),status
        if not posted:return form()
        if any(not data[k] or len(data[k])>n or '\x00' in data[k] for k,n in
               [('name',120),('email',254),('country',100),('request',4000)]):
            return form(LABELS[lang]['flow_invalid'],422)
        if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',data['email']):
            return form(LABELS[lang]['flow_email_error'],422)
        if any(len(data[k])>limit or any(ord(ch)<32 for ch in data[k]) for k,(_,limit) in DETAILS.items()):
            return form(LABELS[lang]['flow_optional_error'],422)
        if data['currency'] and not re.fullmatch('[A-Za-z]{3}',data['currency']):
            return form(LABELS[lang]['flow_code_error'],422)
        data['currency']=data['currency'].upper()
        brief='\n'.join([data['request']]+[label+' · '+data[k] for k,(label,_) in DETAILS.items() if data[k]])
        if len(brief)>4000:return form(LABELS[lang]['flow_invalid'],422)
        if sku and (not re.fullmatch('[0-9]{1,5}',qty) or not 1<=int(qty)<=10000):
            return form(LABELS[lang]['flow_quantity_error'],422)
        if any(len(fields.get(k,''))>n or '\x00' in fields.get(k,'') for k,n in [('sku',100),('product',120)]):
            return form(LABELS[lang]['flow_pack_error'],422)
        key=hashlib.sha256(token.encode()).hexdigest()
        with db() as c:
            pid=vid=None
            if is_basket:
                # Re-read under row locks before inserting any part of the request.
                rows=basket_rows(c,lang,lock=True)
                basket_support.check_snapshot(rows,token,lang,fields.get('snapshot',''))
            if product or sku:
                row=c.execute("""SELECT p.id,v.id AS variant FROM products p
                    LEFT JOIN variants v ON v.product_id=p.id AND v.active AND v.sku=%s
                    WHERE (%s='' OR p.slug=%s) AND (%s='' OR v.id IS NOT NULL)
                    AND """+release.product_condition(),(sku,product,product,sku)).fetchone()
                if not row:return form(LABELS[lang]['flow_pack_error'],422)
                pid,vid=row['id'],row['variant']
            result=c.execute("""INSERT INTO enquiries(id,name,email,country,request,product_id,language_code,submission_key,channel,landing,market)
                VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(submission_key) DO NOTHING RETURNING id""",
                (uuid.uuid4(),data['name'],data['email'].lower(),data['country'],brief,pid,lang,key,*measurement.attribution())).fetchone()
            if result and is_basket:
                c.cursor().executemany('INSERT INTO enquiry_items(enquiry_id,variant_id,quantity) VALUES(%s,%s,%s)',
                    [(result['id'],r['id'],r['quantity']) for r in rows])
            if result and vid:
                c.execute('INSERT INTO enquiry_items(enquiry_id,variant_id,quantity) VALUES(%s,%s,%s)',(result['id'],vid,int(qty)))
            eid=result['id'] if result else c.execute('SELECT id FROM enquiries WHERE submission_key=%s',(key,)).fetchone()['id']
        if result:measurement.record('basket_quote' if is_basket else 'enquiry')
        if is_basket:
            session.pop('basket',None)
            session.pop('basket_nonce',None)
        session['enquiry_tokens']=[k for k in pending if k!=token]
        session['last_enquiry']=str(eid)
        session['enquiry_lang']=lang
        return redirect(url_for('receipt'),303)
