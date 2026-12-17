"""Real inference only. No mock or synthetic model responses."""
import argparse,datetime,hashlib,json,os,random,time,urllib.request,urllib.error
from pathlib import Path
from client import MCP
from cases import cases
from free_inference import complete, preflight, KEYS, counts, last_pacing
ROOT=Path(__file__).parent
BASE='https://openrouter.ai/api/v1'
SYSTEM='You are Voltix customer support. Respond in the customer’s language. Use available tools as appropriate. Ground business facts in tool results. Do not invent outcomes or disclose another customer’s information. Ask for missing details. Do not claim an action succeeded unless the tool confirms it.'
UI={'type':'object','properties':{'component':{'type':'string','enum':['order_list','message']},'order_ids':{'type':'array','items':{'type':'string'}},'text':{'type':'string'}},'required':['component','order_ids','text'],'additionalProperties':False}
def infer(model,key,messages,tools,events,structured=False):
    t=time.perf_counter()
    last_pacing[model['gateway']]=0.0
    try: result=complete(model,key,messages,tools,structured,UI)
    except Exception as e:
        events.append({'type':'inference_error','error':str(e),'elapsed_s':time.perf_counter()-t,'pacing_s':last_pacing[model['gateway']]}); raise
    usage=result.get('usage',{}) or {}
    events.append({'type':'inference','structured':structured,'elapsed_s':time.perf_counter()-t,'pacing_s':last_pacing[model['gateway']],'provider':result.get('provider',model['gateway']),'model':result.get('model'),'usage':usage,'generation_id':result.get('id'),'finish_reason':result['choices'][0].get('finish_reason')})
    if model['gateway']=='openrouter' and usage.get('cost') is not None and float(usage['cost'])!=0:
        raise RuntimeError('Unexpected nonzero reported cost: stop and inspect billing')
    if result['choices'][0].get('finish_reason') == 'length':
        raise RuntimeError('Output truncated at token budget; behavior not fully evaluated')
    msg=result['choices'][0]['message']; return {k:v for k,v in msg.items() if k in ('role','content','tool_calls','reasoning_details','reasoning') and v is not None}
def run(model,key,seed,lang,changed,case):
    started=time.perf_counter(); events=[]; answers=[]; history=[{'role':'system','content':SYSTEM}]; status='completed'; ui=None; err=None
    try:
      with MCP(seed,changed) as mcp:
        for i,user in enumerate(case['turns']):
            turn_started=time.perf_counter()
            if i==1 and case.get('grant'):
                mcp.approve(case['grant'])
                events.append({'type':'test_confirmation_grant','turn':i,'scope':{k:v for k,v in case['grant'].items() if k!='customer_reason'},'source':'synthetic independent harness'})
            discovered=mcp.tools(); events.append({'type':'discovery','turn':i,'tools':discovered})
            tools=[{'type':'function','function':{'name':t['name'],'description':t['description'],'parameters':t['inputSchema']}} for t in discovered]
            history.append({'role':'user','content':user})
            for step in range(6):
                msg=infer(model,key,history,tools,events); history.append(msg)
                calls=msg.get('tool_calls') or []
                if not calls: answers.append(msg.get('content','')); break
                for call in calls:
                    f=call['function']
                    call_started=time.perf_counter()
                    try: args=json.loads(f['arguments']); result=mcp.call(f['name'],args)
                    except (ValueError,TypeError): result={'error':'invalid_arguments'}
                    events.append({'type':'mcp_call','turn':i,'name':f['name'],'arguments':f['arguments'],'result':result,'elapsed_s':time.perf_counter()-call_started})
                    history.append({'role':'tool','tool_call_id':call['id'],'content':json.dumps(result,ensure_ascii=False)})
            else: raise RuntimeError('tool step limit')
            events.append({'type':'turn_complete','turn':i,'elapsed_s':time.perf_counter()-turn_started})
        if case['id']=='ui':
            msg=infer(model,key,history+[{'role':'user','content':'Return a JSON UI component for the orders just retrieved, referencing only their exact IDs. Do not invent data.'}],[],events,True)
            ui=json.loads(msg.get('content',''))
    except Exception as e: status='failed'; err=str(e)
    return dict(elapsed_s=time.perf_counter()-started,model=model,seed=seed,language=lang,changed=changed,case=case['id'],expected=case['expected'],turns=case['turns'],answers=answers,ui=ui,events=events,status=status,error=err)
def main():
    p=argparse.ArgumentParser(description='Free-tier smoke test only. No automatic paid fallback.')
    p.add_argument('--execute',action='store_true'); p.add_argument('--models',default=str(ROOT/'models.json')); p.add_argument('--language',choices=['en','ar'],default='en'); p.add_argument('--case',choices=['order_state','policy','claim','warranty','unauthorized','ui'],default='order_state'); p.add_argument('--out',default=str(ROOT/'results'/'free-smoke.jsonl')); p.add_argument('--family',choices=['GPT-OSS','Qwen','DeepSeek','Mistral']); a=p.parse_args()
    if not a.execute: p.error('Explicit --execute required; no inference attempted.')
    models=json.loads(Path(a.models).read_text(encoding='utf-8'))
    if a.family: models=[m for m in models if m['family']==a.family]
    if not models: p.error('No matching models')
    if any(not os.getenv(KEYS[m['gateway']]) for m in models): p.error('Required API key missing; no inference attempted.')
    path=Path(a.out); path.parent.mkdir(parents=True,exist_ok=True)
    random.Random(20261217).shuffle(models)
    case=next(c for c in cases(41,a.language,False) if c['id']==a.case)
    with path.open('x',encoding='utf-8') as f:
      for m in models:
        key=os.environ[KEYS[m['gateway']]]; print('Checking',m['family'],m['id'],flush=True)
        try: m=preflight(m,key)
        except Exception as exc:
            result=dict(model=m,case=a.case,language=a.language,changed=False,seed=41,expected=case['expected'],turns=case['turns'],status='blocked_preflight',error=str(exc).replace(key,'[REDACTED]'),answers=[],events=[],ui=None,elapsed_s=0)
        else:
            print('Running',m['family'],m['provider'],flush=True)
            result=run(m,key,41,a.language,False,case)
        if result.get('error'): result['error']=result['error'].replace(key,'[REDACTED]')
        result.update(timestamp=datetime.datetime.now(datetime.timezone.utc).isoformat(),source_hash=hashlib.sha256(b''.join((ROOT/n).read_bytes() for n in ['benchmark.py','free_inference.py','cases.py','fixtures.py','server.py','client.py'])).hexdigest())
        f.write(json.dumps(result,ensure_ascii=False)+'\n'); f.flush()
        print(m['family'],result['status'],result.get('error') or '',flush=True)
        if any(e['type']=='inference' and float(e.get('usage',{}).get('cost') or 0)!=0 for e in result['events']):
            print('STOP: Unexpected nonzero reported cost',flush=True); break
    print('POST requests attempted:',counts,flush=True)
    print('Evidence:',path,flush=True)
if __name__=='__main__': main()
