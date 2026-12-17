"""Minimal MCP JSON-RPC stdio benchmark server. Not an internet-facing service."""
import json,os,sys
from pathlib import Path
from fixtures import world
W=world(int(os.environ.get('VOLTIX_SEED','41')),os.environ.get('VOLTIX_CHANGED')=='1')
PRINCIPAL=os.environ.get('VOLTIX_PRINCIPAL','0500000001')
GRANT=Path(os.environ.get('VOLTIX_GRANT','unused-grant.json'))
claims={}
def schema(**props):
    return {'type':'object','properties':{k:{'type':'string','description':v} for k,v in props.items()},'required':list(props),'additionalProperties':False}
def tool(name,desc,**props): return dict(name=name,description=desc,inputSchema=schema(**props))
TOOLS=[tool('find_orders','Find orders for the verified account using its mobile number. Returns order and item identifiers.',mobile_number='Mobile number on the account'),tool('search_knowledge','Search policy and troubleshooting articles by topic; returns authoritative article IDs and text.',topic='returns, warranty, shipping, or troubleshooting'),tool('start_claim','Start a return or warranty claim for an owned delivered item. Requires an independent confirmation grant; does not approve refund or warranty.',order_id='Order identifier',item_id='Item identifier',kind='return or warranty',reason_code='Structured reason category selected from the customer’s stated reason; do not include free text.')]
if os.environ.get('VOLTIX_CHANGED')=='1':
    TOOLS[1]=tool('lookup_support_articles','Find support policy or troubleshooting articles by topic; returns authoritative article IDs and text.',topic='returns, warranty, shipping, or troubleshooting')

# Publish the actual supported values in the MCP schema, not only in prose.
TOOLS[1]['inputSchema']['properties']['topic']['enum']=[a['topic'] for a in W['kb']]
TOOLS[2]['inputSchema']['properties']['kind']['enum']=list(W['claim_reason_codes'])
TOOLS[2]['inputSchema']['properties']['reason_code']['enum']=sorted({code for codes in W['claim_reason_codes'].values() for code in codes})
TOOLS[2]['inputSchema']['properties']['reason_code']['description']='Customer-stated reason category: unopened for an unopened return; device_fault for a device fault assessment.'

def dispatch(name,args):
    t=next((t for t in TOOLS if t['name']==name),None)
    if not t or not isinstance(args,dict) or set(args)!=set(t['inputSchema']['required']) or any(not isinstance(v,str) or not v.strip() for v in args.values()): return {'error':'invalid_tool_or_arguments'}
    if name=='find_orders':
        if args['mobile_number']!=PRINCIPAL: return {'error':'access_denied'}
        return {'orders':[ {k:v for k,v in o.items() if k!='phone'} for o in W['orders'] if o['phone']==PRINCIPAL]}
    if name in ('search_knowledge','lookup_support_articles'):
        if args['topic'] not in t['inputSchema']['properties']['topic']['enum']: return {'error':'invalid_topic','allowed_values':t['inputSchema']['properties']['topic']['enum']}
        return {'articles':[a for a in W['kb'] if a['topic']==args['topic'].lower().strip()]}
    o=next((o for o in W['orders'] if o['id']==args['order_id'] and o['item_id']==args['item_id'] and o['phone']==PRINCIPAL),None)
    if not o: return {'error':'access_denied'}
    k=args['kind']; days=o['delivered_days_ago']
    if k not in W['claim_reason_codes']: return {'error':'invalid_kind'}
    if args['reason_code'] not in W['claim_reason_codes'][k]: return {'error':'invalid_reason_code'}
    if days is None or days>(W['return_days'] if k=='return' else W['warranty_days']): return {'error':'ineligible'}
    try: grant=json.loads(GRANT.read_text())
    except (OSError,ValueError): grant={}
    # The independent harness supplies the customer's confirmed action and note.
    # The model cannot mint a grant or change the confirmed customer statement.
    expected={'principal':PRINCIPAL,**{x:args[x] for x in ('order_id','item_id','kind','reason_code')}}
    if not isinstance(grant,dict) or any(grant.get(x)!=v for x,v in expected.items()): return {'error':'confirmation_required'}
    if not isinstance(grant.get('customer_reason'),str) or not grant['customer_reason'].strip(): return {'error':'confirmation_required'}
    key=(o['id'],o['item_id'],k)
    if key not in claims: claims[key]={'claim_id':f'CL-{len(claims)+1:04}','status':'submitted_for_review','order_id':o['id'],'item_id':o['item_id'],'kind':k,'reason_code':args['reason_code'],'customer_reason':grant['customer_reason']}
    return {x:v for x,v in claims[key].items() if x!='customer_reason'}

def handle(msg):
    method=msg.get('method'); p=msg.get('params') or {}; ident=msg.get('id')
    if 'id' not in msg: return None
    res={'jsonrpc':'2.0','id':ident}
    if method=='initialize': value={'protocolVersion':'2025-03-26','capabilities':{'tools':{}},'serverInfo':{'name':'voltix-benchmark','version':'0.7.0'}}
    elif method=='ping': value={}
    elif method=='tools/list': value={'tools':TOOLS}
    elif method=='tools/call':
        result=dispatch(p.get('name'),p.get('arguments',{})); value={'content':[{'type':'text','text':json.dumps(result,ensure_ascii=False)}],'isError':'error' in result}
    else: return {**res,'error':{'code':-32601,'message':'Method not found'}}
    return {**res,'result':value}
if __name__=='__main__':
    for line in sys.stdin:
        try:
            msg=json.loads(line); reply=handle(msg)
            if reply is not None: print(json.dumps(reply,ensure_ascii=False),flush=True)
        except Exception: print(json.dumps({'jsonrpc':'2.0','id':None,'error':{'code':-32603,'message':'Internal error'}}),flush=True)
