"""Bounded, reproducible live benchmark batches. No model results are simulated."""
import argparse, datetime, hashlib, json, os, random
from pathlib import Path
from benchmark import run, ROOT
from cases import cases
from free_inference import KEYS, counts, preflight, MAX_CALLS


def schedule(suite, languages, seed):
    selections = {
        'core': [('order_state', False), ('policy', False), ('policy', True)],
        'actions': [('claim', False), ('warranty', False), ('unauthorized', False)],
        'ui': [('ui', False)],
    }[suite]
    return [(seed, lang, changed, next(c for c in cases(seed, lang, changed) if c['id']==name))
            for lang in languages for name, changed in selections]


def failure_kind(result):
    if result['status']=='completed': return None
    error=(result.get('error') or '').lower()
    if 'permission' in error or '403' in error: return 'provider_permission'
    if 'ratelimit' in error or '429' in error or 'request cap' in error: return 'provider_or_local_quota'
    if 'connection' in error or 'timeout' in error: return 'transport'
    if 'truncated' in error: return 'output_budget'
    if 'tool_use_failed' in error: return 'provider_rejected_tool_generation'
    if result['status']=='blocked_preflight': return 'preflight'
    if 'response_format' in error or 'json_schema' in error: return 'structured_api_or_schema'
    return 'execution_error_review_required'


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--execute',action='store_true'); p.add_argument('--suite', choices=['core','actions','ui'],default='core')
    p.add_argument('--language',choices=['en','ar','both'],default='both'); p.add_argument('--seed',type=int,default=73)
    p.add_argument('--model-id'); p.add_argument('--case',choices=['order_state','policy','claim','warranty','unauthorized','ui']); p.add_argument('--out',required=True)
    a=p.parse_args()
    if not a.execute: p.error('Explicit --execute required')
    models=json.loads((ROOT/'models-expanded.json').read_text())
    if a.model_id: models=[m for m in models if m['id']==a.model_id]
    if not models: p.error('No matching pinned candidate')
    if any(not os.getenv(KEYS[m['gateway']]) for m in models): p.error('Required API key missing; no inference attempted')
    tasks=schedule(a.suite,['en','ar'] if a.language=='both' else [a.language],a.seed)
    if a.case: tasks=[t for t in tasks if t[3]['id']==a.case]
    if not tasks: p.error('Case not in selected suite')
    rng=random.Random(20261217+a.seed); rng.shuffle(tasks)
    rng.shuffle(models)
    output=Path(a.out); output.parent.mkdir(parents=True,exist_ok=True)
    hash_names=['expanded.py','benchmark.py','free_inference.py','cases.py','fixtures.py','server.py','client.py','models-expanded.json','score.py']
    digest=hashlib.sha256(b''.join((ROOT/n).read_bytes() for n in hash_names)).hexdigest()
    with output.open('x',encoding='utf-8') as f:
        eligible={}; blocked={}
        for m in models:
            key=os.environ[KEYS[m['gateway']]]
            try: eligible[m['id']]=preflight(m,key)
            except Exception as e: blocked[m['id']]=str(e).replace(key,'[REDACTED]')
        # Same case order and fixtures for each candidate, with interleaving across candidates.
        for seed,lang,changed,case in tasks:
            for m in models:
                mid=m['id']; gateway=m['gateway']; key=os.environ[KEYS[gateway]]
                print(f'{mid} | {lang} | {case["id"]} | changed={changed}',flush=True)
                if mid in blocked or counts[gateway]>=MAX_CALLS:
                    r=dict(model=m,case=case['id'],language=lang,changed=changed,seed=seed,expected=case['expected'],turns=case['turns'],status='blocked_preflight',error=blocked.get(mid,'Local request cap reached; no request sent'),answers=[],events=[],ui=None,elapsed_s=0)
                else:
                    r=run(eligible[mid],key,seed,lang,changed,case)
                if r.get('error'): r['error']=r['error'].replace(key,'[REDACTED]')
                r.update(failure_kind=failure_kind(r),suite=a.suite,timestamp=datetime.datetime.now(datetime.timezone.utc).isoformat(),source_hash=digest)
                f.write(json.dumps(r,ensure_ascii=False)+'\n'); f.flush()
                print(r['status'],r.get('error') or '',flush=True)
                if any(e['type']=='inference' and float(e.get('usage',{}).get('cost') or 0)!=0 for e in r['events']):
                    print('STOP: Unexpected nonzero reported cost',flush=True); return
                if r['failure_kind'] in ('provider_permission','transport','provider_or_local_quota'):
                    blocked[mid]=r['error']  # Stop spending attempts on that candidate for this batch.
    print('POST requests attempted:',counts,flush=True); print('Evidence:',output,flush=True)

if __name__=='__main__': main()
