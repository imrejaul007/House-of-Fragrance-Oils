"""Buyer research, FAQs and destination navigation share release-aware sources."""
from flask import request, abort, g, jsonify
import answers
import release
from content_library import GUIDE_CONTENT, MARKET_GUIDES, BUSINESS_CONTENT, PROJECT_CONTENT
from taxonomy import GROUPS, slug

ALIASES = {'ae':'UAE Dubai Abu Dhabi','gb':'UK Britain','us':'USA America',
           'sa':'KSA','kr':'South Korea','ci':'Ivory Coast','cz':'Czech Republic Česko',
           'tr':'Turkey Türkiye','vn':'Vietnam Viet Nam Việt Nam','cd':'DR Congo DRC',
           'mx':'Mexico México','id':'Indonesia Bahasa Indonesia','ng':'Nigeria Nigerian',
           'eg':'Egypt مصر','ma':'Morocco Maroc المغرب','pk':'Pakistan پاکستان',
           'bd':'Bangladesh বাংলাদেশ','th':'Thailand ประเทศไทย','cl':'Chile','co':'Colombia',
           'se':'Sverige','dk':'Danmark','no':'Norge Noreg','fi':'Suomi',
           'be':'België Belgique','at':'Österreich','gr':'Ελλάδα','ro':'România',
           'hu':'Magyarország','lk':'ශ්‍රී ලංකාව இலங்கை','tw':'Taiwan 臺灣 台灣',
           'et':'ኢትዮጵያ','sn':'Sénégal','cm':'Cameroun','dz':'Algérie الجزائر',
           'tn':'Tunisie تونس','jo':'الأردن','kz':'Қазақстан Казахстан','pe':'Perú'}


def questions():
    if not release.available('/faq/'):
        return
    def item(topic, key, pair, path, name):
        question, answer = pair
        return dict(topic=topic, key=key, question=question, answer=answer,
                    source=path, label=name, review=release.review(path),
                    url=release.absolute('/faq/#'+key))

    for q, a in BUSINESS_CONTENT['faq']['sections']:
        yield item('Ordering', slug(q), (q,a), '/faq/', 'Ordering')
    for department, children in GROUPS.items():
        for child in children:
            key = slug(department)+'/'+slug(child)
            path = '/collections/'+key+'/'
            if release.live() and not release.review(path):
                continue
            record = release.COLLECTIONS[path]
            for q,a in [(record['q'],record['a']), *record.get('questions',[])]:
                yield item(department, key.replace('/','-')+'-'+slug(q), (q,a), path, child)
    for key, record in GUIDE_CONTENT.items():
        path='/learn/'+key+'/'
        if release.available(path):
            for q,a in record.get('faq',[]):
                yield item('Learning and technical guidance','guide-'+key+'-'+slug(q),(q,a),path,record['title'])
    for key, record in PROJECT_CONTENT.items():
        path='/projects/'+key+'/'
        if release.available(path):
            for q,a in record.get('faq',[]):
                yield item('Project sourcing','project-'+key+'-'+slug(q),(q,a),path,record['title'])
    for code, record in MARKET_GUIDES.items():
        path = '/market-guides/'+code+'/'
        if release.available(path):
            for q,a in record['sections']:
                if q.endswith('?'):
                    yield item('International', code+'-'+slug(q), (q,a), path, record['name'])


def research():
    for prefix, records in [('learn', GUIDE_CONTENT), ('market-guides', MARKET_GUIDES)]:
        for key, record in records.items():
            path = f'/{prefix}/{key}/'
            if release.available(path):
                yield dict(topic=record.get('cluster','International'), key=key,
                           label=record.get('name',record['title']), title=record['title'],
                           summary=record['intro'], sources=record.get('sources',[]),
                           review=release.review(path), worksheet=bool(record.get('worksheet')),
                           url=path, terms=' '.join(h+' '+p for h,p in record['sections']))


def select(rows, query, topic=''):
    terms = answers.tokens(query)
    ranked = []
    for row in rows:
        if topic and topic != row['topic']:
            continue
        if 'code' in row and query:
            # Stop words such as IN and TO are also valid country codes.
            if len(query)==2 and query.isascii() and query.isalpha():
                if {'uk':'gb'}.get(query.casefold(), query.casefold())==row['code']:
                    ranked.append((1,row))
            elif query.casefold() in (row['label']+' '+row['terms']).casefold():
                ranked.append((1,row))
            continue
        label = row['label']
        headline = row.get('question',row.get('title',label))
        body = row.get('answer',row.get('summary',''))+' '+row.get('terms','')
        direct = answers.tokens(label+' '+headline+' '+row['topic'])
        score = 4*len(terms & direct)+len(terms & answers.tokens(body)) if terms else 0
        if terms and not score:
            continue
        ranked.append((score,row))
    return [row for _,row in sorted(ranked,key=lambda pair:-pair[0])]


def args():
    q,topic = (request.args.get(k,'').strip() for k in ('q','topic'))
    if len(q)>120 or len(topic)>80 or '\x00' in q+topic:
        abort(400)
    return q,topic


def center(page, kind, rows, title, summary):
    q,topic = args()
    topics = list(dict.fromkeys(r['topic'] for r in rows))
    if topic and topic not in topics:
        abort(404)
    g.eligible = bool(rows)
    return page(title, summary=summary, center=kind, results=select(rows,q,topic),
                faq_sources=BUSINESS_CONTENT["faq"]["sources"] if kind=="faq" else [],
                q=q, topic=topic, topics=topics, trail=[('Home','/'),(title,request.path)])


def destinations(page, countries, profiles):
    rows=[]
    for c in countries:
        code=c['code']
        guide='/market-guides/'+code+'/'
        has_guide=code in MARKET_GUIDES and release.available(guide)
        rows.append(dict(topic='With buying guide' if has_guide else 'Enquiry only',
                         label=c['name'], url='/international/'+code+'/',
                         terms=code+' '+ALIASES.get(code,''), code=code,
                         guide=guide if has_guide else None, market=profiles.get(code)))
        if profiles.get(code) and not has_guide:
            rows[-1]['topic']='With market profile'
    return center(page,'destinations',rows,'International fragrance and maker supply enquiries',
                  'Choose a destination to prepare a sourcing request. Check the guide or market profile where available. Confirm delivery and freight for your exact packs.')


def question_page(q,topic,offset,limit):
    rows=select(questions(),q,topic)
    items=[dict(question=r['question'],answer=r['answer'],topic=r['topic'],
                url=r['url'],source=release.absolute(r['source']),
                status='reviewed' if r['review'] else 'editorial_draft',
                reviewed_on=r['review']['date'] if r['review'] else None)
           for r in rows[offset:offset+limit]]
    return dict(items=items,total=len(rows),
                next_offset=offset+limit if offset+limit<len(rows) else None)


def register(app,page):
    @app.get('/research/')
    def research_center():
        return center(page,'research',list(research()),'Fragrance research centre',
                      'Find sourcing methods, printable trial worksheets and country buying guides. Follow the references in each guide to check the evidence for your project.')

    @app.get('/faq/')
    def faq_center():
        record = BUSINESS_CONTENT['faq']
        return center(page,'faq',list(questions()),record['title'],record['intro'])

    @app.get('/api/discovery/v1/faq')
    def faq_data():
        q,topic=args()
        try:
            offset,limit=answers.bounds(request.args)
        except (ValueError,TypeError):
            abort(400)
        return jsonify(question_page(q,topic,offset,limit))
