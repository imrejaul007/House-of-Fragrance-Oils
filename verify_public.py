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
        self.robots=[]
        self.descriptions=[]
        self.h1=0
        self.jsonld=False
        self.schemas=[]

    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=='link' and a.get('rel')=='canonical':self.canonicals.append(a.get('href'))
        if tag=='meta' and a.get('name')=='robots':self.robots.append(a.get('content',''))
        if tag=='meta' and a.get('name')=='description':self.descriptions.append(a.get('content','').strip())
        if tag=='h1':self.h1+=1
        if tag=='script' and a.get('type')=='application/ld+json':self.jsonld=True

    def handle_data(self,data):
        if self.jsonld:self.schemas.append(json.loads(data))

    def handle_endtag(self,tag):
        if tag=='script':self.jsonld=False


def verify(client):
    base=release.origin()
    if not (base and release.live()):raise ValueError('A private copy of the approved public release is required.')
    release.validate()
    failures=[]
    pages=set()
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
    return dict(pages=len(pages),failures=failures)


if __name__=='__main__':
    from app import app
    result=verify(app.test_client(use_cookies=False))
    print(json.dumps(result,indent=2))
    raise SystemExit(bool(result['failures']))
