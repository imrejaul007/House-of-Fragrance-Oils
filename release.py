"""Public release policy shared by HTML, discovery tools and XML."""
import hashlib, json, os, re
from datetime import date
from urllib.parse import urlsplit, urlencode
from pathlib import Path
from flask import abort, g, redirect, request
from content_library import (BUSINESS_CONTENT, GUIDE_CONTENT, MARKET_GUIDES,
    LOCALIZED_BUYING, TOOL_CONTENT, GLOSSARY, PROJECT_CONTENT, collection_copy)
from taxonomy import GROUPS, slug

MANIFEST=json.loads(Path(__file__).with_name('content').joinpath('release.json').read_text())
SELLER=MANIFEST['seller']
COPY={**{'/'+k+'/':v for k,v in BUSINESS_CONTENT.items()},
      **{'/learn/'+k+'/':v for k,v in GUIDE_CONTENT.items()},
      **{'/market-guides/'+k+'/':v for k,v in MARKET_GUIDES.items()},
      **{'/l/'+k+'/buying-guide/':v for k,v in LOCALIZED_BUYING.items()},
      **{'/tools/'+k+'/':v for k,v in TOOL_CONTENT.items()},
      **{'/projects/'+k+'/':v for k,v in PROJECT_CONTENT.items()},'/glossary/':GLOSSARY}
COLLECTIONS={}
for group,children in GROUPS.items():
    root='/collections/'+slug(group)+'/'
    COLLECTIONS[root]=collection_copy(group)
    for child in children:
        COLLECTIONS[root+slug(child)+'/']=collection_copy(group,child)

def origin():
    raw=os.getenv('PUBLIC_ORIGIN','').strip().rstrip('/')
    try:
        u=urlsplit(raw)
        if (u.scheme=='https' and u.hostname and re.fullmatch(r'[a-z0-9.-]+',u.hostname)
            and not (u.path or u.query or u.fragment or '@' in u.netloc) and u.port in (None,443)):
            return 'https://'+u.hostname
    except ValueError:
        pass
    return None

def live():
    return os.getenv('PUBLIC_SITE')=='1'

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()).hexdigest()

SELLER_FIELDS=('name','email','dispatch','privacy','returns','terms','samples','minimums','response')

def seller_issues():
    missing=[k for k in SELLER_FIELDS if not isinstance(SELLER.get(k),str) or not SELLER[k].strip()]
    if 'email' not in missing and not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+',SELLER['email']):
        missing.append('email')
    return missing

def review(path):
    reviews=MANIFEST.get('reviews')
    if not isinstance(reviews,dict):return None
    entry=reviews.get(path,{})
    if not isinstance(entry,dict) or not isinstance(entry.get('reviewer'),str):return None
    value=COPY.get(path,COLLECTIONS.get(path))
    if path=='seller':value=SELLER
    if not value or not entry.get('reviewer','').strip() or entry.get('sha256')!=digest(value):
        return None
    try:
        if date.fromisoformat(entry['date'])<=date.today():return entry
    except (KeyError,ValueError,TypeError):
        pass
    return None

def available(path):
    return not live() or path not in COPY or bool(review(path))

def validate():
    if live():
        if not origin():raise RuntimeError('PUBLIC_SITE requires an HTTPS PUBLIC_ORIGIN')
        if not review('seller') or seller_issues():
            raise RuntimeError('A reviewed seller profile and policies are required')
        if not all(review(p) for p in ('/about/','/policies/','/wholesale/','/samples/')):
            raise RuntimeError('Review the business pages before launch')

def absolute(path):
    return (origin() or '')+path

def summary(value):
    value=' '.join(value.split())
    if len(value)<=160:return value
    short=value[:159].rsplit(' ',1)[0]
    complete=re.split(r'(?<=[.!?。])\s+',short)[0]
    if len(complete)>55 and complete[-1:] in '.!?。':return complete
    return short.rstrip(' ,.-')+'…'

def offset_arg(limit=100):
    raw=request.args.get('offset','0')
    if not re.fullmatch('[0-9]{1,9}',raw):abort(400)
    n=int(raw)
    if n%limit:abort(404)
    return n

def page_url(n,**filters):
    query={k:v for k,v in filters.items() if v and not (k=='sort' and v=='name' and not filters.get('q'))}
    if n:query['offset']=n
    return request.path+('?' + urlencode(query,doseq=True) if query else '')

def paging(rows,n,limit=100,**filters):
    if n and not rows:abort(404)
    return dict(prev_link=page_url(max(0,n-limit),**filters) if n else None,
                next_link=page_url(n+limit,**filters) if len(rows)>limit else None)

def canonical():
    if not origin():return None
    n=request.args.get('offset',type=int,default=0) if request.endpoint in (
        'shop','category','ops.knowledge','ops.localized_shop','detail','quick_order','ops.ifra_check','ops.wick_selector','ops.study_hub') else 0
    return absolute(page_url(n))

INDEX={'oil_launch','research_center','faq_center','home','projects','support_policy','shop','category','detail','learn','tools','glossary','info','service_hub',
       'market_guides','contact','international','ops.languages','ops.localized_shop',
       'ops.localized_product','ops.buying_guide','ops.knowledge','ops.markets',
       'ops.ifra_check','ops.wick_selector','ops.study_hub','ops.study_detail','document_center'}

def indexable():
    if getattr(g,'rendering_error',False):return False
    if not live() or request.method not in ('GET','HEAD') or request.endpoint not in INDEX:return False
    if request.path=='/finder/' or request.path.startswith('/international/') and request.path!='/international/':return False
    if 'offset' in request.args and request.endpoint not in ('shop','category','detail','ops.localized_shop','ops.knowledge','ops.study_hub'):return False
    if any(k!='offset' and not k.startswith('utm_') and k not in ('gclid','fbclid','msclkid') for k in request.args):return False
    return getattr(g,'eligible',True) and available(request.path)

def guard_request():
    if request.method not in ('GET','HEAD'):return
    path=request.path
    code=(request.view_args or {}).get('code')
    if code and code!=code.lower() and path.startswith(('/markets/','/international/','/market-guides/')):
        path=path.rsplit('/',2)[0]+'/'+code.lower()+'/'
    # The TLS terminator must set Host and enforce HTTPS on its public listener.
    if live() and request.endpoint!='health' and request.host.lower()!=urlsplit(origin()).netloc:
        return redirect(absolute(path)+('?' + request.query_string.decode('latin1') if request.query_string else ''),308)
    if path!=request.path:
        return redirect(path+('?' + request.query_string.decode('latin1') if request.query_string else ''),308)
    if not available(path):abort(404)
    if request.endpoint in ('shop','category','ops.knowledge','ops.localized_shop','detail','quick_order','ops.ifra_check','ops.wick_selector','ops.study_hub') and 'offset' in request.args:
        n=offset_arg(50 if request.endpoint=='detail' else 100)
        if not n or str(n)!=request.args['offset'] or len(request.args.getlist('offset'))!=1:
            return redirect(page_url(n,**{k:v for k,v in request.args.lists() if k!='offset'}),308)

def configure(app):
    validate()
    app.before_request(guard_request)
    app.jinja_env.globals.update(public_site=live,approved_link=available,review=review,
        seller=SELLER,seo_canonical=canonical,seo_summary=summary,can_index=indexable,
        absolute=absolute)

if __name__=='__main__':
    for key,value in {'seller':SELLER,**COPY,**COLLECTIONS}.items():
        print(key,digest(value))

def product_condition(alias='p'):
    approved=alias+".state='approved'"
    if not live():return approved
    return approved+f""" AND btrim({alias}.description)<>'' AND btrim({alias}.name)<>''
        AND EXISTS(SELECT 1 FROM variants ready WHERE ready.product_id={alias}.id AND ready.active)"""
