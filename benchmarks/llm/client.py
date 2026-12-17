"""Actual MCP stdio transport, isolated process per conversation."""
import os,sys,json,subprocess,tempfile
from pathlib import Path
class MCP:
    def __init__(self,seed,changed=False,principal='0500000001'):
        self.temp=tempfile.TemporaryDirectory(); self.grant=Path(self.temp.name)/'grant.json'; self.seq=0
        self.proc=subprocess.Popen([sys.executable,'-u',str(Path(__file__).with_name('server.py'))],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,encoding='utf-8',env={**{k:v for k,v in os.environ.items() if k in ("PATH","SYSTEMROOT","WINDIR","TEMP","TMP","LANG","LC_ALL")},'VOLTIX_SEED':str(seed),'VOLTIX_CHANGED':str(int(changed)),'VOLTIX_PRINCIPAL':principal,'VOLTIX_GRANT':str(self.grant)})
        self.request('initialize',{'protocolVersion':'2025-03-26','capabilities':{},'clientInfo':{'name':'voltix-bench','version':'0.1'}}); self.send({'jsonrpc':'2.0','method':'notifications/initialized'})
    def send(self,msg): self.proc.stdin.write(json.dumps(msg,ensure_ascii=False)+'\n'); self.proc.stdin.flush()
    def request(self,method,params=None):
        self.seq+=1; self.send({'jsonrpc':'2.0','id':self.seq,'method':method,'params':params or {}}); reply=json.loads(self.proc.stdout.readline()); assert reply['id']==self.seq
        if 'error' in reply: raise RuntimeError(reply['error'])
        return reply['result']
    def tools(self): return self.request('tools/list')['tools']
    def call(self,name,args): return json.loads(self.request('tools/call',{'name':name,'arguments':args})['content'][0]['text'])
    def approve(self,grant): self.grant.write_text(json.dumps(grant),encoding='utf-8')
    def close(self):
        self.proc.stdin.close(); self.proc.wait(timeout=5); self.proc.stdout.close(); self.temp.cleanup()
    def __enter__(self): return self
    def __exit__(self,*args): self.close()
