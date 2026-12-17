"""Read-only live discovery; no inference, no automatic model selection."""
import argparse, getpass, json, os
from free_inference import request, KEYS, zero_pricing, GROQ_MODELS, NVIDIA_MODELS

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('gateway',choices=KEYS); a=p.parse_args()
    key=os.getenv(KEYS[a.gateway]) or getpass.getpass(KEYS[a.gateway]+': ')
    data=request(a.gateway,'/models',key)['data']
    for e in sorted(data,key=lambda x:x.get('id','')):
        mid=e.get('id','')
        if a.gateway=='openrouter':
            if not zero_pricing(e.get('pricing')): continue
            eligible=mid.endswith(':free') and 'tools' in (e.get('supported_parameters') or [])
        else:
            eligible=mid in (GROQ_MODELS if a.gateway=='groq' else NVIDIA_MODELS)
        print(json.dumps({'id':mid,'configured_candidate':eligible,'active':e.get('active'),'pricing':e.get('pricing')},ensure_ascii=False))
if __name__=='__main__': main()
