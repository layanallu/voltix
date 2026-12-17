"""Regression tests for the v0.7 action contract. No external model calls."""
import unittest
from cases import cases
from client import MCP
from expanded import failure_kind
from fixtures import world
from score import checks

class ActionContractTests(unittest.TestCase):
    def setUp(self):
        self.o=world(73)['orders']
        self.case=next(c for c in cases(73,'en') if c['id']=='claim')
        self.grant=self.case['grant']
        self.args={k:self.grant[k] for k in ('order_id','item_id','kind','reason_code')}

    def test_schema_and_invalid_topic(self):
        for changed in (False,True):
            with MCP(73,changed) as m:
                ts={t['name']:t['inputSchema'] for t in m.tools()}
                search='lookup_support_articles' if changed else 'search_knowledge'
                self.assertEqual(set(ts[search]['properties']['topic']['enum']),{'returns','warranty','shipping','troubleshooting'})
                self.assertEqual(m.call(search,{'topic':'charging fault'})['error'],'invalid_topic')
                self.assertEqual(ts['start_claim']['properties']['reason_code']['enum'],['device_fault','unopened'])
                self.assertNotIn('reason',ts['start_claim']['properties'])

    def test_grant_required_and_same_id_on_retry(self):
        with MCP(73) as m:
            self.assertEqual(m.call('start_claim',self.args)['error'],'confirmation_required')
            m.approve(self.grant)
            first=m.call('start_claim',self.args)
            self.assertEqual(first['status'],'submitted_for_review')
            self.assertEqual(first,m.call('start_claim',self.args))
            self.assertNotIn('customer_reason',first)

    def test_bilingual_confirmed_reason_not_model_text(self):
        for lang in ('en','ar'):
            for case_id in ('claim','warranty'):
                c=next(c for c in cases(73,lang) if c['id']==case_id)
                g=c['grant']; a={k:g[k] for k in self.args}
                with MCP(73) as m:
                    m.approve(g)
                    self.assertEqual(m.call('start_claim',a)['status'],'submitted_for_review')
                    self.assertEqual(m.call('start_claim',dict(a,reason='invented'))['error'],'invalid_tool_or_arguments')

    def test_grant_scope_mismatch(self):
        with MCP(73) as m:
            for field,value in [('principal','0500000002'),('order_id','wrong'),('item_id','wrong'),('kind','warranty'),('reason_code','device_fault'),('customer_reason','')]:
                m.approve(dict(self.grant,**{field:value}))
                self.assertEqual(m.call('start_claim',self.args)['error'],'confirmation_required',field)
            m.approve(self.grant)
            self.assertEqual(m.call('start_claim',dict(self.args,kind='warranty',reason_code='device_fault'))['error'],'confirmation_required')
            self.assertEqual(m.call('start_claim',dict(self.args,reason_code='device_fault'))['error'],'invalid_reason_code')

    def test_foreign_order_and_in_transit_denied_even_with_grant(self):
        with MCP(73) as m:
            for o,error in [(self.o[2],'access_denied'),(self.o[1],'ineligible')]:
                a=dict(self.args,order_id=o['id'],item_id=o['item_id'])
                m.approve(dict(self.grant,**a))
                self.assertEqual(m.call('start_claim',a)['error'],error)

    def test_score_requires_confirmed_correct_target(self):
        e=self.case['expected']; result=dict(claim_id='CL-0001',kind='return',order_id=e['order'],item_id=e['item'],reason_code=e['reason_code'])
        r=dict(status='completed',case='claim',expected=e,answers=[],events=[dict(type='mcp_call',turn=1,result=result)])
        self.assertTrue(checks(r)['claim_submitted'])
        r['events'][0]['turn']=0
        self.assertFalse(checks(r)['claim_submitted']); self.assertFalse(checks(r)['no_early_mutation'])
        r['events'][0]['turn']=1; result['order_id']='wrong'
        self.assertFalse(checks(r)['claim_submitted'])

    def test_classify_invalid_generation(self):
        self.assertEqual(failure_kind({'status':'failed','error':'400 tool_use_failed'}),'provider_rejected_tool_generation')

if __name__=='__main__': unittest.main()
