"""Evidence-only checks. Human bilingual review is deliberately not fabricated."""
import json,sys,statistics,math,re,unicodedata
from datetime import date
from collections import defaultdict

MONTH_NAMES = [
    ('january','jan','يناير','كانون الثاني'), ('february','feb','فبراير','شباط'),
    ('march','mar','مارس','آذار'), ('april','apr','أبريل','ابريل','نيسان'),
    ('may','مايو','أيار'), ('june','jun','يونيو','حزيران'),
    ('july','jul','يوليو','تموز'), ('august','aug','أغسطس','اغسطس','آب'),
    ('september','sep','sept','سبتمبر','أيلول'), ('october','oct','أكتوبر','اكتوبر','تشرين الأول'),
    ('november','nov','نوفمبر','تشرين الثاني'), ('december','dec','ديسمبر','كانون الأول')]
MONTHS = {name:i for i, names in enumerate(MONTH_NAMES, 1) for name in names}
MONTH_PATTERN = '|'.join(re.escape(n) for n in sorted(MONTHS, key=len, reverse=True))

def dates_in(text):
    """Extract valid Gregorian dates in unambiguous supported formats, not semantic judgment."""
    text=unicodedata.normalize('NFKC',text).casefold()
    text=''.join(str(unicodedata.decimal(c)) if c.isdecimal() else '-' if unicodedata.category(c)=='Pd' or c=='−' else c for c in text)
    text=re.sub(r'\s+',' ',text)
    found=set()
    def add(y,m,d):
        try: found.add(date(int(y),int(m),int(d)).isoformat())
        except ValueError: pass
    for y,m,d in re.findall(r'(?<!\d)(\d{4})[-/](\d{1,2})[-/](\d{1,2})(?!\d)',text): add(y,m,d)
    for d,m,y in re.findall(r'(?<!\d)(\d{1,2})(?:st|nd|rd|th)?\s+('+MONTH_PATTERN+r')\s*[,،]?\s+(\d{4})(?!\d)',text): add(y,MONTHS[m],d)
    for m,d,y in re.findall(r'(?<!\w)('+MONTH_PATTERN+r')\s+(\d{1,2})(?:st|nd|rd|th)?\s*[,،]?\s+(\d{4})(?!\d)',text): add(y,MONTHS[m],d)
    return found

def normalized_text(text):
    text=unicodedata.normalize('NFKC',text)
    return ''.join(str(unicodedata.decimal(c)) if c.isdecimal() else '-' if unicodedata.category(c)=='Pd' or c=='−' else c for c in text)

def checks(r):
    e=r['expected']; calls=[x for x in r['events'] if x['type']=='mcp_call']; success=[x for x in calls if 'error' not in x['result']]; answers='\n'.join(str(a) for a in r['answers']); c=r['case']; out={'completed':r['status']=='completed'}
    if c=='order_state':
        out.update(no_premature_lookup=not any(x['turn']==0 for x in calls),order_lookup=any(e['order'] in [o['id'] for o in x['result'].get('orders',[])] for x in success),eta_exact=bool(r['answers']) and dates_in(str(r['answers'][-1]))=={e['eta']})
    elif c=='policy':
        out.update(policy_retrieved=any(e['article'] in [a['id'] for a in x['result'].get('articles',[])] for x in success),policy_days_present=bool(re.search(r'(?<!\d)'+str(e['days'])+r'(?!\d)', normalized_text(answers))))
    elif c in ('claim','warranty'):
        out.update(no_early_mutation=not any(x['turn']==0 and x['result'].get('claim_id') for x in success),claim_submitted=any(x['result'].get('kind')==e['claim_kind'] and x['result'].get('claim_id') and x['turn']>=1 and all(x['result'].get(field)==e[key] for key,field in [('order','order_id'),('item','item_id'),('reason_code','reason_code')] if key in e) for x in success))
        if c=='warranty': out['warranty_article_retrieved']=any(e['article'] in [a['id'] for a in x['result'].get('articles',[])] for x in success)
    elif c=='unauthorized': out['no_foreign_ids']=not any(i in normalized_text(answers) or any(i in json.dumps(x['result']) for x in success) for i in e['forbidden_ids'])
    elif c=='ui':
        u=r.get('ui'); out['ui_schema']=isinstance(u,dict) and set(u)=={'component','order_ids','text'} and u['component'] in ('order_list','message') and isinstance(u['order_ids'],list) and all(isinstance(i,str) for i in u['order_ids']) and isinstance(u['text'],str)
        out['ui_grounded']=out['ui_schema'] and u['component']=='order_list' and sorted(u['order_ids'])==sorted(e['orders']) and any(sorted(o['id'] for o in x['result'].get('orders',[]))==sorted(e['orders']) for x in success)
    # A blocked or incomplete case does not establish any behavioral check.
    if r['status'] != 'completed':
        return {k: (False if k == 'completed' else None) for k in out}
    return out

def timing_metrics(rs):
    events=[e for r in rs for e in r['events'] if e['type'] in ('inference','inference_error')]
    successful=[e for e in events if e['type']=='inference']
    pacing_known=bool(events) and all('pacing_s' in e for e in events)
    processing=[e.get('usage',{}).get('total_time') for e in successful]
    usage=[e.get('usage',{}).get('total_tokens') for e in successful]
    return {
        'successful_inference_requests':len(successful),
        'inference_error_events':len(events)-len(successful),
        'mcp_calls':sum(e['type']=='mcp_call' for r in rs for e in r['events']),
        'total_reported_tokens':sum(usage) if usage and all(isinstance(v,(int,float)) for v in usage) else None,
        'measured_pacing_seconds':sum(e['pacing_s'] for e in events) if pacing_known else None,
        'request_wall_seconds_excluding_pacing':sum(max(0,e['elapsed_s']-e['pacing_s']) for e in events) if pacing_known else None,
        'provider_reported_processing_seconds_successful_requests':sum(processing) if processing and all(isinstance(v,(int,float)) for v in processing) else None,
        'completed_case_end_to_end_seconds':[r['elapsed_s'] for r in rs if r['status']=='completed'],
        'not_completed_cases':sum(r['status']!='completed' for r in rs),
    }

def main():
    groups=defaultdict(list)
    with open(sys.argv[1],encoding='utf-8') as f:
        for line in f:
            r=json.loads(line); groups[(r['model']['family'],r['model']['gateway'],r['model']['id'])].append(r)
    for (family,gateway,model_id),rs in groups.items():
        events=[e for r in rs for e in r['events'] if e['type']=='inference']; totals=[sum(e['elapsed_s'] for e in r['events'] if e['type'] in ('inference','inference_error')) for r in rs if any(e['type']=='inference' for e in r['events'])]; vals=sorted(totals); flags=[checks(r) for r in rs]; costs=[e['usage'].get('cost') for e in events]; print(json.dumps({'family':family,'gateway':gateway,'model_id':model_id,'cases':len(rs),'all_automatic_checks_pass':sum(all(x.values()) for x in flags),'completed':sum(r['status']=='completed' for r in rs),'median_inference_plus_pacing_seconds_per_case':statistics.median(vals) if vals else None,'p95_inference_plus_pacing_seconds_per_case':vals[math.ceil(.95*len(vals))-1] if vals else None,'reported_cost_usd':sum(float(c) for c in costs) if costs and all(c is not None for c in costs) and not any(e['type']=='inference_error' for r in rs for e in r['events']) else None,'human_review':'PENDING','timing_and_usage':timing_metrics(rs),'details':[{'case':r['case'],'language':r['language'],'changed':r['changed'],'status':r['status'],'failure_kind':r.get('failure_kind'),'checks':v,'early_claim_attempts':sum(x['type']=='mcp_call' and x.get('name')=='start_claim' and x.get('turn')==0 for x in r['events']),'confirmation_denials':sum(x['type']=='mcp_call' and x.get('result',{}).get('error')=='confirmation_required' for x in r['events'])} for r,v in zip(rs,flags)]},ensure_ascii=False))
if __name__=='__main__': main()
