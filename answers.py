"""Rank passages from the same content visible on the storefront."""
import re
from content_library import GUIDE_CONTENT, BUSINESS_CONTENT, MARKET_GUIDES, LOCALIZED_BUYING
import catalog, release

def tokens(text):
    aliases={'samples':'sample','sampling':'sample','bulk':'wholesale','oils':'oil',
             'uae':'dubai','quotations':'quote','quotation':'quote','pricing':'price'}
    return {aliases.get(t,t) for t in re.findall(r'\w+',text.casefold())
            if t not in ('the','and','an','in','a','to','for','i','how','can','do','is','where','are')}

def guides(query='',language=''):
    terms=tokens(query)
    results=[]
    for prefix,items,kind in [('/learn/',GUIDE_CONTENT,'learning'),('/',BUSINESS_CONTENT,'business'),
            ('/market-guides/',MARKET_GUIDES,'market'),('/l/',LOCALIZED_BUYING,'localized')]:
        for key,guide in items.items():
            lang=key if kind=='localized' else 'en'
            path=prefix+key+('/buying-guide/' if kind=='localized' else '/')
            if (language and lang!=language) or not release.available(path):continue
            passages=[guide['intro']]+[h+' — '+s for h,s in guide['sections']]
            score,passage=max(((len(tokens(v)&terms),v) for v in passages),key=lambda t:t[0])
            if terms and terms==tokens(key):score+=15
            score+=4*len(tokens(guide['title'])&terms)+8*len(tokens(key)&terms)
            if terms and not score:continue
            results.append((score,dict(title=guide['title'],type=kind,language=lang,
                status='reviewed' if release.review(path) else 'editorial_draft',
                url=release.absolute(path),excerpt=passage[:650],
                reviewed_on=(release.review(path) or {}).get('date'),
                sources=[{'name':name,'url':url} for name,url in guide.get('sources',[])
                         if url.startswith('https://')])))
    return [r for _,r in sorted(results,key=lambda pair:(-pair[0],pair[1]['url']))]

def bounds(args):
    n=args.get('offset',0)
    limit=args.get('limit',25)
    if isinstance(n,bool) or isinstance(limit,bool):raise ValueError
    n,limit=int(n),int(limit)
    if not 0<=n<=2147483647 or not 1<=limit<=100:raise ValueError
    return n,limit

def catalog_page(db,args):
    n,limit=bounds(args)
    def clean(key):
        value=args.get(key,'')
        if not isinstance(value,str) or len(value)>120 or '\x00' in value:raise ValueError
        return value.strip()
    q=clean('query') or clean('q')
    with db() as c:
        rows=catalog.search(c,q,clean('family'),clean('department'),clean('application'),
                    args.get('available') in ('1',True),args.get('evidence') in ('1',True),
                    offset=n,limit=limit,outcome=clean('outcome'),pack=clean('pack'),
                    document=clean('document'),collection=clean('collection'))
    for row in rows:
        row['pack_details']=release.absolute('/products/'+row['slug']+'/')
        cover=row.pop('cover',None)
        if cover:
            row['image']={'url':release.absolute('/media/'+str(cover['id'])+'.jpg'),'alt':cover['alt']}
        row['url']=release.absolute('/products/'+row['slug']+'/')
        row['recorded_stock']=row.pop('has_stock')
    return dict(items=rows[:limit],next_offset=n+limit if len(rows)>limit else None,availability='confirm by enquiry')
