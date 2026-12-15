"""Project checklists use the same collection names as the catalogue."""
from flask import abort, request
from taxonomy import GROUPS, slug
import release

PROJECTS={
    'candles':('Candles and wax melts',
        'Specify the wax, vessel diameter and target fill. For a candle, ask for a burn record covering the exact wick, wax, vessel and oil combination.',
        ['Candle and wax melt oils','Container wax','Wax melt wax','Glass candle jars','Cotton wicks','Candle starter kits'],
        'wick-selector','Wax and wick records'),
    'diffusers':('Reed diffusers',
        'Match the neck opening to the reed bundle. Ask for evaporation and clarity observations for the proposed base, oil and reeds over your intended test period.',
        ['Reed diffuser oils','Diffuser bases','Reed sticks','Diffuser bottles','Diffuser collars and stoppers','Reed diffuser kits'],
        'yield','Estimate the material required for a batch'),
    'perfumery':('Fine fragrance',
        'Describe the scent profile, carrier and finished format. Request sample options, a current document for the intended use and the pack sizes available for a repeat purchase.',
        ['Fine fragrance oils','Perfumery ingredients','Blending accords','Perfume bases','Perfume bottles','Perfume making kits'],
        'ifra-check','Compare documented limits'),
    'soap':('Soap and body care',
        'Tell the supplier which base you use and whether the product rinses off. Request evidence for that application and observations about colour and scent after processing.',
        ['Soap and body oils','Melt and pour soap bases','Soap molds','Soap colorants','Cosmetic bases','Soap making kits'],
        'scale','Scale a trial batch'),
    'sprays':('Room and linen sprays',
        'State whether the spray is for room air, fabric or both. Specify the carrier, spray pump and fabrics, and ask for relevant stability, residue and packaging test records.',
        ['Room and linen spray oils','Room spray bases','Spray bottles','Packaging and labels'],
        'spray','Plan a spray batch by mass'),
    'laundry':('Laundry and home care',
        'Identify powder, liquid or another format. Describe the base, wash conditions and scent target after drying. Request matching wash and retention test results.',
        ['Laundry and home care oils','Discovery sets','Digital scales','Packaging and labels'],
        'batch','Estimate the trial batch mass'),
}

COLLECTION_URLS={item:'/collections/'+slug(group)+'/'+slug(item)+'/'
                 for group,items in GROUPS.items() for item in items}

def checklist(key):
    title,brief,items,tool,label=PROJECTS[key]
    tool_path='/tools/'+tool+'/'
    return dict(key=key,title=title,brief=brief,url=release.absolute('/projects/'+key+'/'),
        collections=[dict(name=item,url=release.absolute(COLLECTION_URLS[item])) for item in items],
        tool=dict(name=label,url=release.absolute(tool_path)) if release.available(tool_path) else None,
        enquiry=release.absolute('/contact/?project='+key),availability='confirm by enquiry')

def register(app,page):
    @app.get('/api/discovery/v1/projects')
    def discovery_projects():
        return dict(items=[checklist(k) for k in PROJECTS])

    @app.get('/projects/')
    @app.get('/projects/<key>/')
    def projects(key=None):
        if key is None:
            return page('Shop by project',body='Choose a project to find materials, tools and questions to include in a sourcing request.',
                        links=[(data[0],'/projects/'+k+'/') for k,data in PROJECTS.items()])
        if key not in PROJECTS:abort(404)
        title,brief,items,tool,label=PROJECTS[key]
        links=[(item,COLLECTION_URLS[item]) for item in items]
        links.extend([(label,'/tools/'+tool+'/'),('Compare tested applications','/finder/'),
                      ('Explore buying guides','/learn/'),('All projects','/projects/')])
        return page(title+' supplies',body=brief,project=key,links=links)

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
