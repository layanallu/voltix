"""Local regression fixtures only; no model inference or fabricated benchmark evidence."""
import json, os, unittest
from pathlib import Path
from unittest.mock import patch
from score import dates_in, checks
from free_inference import complete, request, counts, last, last_model

class Regression(unittest.TestCase):
    def test_dates(self):
        for s in ('19 December 2026','December\u202f19,\u202f2026','2026‑12‑19','١٩ ديسمبر ٢٠٢٦','۲۰۲۶-۱۲-۱۹'):
            self.assertEqual(dates_in(s),{'2026-12-19'})
        self.assertEqual(dates_in('2026-02-31'),set())
        self.assertEqual(dates_in('December 20, 2026'),{'2026-12-20'})
    def test_final_turn_only(self):
        r={'status':'completed','case':'order_state','expected':{'order':'X','eta':'2026-12-19'},'events':[],'answers':['19 December 2026','20 December 2026']}
        self.assertFalse(checks(r)['eta_exact'])
        r['answers'][-1]='December 19, 2026'; self.assertTrue(checks(r)['eta_exact'])
        r['answers'][-1]='December 19, 2026 or December 20, 2026'; self.assertFalse(checks(r)['eta_exact'])
    def test_qwen_config_and_payload(self):
        m=json.loads(Path('models-pilot-qwen.json').read_text())[0]
        with patch.dict(os.environ,{'VOLTIX_GROQ_FREE_CONFIRMED':'yes'}), patch('free_inference.request') as dispatch:
            complete(m,'test-key',[],[],False,{})
            self.assertEqual(dispatch.call_args.args[3]['max_completion_tokens'],768)
            self.assertEqual(dispatch.call_args.kwargs['min_model_interval'],61)
    def test_pacing(self):
        with patch.dict(counts,{'groq':0}),patch.dict(last,{'groq':90}),patch.dict(last_model,{('groq','test-model'):90},clear=True),patch('free_inference.time.monotonic',return_value=100),patch('free_inference.time.sleep') as sleep,patch('free_inference._groq_request'):
            request('groq','/chat/completions','test-key',{'model':'test-model'},min_model_interval=61)
            sleep.assert_called_once_with(51)
if __name__=='__main__': unittest.main()
