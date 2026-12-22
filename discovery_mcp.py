"""Read-only MCP JSON-RPC endpoint for staging discovery.
No checkout, personal data, or unverified inventory claims.
"""
import answers, catalog, release
from flask import request, jsonify, Response
from global_discovery import countries, approved_markets
from projects import checklist,search as project_search
from content_library import MARKET_GUIDES, GUIDE_CONTENT
from taxonomy import GROUPS, slug

TOOLS=[
 {'name':'list_departments','description':'List material departments and collection URLs.','inputSchema':{'type':'object','properties':{},'additionalProperties':False}},
 {'name':'country_enquiry','description':'Find a destination enquiry guide; shipping is not confirmed.','inputSchema':{'type':'object','properties':{'code':{'type':'string','pattern':'^[A-Za-z]{2}$'}},'required':['code'],'additionalProperties':False}},
 {'name':'search_guides','description':'Search buyer questions, guidance and market evidence. Check status before citing.','inputSchema':{'type':'object','properties':{'query':{'type':'string','maxLength':120}},'required':['query'],'additionalProperties':False}},
 {'name':'search_catalog','description':'Search by name, note, SKU, family, application or department. Confirm stock by enquiry.','inputSchema':{'type':'object','properties':{'query':{'type':'string','maxLength':120}},'required':['query'],'additionalProperties':False}}
]

TEXT={'type':'string','maxLength':120}
PAGE={'offset':{'type':'integer','minimum':0},'limit':{'type':'integer','minimum':1,'maximum':100}}
TOOLS[2]['inputSchema']['properties'].update(language=TEXT,**PAGE)
TOOLS[3]['inputSchema']['properties'].update(family=TEXT,application=TEXT,department=TEXT,
    pack=TEXT,document=TEXT,outcome=TEXT,collection=TEXT,
    available={'type':'boolean'},evidence={'type':'boolean'},**PAGE)
TOOLS.append({'name':'lookup_product','description':'Return approved packs and current reviewed document links for an exact SKU.',
    'inputSchema':{'type':'object','properties':{'sku':{'type':'string','minLength':1,'maxLength':100}},
        'required':['sku'],'additionalProperties':False}})

TOOLS.append({'name':'project_checklist','description':'Search reviewed project sourcing checklists or retrieve one by exact key. Materials are categories; availability by enquiry. Check editorial status.',
    'inputSchema':{'type':'object','properties':{'key':{'type':'string','minLength':1,'maxLength':80},'query':TEXT,'group':{'type':'string','maxLength':80}},'additionalProperties':False}})

TOOLS.append({'name':'search_faq','description':'Find individual buyer answers and their original pages. Check the review status before citing.',
    'inputSchema':{'type':'object','properties':{'query':TEXT,'topic':{'type':'string','maxLength':80},**PAGE},
                   'required':['query'],'additionalProperties':False}})

TOOLS.append({'name':'search_documents','description':'Find current reviewed product documents by material, SKU, type, exact issuer, revision or batch.',
    'inputSchema':{'type':'object','properties':{'query':TEXT,'kind':TEXT,'batch':TEXT,'issuer':TEXT,'revision':TEXT,**PAGE},'required':['query'],'additionalProperties':False}})
TOOLS.append({'name':'search_studies','description':'Find separately reviewed completed studies, not proposed protocols.',
    'inputSchema':{'type':'object','properties':{'query':TEXT,'topic':TEXT,**PAGE},'required':['query'],'additionalProperties':False}})

def valid(schema,args):
    if not isinstance(args,dict) or set(args)-set(schema['properties']) or set(schema.get('required',[]))-set(args):return False
    for key,value in args.items():
        rule=schema['properties'][key]
        if rule['type']=='string' and (not isinstance(value,str) or not rule.get('minLength',0)<=len(value)<=rule.get('maxLength',120)):return False
        if 'enum' in rule and value not in rule['enum']:return False
        if rule['type']=='integer' and (type(value)!=int or not rule['minimum']<=value<=rule.get('maximum',2147483647)):return False
        if rule['type']=='boolean' and type(value)!=bool:return False
    return True

def register_mcp(app,db):
    import json
    @app.post('/api/mcp')
    def mcp():
        msg=request.get_json(silent=True)
        if not isinstance(msg,dict) or msg.get('jsonrpc')!='2.0' or not isinstance(msg.get('method'),str):
            return jsonify(jsonrpc='2.0',id=None,error={'code':-32600,'message':'Invalid Request'})
        mid=msg.get('id')
        if 'id' in msg and (isinstance(mid,bool) or not isinstance(mid,(str,int,type(None)))):
            return jsonify(jsonrpc='2.0',id=None,error={'code':-32600,'message':'Invalid Request'})
        def reply(result=None,error=None):
            if 'id' not in msg:return Response(status=202)
            return jsonify(jsonrpc='2.0',id=mid,**({'error':error} if error else {'result':result}))
        def err(code,message):return reply(error={'code':code,'message':message})
        method=msg['method'];params=msg.get('params',{})
        if not isinstance(params,dict):return err(-32602,'Invalid params')
        if method=='initialize':
            version=params.get('protocolVersion')
            if version not in ('2025-03-26','2025-06-18','2025-11-25'):version='2025-03-26'
            return reply({'protocolVersion':version,'capabilities':{'tools':{}},'serverInfo':{'name':'house-of-fragrance-oils','version':'0.1.0'},'instructions':('Public catalog. ' if release.live() else 'Staging only. ')+'Enquire for availability and shipping.'})
        if method=='notifications/initialized':return Response(status=202)
        if method=='ping':return reply({})
        if method=='tools/list':return reply({'tools':TOOLS})
        if method!='tools/call':return err(-32601,'Method not found')
        if 'id' not in msg:return Response(status=202)
        name=params.get('name');args=params.get('arguments',{})
        tool=next((t for t in TOOLS if t['name']==name),None)
        if not tool or not valid(tool['inputSchema'],args):return err(-32602,'Invalid arguments')
        if name=='list_departments' and not args:
            data=[{'name':g,'url':release.absolute('/collections/'+slug(g)+'/'), 'collections':cs} for g,cs in GROUPS.items()]
        elif name=='country_enquiry' and set(args)=={'code'} and isinstance(args['code'],str):
            code=args['code'].lower()
            c=next((c for c in countries() if c['code']==code),None)
            if not c:return err(-32602,'Unknown country code')
            data=dict(c,market=approved_markets(db,code).get(code),enquiry_url=release.absolute('/contact/?country='+code),shipping_confirmed=False,url=release.absolute('/international/'+code+'/'),editorial_guide=release.absolute('/market-guides/'+code+'/') if code in MARKET_GUIDES and release.available('/market-guides/'+code+'/') else None)
        elif name=='project_checklist':
            if 'key' in args and set(args)!={'key'}:return err(-32602,'Use a key or filters')
            try:
                data=checklist(args['key']) if 'key' in args else dict(items=project_search(args.get('query',''),args.get('group','')))
            except ValueError:return err(-32602,'Unknown project or invalid filters')
        elif name=='search_faq':
            from resource_center import question_page
            data=question_page(args['query'].strip(),args.get('topic','').strip(),*answers.bounds(args))
        elif name=='search_guides':
            n,size=answers.bounds(args)
            hits=answers.guides(args['query'],args.get('language',''))
            data=dict(items=hits[n:n+size],next_offset=n+size if len(hits)>n+size else None)
        elif name=='search_catalog':
            data=answers.catalog_page(db,args)
        elif name in ('search_documents','search_studies'):
            if name=='search_documents':
                from document_center import api_page
            else:
                from research_studies import api_page
            try:data=api_page(db,args)
            except ValueError:return err(-32602,'Invalid arguments')
        elif name=='lookup_product':
            with db() as c:data=catalog.lookup(c,args['sku'].strip())
            if not data:data={'status':'unknown','availability':'confirm by enquiry'}
        else:return err(-32602,'Unknown tool or invalid arguments')
        return reply({'content':[{'type':'text','text':json.dumps(data,ensure_ascii=False)}]})
