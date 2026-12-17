"""Offline scheduling, guards, and metrics regression tests; no inference."""
import json, unittest
from pathlib import Path
from expanded import schedule, failure_kind
from score import timing_metrics, checks
from fixtures import world
from client import MCP

class ExpandedTests(unittest.TestCase):
    def test_core_matrix(self):
        tasks=schedule('core',['en','ar'],73)
        self.assertEqual(len(tasks),6)
        for lang in ('en','ar'):
            rows=[(c['id'],changed) for _,l,changed,c in tasks if l==lang]
            self.assertEqual(rows,[('order_state',False),('policy',False),('policy',True)])
    def test_new_seed_and_changed_policy(self):
        tasks=schedule('core',['ar'],73)
        self.assertNotEqual(tasks[0][3]['expected']['order'],world(41)['orders'][1]['id'])
        for _,_,changed,case in tasks[1:]:
            with MCP(73,changed) as client:
                tool=next(t for t in client.tools() if 'article' in t['description'])
                result=client.call(tool['name'],{'topic':'returns'})
                self.assertIn(str(case['expected']['days']),result['articles'][0]['text'])
    def test_equal_budget(self):
        models=json.loads(Path('models-expanded.json').read_text())
        self.assertEqual({m['max_output_tokens'] for m in models},{768})
        self.assertEqual(len({m['id'] for m in models}),4)
        self.assertEqual(next(m for m in models if m['id']=='qwen/qwen3.8-27b')['min_model_interval_s'],61)
    def test_failure_classification(self):
        for err,kind in [('403 permission','provider_permission'),('429','provider_or_local_quota'),('Connection error','transport'),('Output truncated','output_budget')]:
            self.assertEqual(failure_kind({'status':'failed','error':err}),kind)
    def test_metrics_missing_and_pacing(self):
        r={'status':'completed','elapsed_s':64,'events':[{'type':'inference','elapsed_s':62,'pacing_s':60,'usage':{'total_tokens':120,'total_time':.25}},{'type':'mcp_call'}]}
        m=timing_metrics([r]); self.assertEqual(m['measured_pacing_seconds'],60); self.assertEqual(m['request_wall_seconds_excluding_pacing'],2); self.assertEqual(m['total_reported_tokens'],120)
        del r['events'][0]['pacing_s']; self.assertIsNone(timing_metrics([r])['measured_pacing_seconds'])
    def test_policy_numeric_boundary(self):
        r={'status':'completed','case':'policy','expected':{'article':'KB-RETURN','days':7},'events':[],'answers':['17 days']}
        self.assertFalse(checks(r)['policy_days_present']); r['answers']=['٧ أيام']; self.assertTrue(checks(r)['policy_days_present'])
if __name__=='__main__': unittest.main()
