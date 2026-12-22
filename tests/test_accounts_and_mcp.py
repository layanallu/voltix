import asyncio,copy,json,tempfile,unittest,os,sys,subprocess,socket,time
from pathlib import Path
from datetime import timedelta
from fastapi.testclient import TestClient
from voltix.api import create_app
from voltix.store import Store,ROOT,now
from voltix.demo_seed import seed
from voltix.contracts import ClaimInput
from voltix.retrieval import knowledge,products
from voltix.mcp_client import connect,call
class M2(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.cat=Path(self.tmp.name)/'catalog.json';self.cat.write_bytes((ROOT/'data/catalog.json').read_bytes())
        self.s=Store(Path(self.tmp.name)/'store.sqlite',self.cat)
        self.a=TestClient(create_app(self.s));self.b=TestClient(create_app(self.s))
    def recover(self,client,mobile='0500000001',code='246810'):
        r=client.post('/api/identity/start',json={'mobile':mobile});self.assertEqual(r.status_code,200)
        return client.post('/api/identity/verify',json={'challenge_id':r.json()['challenge_id'],'code':code})
    def test_recovery_persistent_sample_and_isolation(self):
        seed(self.s);seed(self.s)
        a=self.recover(self.a,'٠٥٠٠٠٠٠٠٠١').json()
        self.assertEqual(len(a['orders']),5);self.assertEqual({o['status'] for o in a['orders']},{'received','preparing','dispatched','completed'})
        b=self.recover(self.b,'00966500000002','135790').json()
        self.assertEqual(len(b['orders']),2);self.assertFalse({o['id'] for o in a['orders']}&{o['id'] for o in b['orders']})
        self.a.delete('/api/session');self.assertEqual(self.a.get('/api/orders').status_code,409)
        self.assertEqual(self.recover(self.a).json()['orders'],a['orders'])
    def test_recover_new_account_code_not_returned_on_get(self):
        a=self.a.post('/api/accounts',json={'name':'Test Customer','mobile':'0500000042','city':'Riyadh'}).json();self.assertRegex(a['recovery_code'],r'^\d{6}$')
        self.assertNotIn('recovery_code',self.a.get('/api/session').json())
        self.a.delete('/api/session');self.assertTrue(self.recover(self.a,a['mobile'],a['recovery_code']).json()['verified'])
    def test_challenge_wrong_browser_code_replay(self):
        seed(self.s);challenge=self.a.post('/api/identity/start',json={'mobile':'0500000001'}).json()['challenge_id']
        data={'challenge_id':challenge,'code':'246810'}
        self.assertEqual(self.b.post('/api/identity/verify',json=data).status_code,409)
        self.assertEqual(self.a.post('/api/identity/verify',json={**data,'code':'000000'}).status_code,409)
        self.assertEqual(self.a.post('/api/identity/verify',json=data).status_code,200)
        self.a.delete('/api/session');self.assertEqual(self.a.post('/api/identity/verify',json=data).status_code,409)
    def test_challenge_expiry_bruteforce_no_enumeration(self):
        seed(self.s);mobile='0500000001'
        def start(m):return self.a.post('/api/identity/start',json={'mobile':m})
        self.assertEqual(set(start(mobile).json()),set(start('0500000099').json()))
        for i in range(8):
            c=start(mobile).json()['challenge_id']
            self.assertEqual(self.a.post('/api/identity/verify',json={'challenge_id':c,'code':'000000'}).status_code,409)
        self.assertEqual(self.recover(self.a).status_code,409)
        with self.s.db() as c:c.execute('DELETE FROM recovery_limits')
        challenge=start(mobile).json()['challenge_id']
        with self.s.db() as c:c.execute('UPDATE challenges SET expires=? WHERE id=?',((now()-timedelta(seconds=1)).isoformat(),challenge))
        self.assertEqual(self.a.post('/api/identity/verify',json={'challenge_id':challenge,'code':'246810'}).status_code,409)
    def test_bilingual_retrieval_unseen(self):
        cases=[('I changed my mind, can I send it back unopened?','returns'),('لو غيرت رأيي اقدر ارجع الجهاز','returns'),('Is a faulty item covered?','warranty'),('جهازي خربان هل يشمله الضمان','warranty'),('my iPhone refuses to charge','iphone-charge'),('الايفون ما يشحن','iphone-charge'),('ماوس لوجيتك المؤشر يقطع','mouse-connection'),('سماعة سوني ما تتصل بالبلوتوث','audio-pairing'),('where is my parcel','delivery'),('وش صار على شحنتي','delivery'),('pixel camera blurry','pixel-camera'),('الشاشة السوداء في الماك بوك','laptop-power')]
        for q,expected in cases:
            with self.subTest(q=q):self.assertEqual(knowledge(q,self.s.public_catalog())[0]['id'],expected)
        self.assertEqual(knowledge('my cat likes flowers',self.s.public_catalog()),[])
    def test_data_driven_alias_and_kb_change(self):
        d=json.loads(self.cat.read_text(encoding='utf-8'));d['search_aliases']['iphone-18-pro']='uniqueword'
        a=copy.deepcopy(d['knowledge'][0]);a.update(id='new-article',title=['Unusual connector','موصل'],keywords=['xylophoneport']);d['knowledge'].append(a);self.cat.write_text(json.dumps(d,ensure_ascii=False),encoding='utf-8')
        self.assertEqual(products('uniqueword',self.s.public_catalog())[0]['id'],'iphone-18-pro')
        self.assertEqual(knowledge('xylophoneport',self.s.public_catalog())[0]['id'],'new-article')
    def test_confirm_authoritative_history_and_claim_list(self):
        seed(self.s);self.recover(self.a);t=self.a.cookies.get('voltix_session')
        o=next(o for o in self.s.list_orders(t) if o['status']=='completed' and (now()-__import__('datetime').datetime.fromisoformat(o['delivered_at'])).days<14)
        p=self.s.prepare(t,ClaimInput(order_id=o['id'],item_id=o['lines'][0]['item_id'],kind='return',reason_code='unopened'))
        self.s.save_history(t,[],[{'role':'assistant','text':'review','blocks':[{'type':'form','data':p}]}])
        a=self.a.post('/api/claims/confirm',json={'proposal_id':p['proposal_id']});self.assertEqual(a.status_code,200)
        b=self.a.post('/api/claims/confirm',json={'proposal_id':p['proposal_id']});self.assertEqual(a.json(),b.json())
        view=self.a.get('/api/session').json()['messages'];self.assertTrue(view[0]['blocks'][0]['data']['resolved']);self.assertEqual(len(view),2)
        self.assertIn(a.json()['id'],str(self.s.history(t)))
        async def scenario():
            async with connect(self.s,t) as mcp:self.assertEqual((await call(mcp,'list_claims',{}))['claims'],[a.json()])
        asyncio.run(scenario())
    def test_agent_learns_who_is_signed_in_through_mcp(self):
        # The assignment: the agent reaches data only through MCP. That includes the customer's identity.
        from voltix.assistant.runtime import signed_in_customer
        seed(self.s);self.recover(self.a);t=self.a.cookies.get('voltix_session')
        async def scenario():
            async with connect(self.s,t,agent=True) as mcp:
                who=await signed_in_customer(mcp)
                self.assertEqual((who['name'],who['mobile_last3']),('Layan Allhidaan','001'))
                self.assertNotIn('0500000001',json.dumps(who))
            async with connect(self.s,None,agent=True) as mcp:self.assertIsNone(await signed_in_customer(mcp))
        asyncio.run(scenario())
        runtime=(ROOT/'voltix/assistant/runtime.py').read_text()
        self.assertNotIn('store.account(',runtime);self.assertNotIn('store.require(',runtime)
    def test_external_sdk_streamable_http_requires_verification(self):
        from mcp import ClientSession
        from mcp.client.streamable_http import streamablehttp_client
        with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
        env={**os.environ,'VOLTIX_DB':str(self.s.path),'VOLTIX_CATALOG':str(self.cat),'VOLTIX_MCP_PORT':str(port)}
        proc=subprocess.Popen([sys.executable,'-m','voltix.mcp_server','--http'],cwd=ROOT,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            for _ in range(80):
                try:
                    with socket.create_connection(('127.0.0.1',port),timeout=.1):break
                except OSError:time.sleep(.1)
            else:self.fail('HTTP MCP server did not start')
            async def scenario():
                async with streamablehttp_client(f'http://127.0.0.1:{port}/mcp',httpx_client_factory=lambda **kwargs: __import__('httpx').AsyncClient(**kwargs,trust_env=False)) as (r,w,_):
                    async with ClientSession(r,w) as mcp:
                        await mcp.initialize()
                        self.assertEqual({x.name for x in (await mcp.list_tools()).tools},{'search_knowledge','search_products','find_customer_orders','get_order','start_claim','list_claims','withdraw_claim','cancel_order','prepare_cart'})
                        self.assertEqual((await call(mcp,'search_knowledge',{'query':'returns'}))['articles'][0]['id'],'returns')
                        self.assertIn('error',await call(mcp,'find_customer_orders',{}))
                        self.assertEqual((await call(mcp,'find_customer_orders',{'mobile':'0500000001'}))['failure']['code'],'verification_required')
            asyncio.run(scenario())
        finally:proc.terminate();proc.wait(timeout=10)
if __name__=='__main__':unittest.main()
