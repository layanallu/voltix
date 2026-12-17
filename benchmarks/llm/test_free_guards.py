import unittest
from free_inference import zero_pricing, select_endpoint, complete
class FreeGuards(unittest.TestCase):
    def test_zero(self):
        self.assertTrue(zero_pricing({'prompt':'0','completion':'0','request':'0'}))
        for p in ({'prompt':'0'}, {'prompt':'0','completion':'0.01'}, {'prompt':'0','completion':'0','request':'1'}, {'prompt':'0','completion':'unknown'}): self.assertFalse(zero_pricing(p))
    def test_select(self):
        e={'tag':'free-test','pricing':{'prompt':'0','completion':'0'},'supported_parameters':['tools','tool_choice']}
        self.assertEqual(select_endpoint([e]),e)
        self.assertIsNone(select_endpoint([{**e,'pricing':{'prompt':'1','completion':'0'}}]))
        self.assertIsNone(select_endpoint([{**e,'supported_parameters':[]}]))
    def test_paid_rejected_before_network(self):
        with self.assertRaisesRegex(RuntimeError,'Free endpoint guard'):
            complete({'gateway':'openrouter','id':'openai/gpt-oss-120b','provider':'test'},'not-a-key',[],[],False,{})
if __name__=='__main__': unittest.main()
