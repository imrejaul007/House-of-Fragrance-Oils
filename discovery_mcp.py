"""Read-only MCP JSON-RPC endpoint for staging discovery.
No checkout, personal data, or unverified inventory claims.
"""
from flask import request, jsonify, Response
from global_discovery import countries
from content_library import MARKET_GUIDES, GUIDE_CONTENT
from taxonomy import GROUPS, slug

TOOLS=[
 {'name':'list_departments','description':'List material departments and collection URLs.','inputSchema':{'type':'object','properties':{},'additionalProperties':False}},
 {'name':'country_enquiry','description':'Find a destination enquiry guide; shipping is not confirmed.','inputSchema':{'type':'object','properties':{'code':{'type':'string','pattern':'^[A-Za-z]{2}$'}},'required':['code'],'additionalProperties':False}},
 {'name':'search_guides','description':'Search editorial draft titles.','inputSchema':{'type':'object','properties':{'query':{'type':'string','maxLength':120}},'required':['query'],'additionalProperties':False}},
 {'name':'search_catalog','description':'Search approved product records; request a quote for availability.','inputSchema':{'type':'object','properties':{'query':{'type':'string','maxLength':120}},'required':['query'],'additionalProperties':False}}
]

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
            return reply({'protocolVersion':'2025-03-26','capabilities':{'tools':{}},'serverInfo':{'name':'house-of-fragrance-oils','version':'0.1.0'},'instructions':'Staging only. No confirmed shipping or commercial availability.'})
        if method=='notifications/initialized':return Response(status=202)
        if method=='ping':return reply({})
        if method=='tools/list':return reply({'tools':TOOLS})
        if method!='tools/call':return err(-32601,'Method not found')
        if 'id' not in msg:return Response(status=202)
        name=params.get('name');args=params.get('arguments',{})
        if not isinstance(args,dict):return err(-32602,'Invalid arguments')
        if name=='list_departments' and not args:
            data=[{'name':g,'url':'/collections/'+slug(g)+'/', 'collections':cs} for g,cs in GROUPS.items()]
        elif name=='country_enquiry' and set(args)=={'code'} and isinstance(args['code'],str):
            code=args['code'].lower()
            c=next((c for c in countries() if c['code']==code),None)
            if not c:return err(-32602,'Unknown country code')
            data=dict(c,shipping_confirmed=False,url='/international/'+code+'/',editorial_guide='/market-guides/'+code+'/' if code in MARKET_GUIDES else None)
        elif name in ('search_guides','search_catalog') and set(args)=={'query'} and isinstance(args['query'],str) and len(args['query'])<=120:
            q=args['query'].strip()
            if name=='search_guides':
                data=[{'title':g['title'],'url':'/learn/'+k+'/','status':'editorial_draft'} for k,g in GUIDE_CONTENT.items() if q.casefold() in g['title'].casefold()][:25]
            else:
                with db() as c:
                    rows=c.execute("SELECT slug,name,description FROM products WHERE state='approved' AND (name ILIKE %s OR description ILIKE %s) ORDER BY name,id LIMIT 25",('%'+q+'%','%'+q+'%')).fetchall()
                data=[dict(r,url='/products/'+r['slug']+'/',availability='confirm by enquiry') for r in rows]
        else:return err(-32602,'Unknown tool or invalid arguments')
        return reply({'content':[{'type':'text','text':json.dumps(data,ensure_ascii=False)}]})
