"""Reviewed project sourcing checklists; no unverified recipe or stock claim."""
from flask import abort, request, g
from taxonomy import GROUPS, slug
from content_library import PROJECT_CONTENT
import release

# Preserve tuple interface for legacy template/enquiry consumers.
PROJECTS={key:(v['title'],v['brief'],v['collections'],v['tool'],v['tool_label'])
          for key,v in PROJECT_CONTENT.items()}
FEATURED={key:PROJECTS[key] for key in ('candles','diffusers','perfumery','soap','sprays','laundry')}
COLLECTION_URLS={item:'/collections/'+slug(group)+'/'+slug(item)+'/'
                 for group,items in GROUPS.items() for item in items}
GROUP_NAMES=tuple(dict.fromkeys(v['group'] for v in PROJECT_CONTENT.values()))

def available(key):
    return key in PROJECT_CONTENT and release.available('/projects/'+key+'/')

def checklist(key):
    if not available(key):
        raise ValueError('Unknown or unavailable project')
    title,brief,items,tool,label=PROJECTS[key]
    record=PROJECT_CONTENT[key]
    path='/projects/'+key+'/'
    reviewed=release.review(path)
    tool_path='/tools/'+tool+'/'
    return dict(key=key,title=title,group=record['group'],brief=brief,
        sections=record['sections'],faq=record['faq'],url=release.absolute(path),
        status='reviewed' if reviewed else 'editorial_draft',
        reviewed_on=reviewed['date'] if reviewed else None,
        collections=[dict(name=item,url=release.absolute(COLLECTION_URLS[item])) for item in items],
        tool=dict(name=label,url=release.absolute(tool_path)) if release.available(tool_path) else None,
        enquiry=release.absolute('/contact/?project='+key),availability='confirm by enquiry')

def search(query='',group=''):
    if not isinstance(query,str) or len(query)>120 or not isinstance(group,str) or len(group)>80:
        raise ValueError('Invalid project filters')
    if group and group not in GROUP_NAMES:
        raise ValueError('Unknown project group')
    terms=query.casefold().split()
    items=[]
    for key,record in PROJECT_CONTENT.items():
        if not available(key) or (group and record['group']!=group):
            continue
        content=' '.join([key,record['title'],record['group'],record['brief'],
                         *record['collections'],*(text for _,text in record['sections']),
                         *(text for pair in record['faq'] for text in pair)]).casefold()
        if all(term in content for term in terms):
            items.append(checklist(key))
    return items

def filters():
    if any(len(request.args.getlist(key))>1 for key in ('q','group')):
        abort(400)
    q=request.args.get('q','')
    group=request.args.get('group','')
    if len(q)>120 or (group and group not in GROUP_NAMES):
        abort(400)
    return q.strip(),group

def register(app,page):
    @app.get('/api/discovery/v1/projects')
    def discovery_projects():
        q,group=filters()
        return dict(items=search(q,group))

    @app.get('/projects/')
    @app.get('/projects/<key>/')
    def projects(key=None):
        if key is None:
            q,group=filters()
            items=search(q,group)
            visible_groups=tuple(dict.fromkeys(v['group'] for v in search()))
            grouped={name:[item for item in items if item['group']==name] for name in visible_groups}
            g.eligible=bool(items)
            return page('Shop by project',
                        summary='Find materials, tooling and evidence questions for the exact sourcing project.',
                        project_directory=True,project_query=q,project_group=group,
                        project_groups=visible_groups,grouped_projects=grouped,
                        project_count=len(items),
                        links=[(item['title'],'/projects/'+item['key']+'/') for item in items])
        if not available(key):abort(404)
        title,brief,items,tool,label=PROJECTS[key]
        links=[(item,COLLECTION_URLS[item]) for item in items]
        if release.available('/tools/'+tool+'/'):links.append((label,'/tools/'+tool+'/'))
        links.extend([('Compare tested applications','/finder/'),
                      ('Explore buying guides','/learn/'),('All projects','/projects/')])
        return page(title+' supplies',body=brief,project=key,links=links,
                    guide_content={'sections':PROJECT_CONTENT[key]['sections'],
                        'faq':PROJECT_CONTENT[key]['faq'],
                        'related':'/contact/?project='+key,'related_label':'Request a written sourcing quotation'})

    @app.get('/returns/')
    @app.get('/terms/')
    @app.get('/privacy/')
    @app.get('/accessibility/')
    def support_policy():
        key=request.path.strip('/')
        title={'returns':'Returns and refunds','terms':'Terms of sale','privacy':'Privacy notice',
               'accessibility':'Accessibility support'}[key]
        if key=='accessibility':
            body='If you have trouble using a page or need a document in a different format, share the page address and the format you need. You can also request a quotation through the enquiry form.'
        elif release.live():
            body=release.SELLER[key]
        else:
            body='Preview only. The seller must approve this policy before launch. Request written confirmation before making a purchase.'
        return page(title,body=body,links=[('Commercial policies','/policies/'),('Cookie choices','/cookies/'),
                 ('Account and orders','/account/'),('Sourcing enquiries','/contact/')])
