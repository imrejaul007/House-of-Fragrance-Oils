"""Exercise the configured release using in-process GETs. Makes no remote HTTP calls."""
import json
from html.parser import HTMLParser
from xml.etree import ElementTree as ET
from urllib.parse import urlsplit
import release


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.canonicals=[]
        self.lang=None
        self.alternates=[]
        self.robots=[]
        self.descriptions=[]
        self.h1=0
        self.jsonld=False
        self.schemas=[]
        self.social_images=[]
        self.social_alt=[]

    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=='html':self.lang=a.get('lang')
        if tag=='link' and a.get('rel')=='alternate' and 'hreflang' in a:
            self.alternates.append((a['hreflang'],a.get('href')))
        if tag=='link' and a.get('rel')=='canonical':self.canonicals.append(a.get('href'))
        if tag=='meta' and a.get('name')=='robots':self.robots.append(a.get('content',''))
        if tag=='meta' and a.get('name')=='description':self.descriptions.append(a.get('content','').strip())
        if tag=='meta' and a.get('property')=='og:image':self.social_images.append(a.get('content'))
        if tag=='meta' and a.get('property')=='og:image:alt':self.social_alt.append(a.get('content','').strip())
        if tag=='h1':self.h1+=1
        if tag=='script' and a.get('type')=='application/ld+json':self.jsonld=True

    def handle_data(self,data):
        if self.jsonld:self.schemas.append(json.loads(data))

    def handle_endtag(self,tag):
        if tag=='script':self.jsonld=False


def language_issues(groups):
    for url,(lang,links) in groups.items():
        if not links:continue
        targets=dict(links)
        if len(targets)!=len(links) or not lang or targets.get(lang)!=url:
            yield url,'duplicate language or missing self reference'
        for code,target in links:
            if target not in groups:
                yield url,'alternate missing from sitemap'
                continue
            other_lang,other_links=groups[target]
            if other_lang!=code or dict(other_links)!=targets:
                yield url,'alternate language or return links disagree'


def product_issues(url,schemas,base):
    products=[x for x in schemas if isinstance(x,dict) and x.get('@type')=='Product']
    if len(products)!=1:
        yield url,'expected one Product'
        return
    product=products[0]
    canonical_id=base+'/products/'+url.split('/products/',1)[1]+'#product'
    if product.get('url')!=url or product.get('@id')!=canonical_id:
        yield url,'product identity mismatch'
    if any(not isinstance(product.get(k),str) or not product[k].strip() for k in ('name','description')):
        yield url,'missing product description or name'


def gallery_issues(url,doc,listed,base):
    images=next((obj.get('image',[]) for obj in doc.schemas if isinstance(obj,dict)
                 and obj.get('@type')=='Product'),[])
    if not isinstance(images,list) or any(not isinstance(src,str) or not src.startswith(base+'/media/') for src in images):
        yield url,'unexpected product image source'
        return
    if len(set(images))!=len(images):
        yield url,'duplicate gallery image'
    if doc.social_images!=images[:1]:
        yield url,'social preview differs from the primary product photo'
    if images and (len(doc.social_alt)!=1 or not doc.social_alt[0]):
        yield url,'missing social preview image description'
    if url.startswith(base+'/products/') and listed!=images[:8]:
        yield url,'image sitemap disagrees with the product gallery'


def verify(client):
    base=release.origin()
    if not (base and release.live()):raise ValueError('A private copy of the approved public release is required.')
    release.validate()
    failures=[]
    pages=set()
    groups={}
    galleries={}
    def load(url):
        if not url.startswith(base+'/') or urlsplit(url).fragment:
            raise ValueError('Invalid canonical host or fragment in sitemap')
        res=client.get(url)
        if res.status_code!=200:failures.append((url,'HTTP '+str(res.status_code)))
        return res

    def locations(url,kind):
        xml=load(url).data
        root=ET.fromstring(xml)
        if root.tag!='{http://www.sitemaps.org/schemas/sitemap/0.9}'+kind or not 1<=len(root)<=50000 or len(xml)>50*1024*1024:
            raise ValueError('Malformed or oversized sitemap '+url)
        if kind=='urlset':
            for row in root:
                photos=row.findall('{http://www.google.com/schemas/sitemap-image/1.1}image/{*}loc')
                if photos:galleries[row.findtext('{*}loc')]=[x.text for x in photos]
        return [row.findtext('{*}loc') for row in root]

    index=base+'/sitemap.xml'
    if 'Sitemap: '+index not in load(base+'/robots.txt').get_data(as_text=True):
        failures.append(('/robots.txt','sitemap missing'))
    for part in locations(index,'sitemapindex'):
        for url in locations(part,'urlset'):
            if url in pages:
                failures.append((url,'duplicate sitemap entry'))
                continue
            pages.add(url)
            r=load(url)
            doc=Page()
            try:
                doc.feed(r.get_data(as_text=True))
                doc.close()
            except ValueError:
                failures.append((url,'invalid structured data or HTML'))
                continue
            groups[url]=(doc.lang,doc.alternates)
            if '/products/' in urlsplit(url).path:
                failures.extend(product_issues(url,doc.schemas,base))
                failures.extend(gallery_issues(url,doc,galleries.get(url,[]),base))
            if doc.canonicals!=[url]:failures.append((url,'canonical mismatch'))
            if doc.robots!=['index,follow'] or 'noindex' in r.headers.get('X-Robots-Tag','').lower():
                failures.append((url,'indexing blocked or ambiguous'))
            if doc.h1!=1 or len(doc.descriptions)!=1 or not doc.descriptions[0]:
                failures.append((url,'heading or description issue'))
            if any(not isinstance(obj,dict) or not obj.get('@type') for obj in doc.schemas):
                failures.append((url,'missing schema type'))
            if url.startswith(base+'/projects/') and not any(isinstance(x,dict) and x.get('@type')=='ItemList' for x in doc.schemas):
                failures.append((url,'project list markup missing'))
    for path in ('/account/','/basket/','/finder/','/cookies/','/international/ae/'):
        if 'noindex' not in load(base+path).headers.get('X-Robots-Tag','').lower():
            failures.append((path,'utility missing noindex'))
    failures.extend(language_issues(groups))
    return dict(pages=len(pages),listed_images=sum(map(len,galleries.values())),failures=failures)


if __name__=='__main__':
    from app import app
    result=verify(app.test_client(use_cookies=False))
    print(json.dumps(result,indent=2))
    raise SystemExit(bool(result['failures']))
