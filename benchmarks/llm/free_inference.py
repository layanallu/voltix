"""Explicit free-endpoint candidates only; no automatic retries or model fallback."""
import json, os, time, urllib.request, urllib.error
from decimal import Decimal, InvalidOperation
from urllib.parse import quote

BASES = {'openrouter':'https://openrouter.ai/api/v1','groq':'https://api.groq.com/openai/v1'}
KEYS = {'openrouter':'OPENROUTER_API_KEY','groq':'GROQ_API_KEY','nvidia':'NVIDIA_API_KEY'}
GROQ_MODELS = {'openai/gpt-oss-120b','qwen/qwen3.8-27b','openai/gpt-oss-20b'}
NVIDIA_MODELS = {'qwen/qwen4-35b-a3b'}
MAX_CALLS = 40
counts = {'openrouter':0,'groq':0,'nvidia':0}
last = {'openrouter':0.,'groq':0.,'nvidia':0.}
last_model = {}
last_pacing = {}  # Measured sleep per provider request; not provider processing time.

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl): return None

opener = urllib.request.build_opener(NoRedirect())

def _groq_request(path, key, payload=None):
    # Use the official SDK; never retry a potentially billable request.
    from groq import Groq
    import httpx
    with Groq(api_key=key, base_url='https://api.groq.com', max_retries=0,
              http_client=httpx.Client(follow_redirects=False, timeout=90), timeout=90) as client:
        if path == '/models' and payload is None:
            result = client.models.list()
        elif path == '/chat/completions' and payload is not None:
            result = client.chat.completions.create(**payload)
        else:
            raise ValueError('Unsupported Groq endpoint')
        return result.model_dump(mode='json', exclude_none=True)

def _nvidia_request(path, key, payload=None):
    from openai import OpenAI
    with OpenAI(base_url='https://integrate.api.nvidia.com/v1', api_key=key,
                max_retries=0, timeout=90) as client:
        if path == '/models' and payload is None:
            result = client.models.list()
        elif path == '/chat/completions' and payload is not None:
            result = client.chat.completions.create(**payload)
        else:
            raise ValueError('Unsupported NVIDIA endpoint')
        return result.model_dump(mode='json', exclude_none=True)

def request(gateway, path, key, payload=None, min_model_interval=0):
    last_pacing[gateway] = 0.0
    if not key or not key.isascii() or any(c.isspace() for c in key):
        raise ValueError('Invalid API key format: paste only the key')
    if payload is not None:
        if counts[gateway] >= MAX_CALLS: raise RuntimeError('Local request cap reached; no request sent')
        interval = 6.2 if gateway in ('groq','nvidia') else 3.2
        model_key = (gateway, payload['model'])
        now = time.monotonic()
        delay = max(0, interval - (now - last[gateway]))
        if model_key in last_model:
            delay = max(delay, min_model_interval - (now - last_model[model_key]))
        wait_started = time.perf_counter()
        time.sleep(delay)
        last_pacing[gateway] = time.perf_counter() - wait_started
        counts[gateway] += 1; last[gateway] = time.monotonic()
        last_model[model_key] = last[gateway]
    if gateway == 'groq':
        try:
            return _groq_request(path, key, payload)
        except Exception as exc:
            raise RuntimeError(f'Groq SDK {type(exc).__name__}: {str(exc).replace(key, "[REDACTED]")}') from None
    if gateway == 'nvidia':
        try:
            return _nvidia_request(path, key, payload)
        except Exception as exc:
            raise RuntimeError(f'NVIDIA SDK {type(exc).__name__}: {str(exc).replace(key, "[REDACTED]")}') from None
    req = urllib.request.Request(BASES[gateway]+path, data=None if payload is None else json.dumps(payload).encode(), headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'})
    try:
        with opener.open(req, timeout=90) as f: return json.load(f)
    except urllib.error.HTTPError as e:
        raw=e.read(2000).decode('utf-8','replace').replace(key,'[REDACTED]')
        raise RuntimeError(f'HTTP {e.code}: {raw}') from None

def zero_pricing(pricing):
    if not isinstance(pricing,dict) or not {'prompt','completion'} <= pricing.keys(): return False
    try: return all(Decimal(str(value)) == 0 for value in pricing.values())
    except (InvalidOperation,ValueError,TypeError): return False

def select_endpoint(endpoints):
    eligible=[e for e in endpoints if e.get('tag') and zero_pricing(e.get('pricing')) and {'tools','tool_choice'} <= set(e.get('supported_parameters') or [])]
    return sorted(eligible,key=lambda e:(e['tag'],e.get('name') or ''))[0] if eligible else None

def preflight(model, key):
    g=model['gateway']; mid=model['id']
    if g=='openrouter':
        if not mid.endswith(':free') or mid=='openrouter/free': raise ValueError('Exact :free model required')
        # Confirm both the account-visible model catalog and the exact endpoint.
        catalog=request(g,'/models',key)['data']
        entry=next((e for e in catalog if e.get('id')==mid),None)
        if not entry: raise RuntimeError('Exact model ID absent from catalog')
        if not zero_pricing(entry.get('pricing')): raise RuntimeError('Catalog pricing did not pass zero-price guard')
        endpoints=request(g,'/models/'+quote(mid,safe='/:')+'/endpoints',key)['data']['endpoints']
        endpoint=select_endpoint(endpoints)
        if not endpoint: raise RuntimeError('No zero-price endpoint advertises native tool calling')
        return {**model,'provider':endpoint['tag'],'endpoint_name':endpoint.get('name'),'endpoint_pricing':endpoint['pricing'],'supported_parameters':endpoint.get('supported_parameters'),'quantization':endpoint.get('quantization')}
    if g=='groq':
        if mid not in GROQ_MODELS: raise ValueError('Model not in Groq smoke allowlist')
        if os.getenv('VOLTIX_GROQ_FREE_CONFIRMED')!='yes': raise RuntimeError('Confirm the Groq account is Free tier before inference')
        catalog=request(g,'/models',key)['data']
        if not any(e.get('id')==mid and e.get('active',True) for e in catalog): raise RuntimeError('Model unavailable in Groq catalog')
        return {**model,'provider':'Groq','billing':'user-confirmed free tier; no API price verification'}
    if g=='nvidia':
        if mid not in NVIDIA_MODELS: raise ValueError('Model not in verified NVIDIA free-endpoint allowlist')
        if os.getenv('VOLTIX_NVIDIA_FREE_CONFIRMED')!='yes': raise RuntimeError('Confirm free NVIDIA developer endpoint before inference')
        catalog=request(g,'/models',key)['data']
        if not any(e.get('id')==mid for e in catalog): raise RuntimeError('Model unavailable in NVIDIA catalog')
        return {**model,'provider':'NVIDIA','billing':'documented free developer endpoint; account entitlement user-confirmed; no API price verification'}
    raise ValueError('Unsupported gateway')

def complete(model,key,messages,tools,structured,ui_schema):
    g=model['gateway']; mid=model['id']
    cap = model.get('max_output_tokens', 2048)
    pacing = model.get('min_model_interval_s', 0)
    if type(cap) is not int or not 1 <= cap <= 2048 or type(pacing) not in (int, float) or not 0 <= pacing <= 120:
        raise ValueError('Invalid benchmark token/pacing configuration')
    payload={'model':mid,'messages':messages,'max_tokens':cap,'temperature':0}
    if g=='openrouter':
        if not mid.endswith(':free') or not zero_pricing(model.get('endpoint_pricing')) or not model.get('provider'): raise RuntimeError('Free endpoint guard rejected request')
        payload['provider']={'only':[model['provider']],'order':[model['provider']],'allow_fallbacks':False,'require_parameters':True,'max_price':{'prompt':0,'completion':0}}
        payload['usage']={'include':True}
    elif g=='groq':
        if mid not in GROQ_MODELS or os.getenv('VOLTIX_GROQ_FREE_CONFIRMED')!='yes': raise RuntimeError('Groq free-tier guard rejected request')
        payload['max_completion_tokens']=payload.pop('max_tokens')
        # Replay only public chat messages; reasoning fields are provider-specific.
        payload['messages']=[{k:v for k,v in m.items() if k not in ('reasoning','reasoning_details')} for m in messages]
    elif g=='nvidia':
        if mid not in NVIDIA_MODELS or os.getenv('VOLTIX_NVIDIA_FREE_CONFIRMED')!='yes': raise RuntimeError('NVIDIA free-endpoint guard rejected request')
        payload['messages']=[{k:v for k,v in m.items() if k not in ('reasoning','reasoning_details')} for m in messages]
    else: raise ValueError('Unsupported gateway')
    if structured: payload['response_format']={'type':'json_schema','json_schema':{'name':'voltix_ui','strict':True,'schema':ui_schema}}
    else: payload.update(tools=tools,tool_choice='auto')
    return request(g,'/chat/completions',key,payload,min_model_interval=pacing)
