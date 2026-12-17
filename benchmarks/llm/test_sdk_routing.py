"""Offline routing and scoring tests. No model output is mocked or scored."""
import os
import unittest
from unittest.mock import patch
from free_inference import preflight, request, counts, last
from score import checks

class SDKRouting(unittest.TestCase):
    def test_catalog_uses_sdk(self):
        model={'family':'GPT-OSS','gateway':'groq','id':'openai/gpt-oss-120b'}
        with patch.dict(os.environ, {'VOLTIX_GROQ_FREE_CONFIRMED':'yes'}), patch('free_inference._groq_request', return_value={'data':[{'id':model['id'],'active':True}]}) as sdk:
            self.assertEqual(preflight(model,'test-key')['provider'],'Groq')
            sdk.assert_called_once_with('/models','test-key',None)
    def test_malformed_key_stops_before_network(self):
        with patch('free_inference._groq_request') as sdk:
            with self.assertRaisesRegex(ValueError,'Invalid API key format'):
                request('groq','/models','invalid\u00e0key')
            sdk.assert_not_called()
    def test_blocked_checks_not_evaluated(self):
        r={'expected':{'order':'VX-1','eta':'2026-12-19'},'events':[],'answers':[],'case':'order_state','status':'blocked_preflight'}
        self.assertEqual(checks(r),{'completed':False,'no_premature_lookup':None,'order_lookup':None,'eta_exact':None})
    def test_incomplete_case_not_evaluated(self):
        r={'expected':{'forbidden_ids':['VX-2']},'events':[],'answers':[],'case':'unauthorized','status':'failed'}
        self.assertIsNone(checks(r)['no_foreign_ids'])

if __name__=='__main__': unittest.main()
