import asyncio,copy,json,tempfile,unittest
from pathlib import Path
from fastapi.testclient import TestClient
from voltix.api import create_app
from voltix.store import Store,ROOT,now
from voltix.contracts import Checkout
from voltix.mcp_client import connect,call

class Integration(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.catalog=Path(self.tmp.name)/'catalog.json';self.catalog.write_bytes((ROOT/'data/catalog.json').read_bytes())
        self.s=Store(Path(self.tmp.name)/'store.db',self.catalog)
        self.app=create_app(self.s);self.a=TestClient(self.app);self.b=TestClient(self.app)
    def body(self):return {'lines':[{'id':'iphone-18-pro','color':0,'option':0,'qty':2}],'delivery':'pickup','request_id':'unique-key-123456789'}
    def login(self,c):
        registered=c.get('/api/session').json()
        if registered['verified']:return registered
        mobile='0500000041' if c is self.a else '0500000042'
        return c.post('/api/accounts',json={'name':'Test Customer','mobile':mobile,'city':'Riyadh'}).json()
    def purchased(self,c=None):
        c=c or self.a;self.login(c);return c.post('/api/orders',json=self.body()).json()['order']
    def delivered(self):
        token,_=self.s.new_account()
        o=self.s.checkout(token,Checkout.model_validate(self.body()));o['status']='completed';o['delivered_at']=now().isoformat()
        with self.s.db() as c:c.execute('UPDATE orders SET payload=? WHERE id=?',(json.dumps(o),o['id']))
        return token,o
    def test_catalog_and_assets(self):
        self.assertEqual(len(self.a.get('/api/catalog').json()['products']),15)
        self.assertEqual(self.a.get('/').status_code,200);self.assertEqual(self.a.get('/static/styles.css').status_code,200)
        self.assertNotIn('VOLTIX_SESSION',self.a.get('/api/catalog').text)
    def test_checkout_price_snapshot_idempotency(self):
        o=self.purchased();self.assertEqual(o['lines'][0]['unitPrice'],4699);self.assertEqual(o['delivery'],'pickup')
        self.assertEqual(self.purchased()['id'],o['id'])
        self.assertEqual(len(self.a.get('/api/orders').json()),1)
        body=self.body();body['lines'][0]['qty']=3;self.assertEqual(self.a.post('/api/orders',json=body).status_code,409)
    def test_invalid_input_and_unavailable(self):
        self.login(self.a);body=self.body();body['lines'][0]['unitPrice']=1
        self.assertEqual(self.a.post('/api/orders',json=body).status_code,422)
        body=self.body();body['lines'][0]['color']=999
        self.assertEqual(self.a.post('/api/orders',json=body).status_code,409)
        body=self.body();body['lines'][0]['qty']=0
        self.assertEqual(self.a.post('/api/orders',json=body).status_code,422)
    def test_checkout_rejects_unauthorized_and_stale_price(self):
        self.assertEqual(self.a.post('/api/orders',json=self.body()).status_code,409)
        self.login(self.a);body=self.body();body['expected_total']=1
        self.assertEqual(self.a.post('/api/orders',json=body).status_code,409)
        self.assertEqual(self.a.get('/api/orders').json(),[])
    def test_cookie_isolation_logout_and_csrf(self):
        self.purchased();self.assertEqual(self.b.get('/api/orders').status_code,409)
        self.login(self.b);self.assertEqual(self.b.get('/api/orders').json(),[])
        self.assertEqual(self.a.post('/api/orders',json=self.body(),headers={'origin':'https://other.example'}).status_code,403)
        self.a.delete('/api/session');self.assertEqual(self.a.get('/api/orders').status_code,409)
    def test_live_catalog_change_preserves_old_price_snapshot(self):
        old=self.purchased();d=json.loads(self.catalog.read_text(encoding='utf-8'));d['products'][0]['price']=5000
        self.catalog.write_text(json.dumps(d,ensure_ascii=False),encoding='utf-8');self.assertEqual(self.a.get('/api/catalog').json()['products'][0]['price'],5000)
        self.assertEqual(self.a.get('/api/orders').json()[0]['lines'][0]['unitPrice'],old['lines'][0]['unitPrice'])
    def test_mcp_real_discovery_search_policy_change_and_isolation(self):
        token,o=self.delivered();a=self.s.account(token);foreign,_=self.s.new_account()
        async def scenario():
            async with connect(self.s,token) as session:
                names={t.name for t in (await session.list_tools()).tools};self.assertIn('find_customer_orders',names);self.assertNotIn('confirm_claim',names)
                self.assertEqual((await call(session,'find_customer_orders',{'mobile':a['mobile']}))['orders'][0]['id'],o['id'])
                r=await call(session,'search_knowledge',{'query':'returns'});self.assertIn('14 days',r['articles'][0]['body'][0])
                d=json.loads(self.catalog.read_text(encoding='utf-8'));d['policies']['return_days']=7;self.catalog.write_text(json.dumps(d,ensure_ascii=False),encoding='utf-8')
                r=await call(session,'search_knowledge',{'query':'returns'});self.assertIn('7 days',r['articles'][0]['body'][0])
            async with connect(self.s,foreign) as session:
                self.assertIn('error',await call(session,'get_order',{'order_id':o['id']}))
                self.assertIn('error',await call(session,'find_customer_orders',{'mobile':a['mobile']}))
        asyncio.run(scenario())
    def test_mcp_claim_consent_and_replay(self):
        token,o=self.delivered();foreign,_=self.s.new_account()
        async def scenario():
            async with connect(self.s,token) as session:
                args={'order_id':o['id'],'item_id':o['lines'][0]['item_id'],'kind':'return','reason_code':'unopened'}
                proposal=await call(session,'prepare_claim',args);self.assertEqual(proposal['status'],'confirmation_required')
                with self.s.db() as c:self.assertEqual(c.execute('SELECT count(*) FROM claims').fetchone()[0],0)
                warranty=await call(session,'prepare_claim',{**args,'kind':'warranty','reason_code':'device_fault'})
            async with connect(self.s,foreign,True) as s:self.assertIn('error',await call(s,'confirm_claim',{'proposal_id':proposal['proposal_id']}))
            async with connect(self.s,token,True) as s:
                first=await call(s,'confirm_claim',{'proposal_id':proposal['proposal_id']})
                self.assertEqual(first['status'],'submitted');self.assertEqual(first,await call(s,'confirm_claim',{'proposal_id':proposal['proposal_id']}))
                self.assertIn('error',await call(s,'confirm_claim',{'proposal_id':warranty['proposal_id']}))
                self.assertEqual(len(self.s.list_claims(token)),1)
        asyncio.run(scenario())
    def test_mcp_denies_ineligible_and_unauthenticated(self):
        o=self.purchased();token=self.a.cookies.get('voltix_session')
        async def scenario():
            async with connect(self.s,token) as s:
                self.assertIn('error',await call(s,'prepare_claim',{'order_id':o['id'],'item_id':o['lines'][0]['item_id'],'kind':'return','reason_code':'unopened'}))
            async with connect(self.s) as s:
                self.assertIn('error',await call(s,'get_order',{'order_id':o['id']}))
                self.assertIn('articles',await call(s,'search_knowledge',{'query':'returns'}))
        asyncio.run(scenario())
    def test_agent_disabled_without_opt_in(self):
        self.login(self.a);self.assertEqual(self.a.post('/api/chat',json={'message':'Hello','language':'en'}).status_code,503)
    def test_catalog_add_category_brand_and_variant_contract(self):
        d=json.loads(self.catalog.read_text(encoding='utf-8'));d['categories'].append({'id':'new-category','en':'New category','ar':'فئة جديدة','line':['New','جديد']})
        p=copy.deepcopy(d['products'][0]);p.update(id='new-model',name='New Model',brand='New Brand',category='new-category');p['specs'].append({'en':'Novel spec','ar':'جديد','value':'123'});p['options'].append({'label':'New variant','delta':111})
        d['products'].append(p);d['featured'].append(p['id']);self.catalog.write_text(json.dumps(d,ensure_ascii=False),encoding='utf-8')
        result=self.a.get('/api/catalog').json();self.assertEqual(len(result['products']),16)
        self.login(self.a);body=self.body();body['lines']=[{'id':'new-model','color':0,'option':len(p['options'])-1,'qty':1}]
        self.assertEqual(self.a.post('/api/orders',json=body).json()['order']['lines'][0]['unitPrice'],p['price']+111)
    def test_http_confirm_bound_to_session(self):
        token,order=self.delivered();other,_=self.s.new_account()
        from voltix.contracts import ClaimInput
        proposal=self.s.prepare(token,ClaimInput(order_id=order['id'],item_id=order['lines'][0]['item_id'],kind='return',reason_code='unopened'))
        self.b.cookies.set('voltix_session',other);self.assertEqual(self.b.post('/api/claims/confirm',json={'proposal_id':proposal['proposal_id']}).status_code,409)
        self.a.cookies.set('voltix_session',token);r=self.a.post('/api/claims/confirm',json={'proposal_id':proposal['proposal_id']})
        self.assertEqual(r.status_code,200);self.assertEqual(r.json()['status'],'submitted')
class DemoDates(unittest.TestCase):
    """Demo orders stay relative to today, however old the database is."""
    def test_dates_are_reanchored_on_start_but_changed_orders_keep_theirs(self):
        import datetime
        from voltix.demo_seed import seed
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        s=Store(Path(tmp.name)/'s.sqlite');seed(s)
        def orders():
            with s.db() as c:return {r['id']:json.loads(r['payload']) for r in c.execute('SELECT id,payload FROM orders')}
        fresh=orders();cancelled=next(i for i,o in fresh.items() if o['status']=='preparing');aged=copy.deepcopy(fresh)
        with s.db() as c:
            for i,o in aged.items():
                for k in ('created','delivered_at','estimated_delivery_at'):
                    if o.get(k):o[k]=(datetime.datetime.fromisoformat(o[k])-datetime.timedelta(days=30)).isoformat()
                if i==cancelled:o['status']='cancelled'
                c.execute('UPDATE orders SET payload=? WHERE id=?',(json.dumps(o),i))
        seed(s);after=orders();today=now()
        for i,o in after.items():
            if i==cancelled:
                self.assertEqual(o['status'],'cancelled');self.assertLess(o['created'],fresh[i]['created']);continue
            self.assertEqual(o['created'][:10],fresh[i]['created'][:10])
            if o['status']=='completed':self.assertLess(o['delivered_at'],today.isoformat())
            else:self.assertGreater(o['estimated_delivery_at'],today.isoformat())
if __name__=='__main__':unittest.main()
