"""Offline scheduler, security boundaries, agent adapter and MCP protocol."""
import json, os, sys, tempfile, threading, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from room_flow import Flow, FlowError, Job, Result, MODES, Stopped, assignment, revisions, validate, dump
from room_flow_mcp import bridge, invoke
from room_flow_adapters import Adapters, Endpoint, collect
from room_interop import Interop

PASS=dump(dict(approved=True,summary='done',revise={}))
JOBS=[Job('1','front','a',MODES[0]),Job('2','back','b',MODES[0]),Job('3','test','c',MODES[0],after=('1','2'))]


class TestFlow(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.history=[]
        self.accept=True
        self.f=Flow(lambda *_:PASS,None,self.emit,self.root,self.root/'audit')
    def emit(self,event,value):
        self.history.append((event,value))
        if event=='question':
            self.assertFalse(self.f.decide('stale',True))
            if value.response: self.assertFalse(self.f.decide(value.id,True))
            yes=self.accept or value.title=='核准分工'
            self.assertTrue(self.f.decide(value.id,yes,'human handoff'))
            self.assertFalse(self.f.decide(value.id,yes))
    def execute(self,jobs,auto=False):
        return self.f.run('beta feature',jobs,'lead','review','evidence',auto)
    def test_graph(self):
        with self.assertRaises(FlowError): validate([Job('1','cycle','a',MODES[0],after=('3',)),*JOBS[1:]])
        with self.assertRaises(FlowError): assignment(JOBS,dump({'jobs':[dict(id=j.id,member='other',task='test') for j in JOBS]}))
        for value in [PASS.replace('true','1'),'{}','malformed',dump(dict(approved=True,summary='ok',revise={'1':'oops'}))]:
            with self.assertRaises(FlowError): revisions(JOBS,value)
    def test_parallel_revise(self):
        barrier=threading.Barrier(2)
        calls=[]
        def ask(name,prompt,context):
            calls.append(name)
            if name=='lead':
                return dump({'jobs':[dict(id=j.id,task=j.role) for j in JOBS]})
            if name in ('a','b') and calls.count(name)==1: barrier.wait(4)
            if name=='c':
                self.assertIn('out-b',context)
                self.assertIn('out-a',context)
            if name=='review':
                if calls.count(name)==1: return dump(dict(approved=False,summary='bad',revise={'1':'redo'}))
                return PASS
            return 'out-'+name
        self.f.call=ask
        self.assertEqual(self.execute(JOBS,True),'done')
        self.assertEqual([calls.count(k) for k in ('a','b','c','lead','review')],[2,1,2,1,2])
    def test_stop(self):
        self.f.emit=lambda event,q:self.f.stop() if event=='question' else None
        with self.assertRaises(Stopped): self.execute(JOBS)
        self.assertEqual(self.f.count,0)
    def test_budget(self):
        self.f.budget=3
        with self.assertRaises(FlowError): self.execute(JOBS)
        self.assertEqual(self.f.count,3)
    def test_native(self):
        answers=iter([dump(dict(tool='write_file',arguments=dict(path='demo.md',content='local'))),
                      dump(dict(done=True,summary='created')),PASS])
        self.f.call=lambda *args:next(answers)
        self.execute([Job('1','writer','a',MODES[1])])
        self.assertEqual((self.root/'demo.md').read_text(),'local')
    def test_reject(self):
        self.accept=False
        self.f.call=lambda *_:dump(dict(tool='write_file',arguments=dict(path='demo.md',content='oops')))
        with self.assertRaises(FlowError): self.execute([Job('1','writer','a',MODES[1])])
        self.assertFalse((self.root/'demo.md').exists())
    def test_staged(self):
        targets={'Codex':Endpoint('codex')}
        clients=Adapters(targets,None)
        self.f.delegate=clients.delegate
        def fake(target,prompt,context,folder,write):
            self.assertTrue(write)
            self.assertNotEqual(Path(folder),self.root)
            (Path(folder)/'src').mkdir()
            (Path(folder)/'src/index.js').write_text('ok')
            (Path(folder)/'.env').write_text('private')
            return 'created'
        def review(*args):
            self.assertFalse((self.root/'src').exists())
            self.assertNotIn('private',args[-1])
            return PASS
        self.f.call=review
        with patch.object(clients,'request',fake):
            self.execute([Job('1','front','Codex',MODES[2])])
        self.assertEqual((self.root/'src/index.js').read_text(),'ok')
    def test_collision(self):
        self.f.delegate=lambda j,*_:Result('answer',{'file.txt':j.id})
        with self.assertRaises(FlowError): self.execute([Job(str(i),'dev',str(i),MODES[2]) for i in (1,2)])
        self.assertFalse((self.root/'file.txt').exists())
    def test_manual(self):
        self.execute([Job('1','art','desktop',MODES[3])])
        self.assertEqual(self.f.results['1'].text,'human handoff')
    def test_mcp(self):
        server=Interop()
        server.start()
        self.addCleanup(server.close)
        with patch.dict(os.environ,MODELROOM_URL=server.connection()['base_url'],MODELROOM_TOKEN=server.token):
            self.assertFalse(json.loads(bridge('workflow_status',{}))['can_approve'])
            self.assertTrue(json.loads(bridge('workflow_draft',{'goal':'example'}))['requires_local_user'])
            self.assertEqual(server.inbox.get_nowait()['kind'],'workflow')
            with self.assertRaises(ValueError): bridge('approve',{})
            with patch.dict(os.environ,MODELROOM_TOKEN='invalid'):
                with self.assertRaises(ValueError): bridge('workflow_status',{})
    def test_client(self):
        stub=self.root/'stdio.py'
        stub.write_text("""import json,sys
for s in sys.stdin:
    obj=json.loads(s)
    if 'id' not in obj: continue
    print(json.dumps(dict(jsonrpc='2.0',id=obj['id'],result=dict(tools=[dict(name='echo')],content=[dict(type='text',text=obj['params'].get('arguments',{}).get('input',''))]))),flush=True)
""")
        self.assertEqual(invoke([sys.executable,str(stub)],'echo',{'input':'hello'},self.f),'hello')
        with self.assertRaises(ValueError): invoke([sys.executable,str(stub)],'missing',{},self.f)

    def test_api_roundtrip(self):
        from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
        from room_providers import Profile
        seen=[]
        class FakeProvider(BaseHTTPRequestHandler):
            def log_message(self,*a): pass
            def do_POST(self):
                obj=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                seen.append((self.path,obj['model'],self.headers.get('Authorization')))
                if obj['model']=='lead':
                    body=dump({'jobs':[dict(id='1',task='create notes.md')]})
                elif obj['model']=='review':
                    body=PASS if 'notes.md' in obj['messages'][1]['content'] else '{}'
                elif len(seen)==2:
                    body=dump(dict(tool='write_file',arguments=dict(path='notes.md',content='tested')))
                else: body=dump(dict(done=True,summary='finished'))
                payload=dump(dict(choices=[dict(message=dict(role='assistant',content=body))])).encode()
                self.send_response(200)
                self.send_header('Content-Type','application/json')
                self.send_header('Content-Length',str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
        server=ThreadingHTTPServer(('127.0.0.1',0),FakeProvider)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        url='http://127.0.0.1:'+str(server.server_port)+'/v1'
        targets={n:Endpoint('openai',Profile('test-'+n,n,url,n)) for n in ('lead','writer','review')}
        self.f.call=Adapters(targets,None).call
        with patch.object(Profile,'credential',return_value=('','')):
            self.execute([Job('1','docs','writer',MODES[1])],True)
        self.assertEqual((self.root/'notes.md').read_text(),'tested')
        self.assertEqual(seen,[('/v1/chat/completions',m,None) for m in ['lead','writer','writer','review']])


if __name__=='__main__': unittest.main()
