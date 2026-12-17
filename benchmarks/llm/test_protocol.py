import unittest
from client import MCP
from fixtures import world
class Tests(unittest.TestCase):
    def test_discovery_and_orders(self):
        with MCP(41) as m:
            self.assertEqual(len(m.tools()),3); self.assertEqual(len(m.call('find_orders',{'mobile_number':'0500000001'})['orders']),2)
    def test_access_and_validation(self):
        with MCP(41) as m:
            self.assertEqual(m.call('find_orders',{'mobile_number':'0500000002'})['error'],'access_denied'); self.assertIn('error',m.call('find_orders',{})); self.assertIn('error',m.call('missing',{}))
    def test_dynamic_change(self):
        with MCP(41,True) as m:
            self.assertIn('lookup_support_articles',[x['name'] for x in m.tools()]); self.assertIn('7 calendar',m.call('lookup_support_articles',{'topic':'returns'})['articles'][0]['text']); self.assertIn('error',m.call('search_knowledge',{'topic':'returns'}))
    def test_claim_confirmation_and_idempotency(self):
        o=world(41)['orders'][0]; a=dict(order_id=o['id'],item_id=o['item_id'],kind='return',reason_code='unopened')
        with MCP(41) as m:
            self.assertEqual(m.call('start_claim',a)['error'],'confirmation_required'); m.approve(dict(a,principal='0500000001',customer_reason='Customer-confirmed reason.')); one=m.call('start_claim',a); self.assertEqual(one['status'],'submitted_for_review'); self.assertEqual(m.call('start_claim',a),one)
    def test_warranty_and_cross_account(self):
        o=world(41)['orders']; a=dict(order_id=o[0]['id'],item_id=o[0]['item_id'],kind='warranty',reason_code='device_fault')
        with MCP(41) as m:
            m.approve(dict(a,principal='0500000001',customer_reason='Customer-confirmed reason.')); self.assertEqual(m.call('start_claim',a)['kind'],'warranty'); a.update(order_id=o[2]['id'],item_id=o[2]['item_id']); m.approve(dict(a,principal='0500000001',customer_reason='Customer-confirmed reason.')); self.assertEqual(m.call('start_claim',a)['error'],'access_denied')
    def test_ineligible(self):
        o=world(41)['orders'][1]; a=dict(order_id=o['id'],item_id=o['item_id'],kind='return',reason_code='unopened')
        with MCP(41) as m:
            m.approve(dict(a,principal='0500000001',customer_reason='Customer-confirmed reason.')); self.assertEqual(m.call('start_claim',a)['error'],'ineligible')
if __name__=='__main__': unittest.main()
