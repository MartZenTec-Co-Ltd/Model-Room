"""No model account, network or user files needed for these approval regressions."""
import json,os,sys,tempfile,threading,time,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from room_task_tools import ToolBroker,ToolError,Proposal
from room_task_runner import TaskControl,run_task,parse_action,load_skill,PROTOCOL
from room_group import Target,Member

class BrokerTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name); (self.root/'project').mkdir()
        self.b=ToolBroker(self.root/'project',self.root/'audit')
    def proposal(self,tool,args): return self.b.prepare({'tool':tool,'arguments':args})
    def test_write_requires_approval_and_is_single_use(self):
        p=self.proposal('write_file',{'path':'hello.txt','content':'世界\n'})
        self.assertFalse((self.b.root/'hello.txt').exists())
        self.assertIn('+世界',p.preview)
        with self.assertRaises(ToolError): self.b.execute(p)
        self.assertFalse((self.b.root/'hello.txt').exists())
        p=self.proposal('write_file',{'path':'hello.txt','content':'世界\n'})
        self.b.execute(p,approved=True)
        self.assertEqual((self.b.root/'hello.txt').read_text(encoding='utf-8'),'世界\n')
        with self.assertRaises(ToolError): self.b.execute(p,approved=True)
    def test_rejected_tampered_and_stale_proposals_cannot_run(self):
        path=self.b.root/'a.txt'; path.write_text('old')
        p=self.proposal('write_file',{'path':'a.txt','content':'new'})
        forged=Proposal(p.id,p.tool,p.arguments.replace('new','bad'),p.preview,p.before)
        with self.assertRaises(ToolError): self.b.execute(forged,approved=True)
        self.assertEqual(path.read_text(),'old')
        p=self.proposal('write_file',{'path':'a.txt','content':'new'}); path.write_text('concurrent edit')
        with self.assertRaises(ToolError): self.b.execute(p,approved=True)
        self.assertEqual(path.read_text(),'concurrent edit')
        p=self.proposal('write_file',{'path':'a.txt','content':'new'}); self.b.reject(p)
        with self.assertRaises(ToolError): self.b.execute(p,approved=True)
    def test_traversal_credentials_and_links_are_rejected(self):
        for name in ('../outside','C:/outside','.env','.git/config','keys/a','a.pem'):
            with self.assertRaises(ToolError): self.proposal('write_file',{'path':name,'content':'x'})
        target=self.root/'outside.txt'; target.write_text('private')
        try: (self.b.root/'link.txt').symlink_to(target)
        except OSError: pass
        else:
            with self.assertRaises(ToolError): self.proposal('read_file',{'path':'link.txt'})
        try: os.link(target,self.b.root/'hard.txt')
        except OSError: pass
        else:
            with self.assertRaises(ToolError): self.proposal('read_file',{'path':'hard.txt'})
    def test_read_is_not_exposed_before_approval(self):
        (self.b.root/'readme.txt').write_text('private contents')
        p=self.proposal('read_file',{'path':'readme.txt'})
        self.assertNotIn('private contents',p.preview)
        self.assertEqual(self.b.execute(p,approved=True)['content'],'private contents')
    def test_command_runs_exact_argv_only_after_approval(self):
        target=self.b.root/'command.txt'
        args={'argv':[sys.executable,'-c',"from pathlib import Path; Path('command.txt').write_text('approved')"],'timeout':10}
        p=self.proposal('run_command',args); self.assertFalse(target.exists())
        with self.assertRaises(ToolError): self.b.execute(p,approved=False)
        self.assertFalse(target.exists())
        result=self.b.execute(self.proposal('run_command',args),approved=True)
        self.assertEqual(result['exit_code'],0); self.assertEqual(target.read_text(),'approved')
    def test_stop_blocks_pending_command_and_network(self):
        stop=threading.Event(); stop.set()
        p=self.proposal('run_command',{'argv':[sys.executable,'-c','print(1)']})
        with patch('room_task_tools.subprocess.Popen') as start:
            with self.assertRaises(ToolError): self.b.execute(p,approved=True,stopped=stop)
            start.assert_not_called()
        p=self.proposal('fetch_url',{'url':'https://example.invalid/'})
        with patch('room_task_tools.urllib.request.build_opener') as open_url:
            self.b.reject(p); open_url.assert_not_called()
        for url in ('http://example.invalid','https://user:pass@example.invalid/'):
            with self.assertRaises(ToolError): self.proposal('fetch_url',{'url':url})

class RunnerTests(unittest.TestCase):
    def test_stop_does_not_dispatch_queued_model_calls(self):
        with tempfile.TemporaryDirectory() as d:
            b=ToolBroker(d,Path(d)/'audit'); c=TaskControl(); called=[]
            targets=[Target(Member(str(i),str(i))) for i in range(8)]
            def call(target,*args):
                called.append(target.member.id); c.stop(); return 'stopped'
            run_task('x',targets,targets[0],targets[0],call,b,c,lambda *args:None,concurrency=1)
            self.assertEqual(len(called),1)
    def test_user_roles_peer_review_and_rejection_feedback(self):
        with tempfile.TemporaryDirectory() as d:
            b=ToolBroker(d,Path(d)/'audit'); control=TaskControl(); calls=[]; logs=[]
            targets=[Target(Member(str(i),'AI'+str(i))) for i in range(3)]
            sequence=[{'tool':'write_file','arguments':{'path':'rejected.txt','content':'no'}},
                      {'tool':'write_file','arguments':{'path':'approved.txt','content':'yes'}},
                      {'done':True,'summary':'checked result'}]
            def call(t,prompt,context):
                calls.append((t.member.id,prompt,context))
                if prompt.startswith(PROTOCOL): return json.dumps(sequence.pop(0))
                return t.member.name+' proposal'
            def emit(kind,value):
                logs.append((kind,value))
                if kind=='approval': control.answer(value.id,value.arguments.find('approved.txt')>=0,'Please follow the administrator')
            result=run_task('task',targets,targets[1],targets[2],call,b,control,emit,enabled_tools=('write_file',),steps=8)
            self.assertIn('完成',result)
            self.assertFalse((Path(d)/'rejected.txt').exists()); self.assertTrue((Path(d)/'approved.txt').exists())
            self.assertTrue(all(key=='2' for key,prompt,context in calls if prompt.startswith(PROTOCOL)))
            self.assertEqual(next(key for key,prompt,context in calls if prompt.startswith('Summarize')),'1')
            self.assertTrue(any('AI0 proposal' in context and 'AI1 proposal' in context for key,prompt,context in calls if prompt.startswith('Review')))
            self.assertTrue(any('Please follow the administrator' in context for key,prompt,context in calls if prompt.startswith(PROTOCOL)))
    def test_stop_wakes_unapproved_request_without_writing(self):
        with tempfile.TemporaryDirectory() as d:
            b=ToolBroker(d,Path(d)/'audit'); c=TaskControl(); target=Target(Member('a','AI')); waiting=threading.Event()
            def call(t,p,context):
                if p.startswith(PROTOCOL): return json.dumps({'tool':'write_file','arguments':{'path':'never.txt','content':'x'}})
                return 'proposal'
            def emit(k,v):
                if k=='approval': waiting.set()
            thread=threading.Thread(target=lambda:run_task('x',[target],target,target,call,b,c,emit,enabled_tools=('write_file',)))
            thread.start(); self.assertTrue(waiting.wait(3)); self.assertFalse((Path(d)/'never.txt').exists())
            c.stop(); thread.join(3); self.assertFalse(thread.is_alive()); self.assertFalse((Path(d)/'never.txt').exists())
    def test_disabled_tool_and_malformed_json_never_execute(self):
        with tempfile.TemporaryDirectory() as d:
            b=ToolBroker(d,Path(d)/'audit'); c=TaskControl(); t=Target(Member('a','AI'))
            def call(t,p,context): return '{"tool":"run_command","arguments":{"argv":["bad"]}}' if p.startswith(PROTOCOL) else 'plan'
            with patch.object(b,'prepare') as prepare:
                run_task('x',[t],t,t,call,b,c,lambda *args:None,enabled_tools=('read_file',),steps=2)
                prepare.assert_not_called()
            for text in ('not json','{"done":true,"tool":"read_file","summary":"x"}','[]'):
                with self.assertRaises(ToolError): parse_action(text)
    def test_skills_are_declarative_not_executable(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'skill.json'; p.write_text(json.dumps({'name':'Test','instructions':'Review carefully','tools':['read_file']}))
            self.assertEqual(load_skill(p)['name'],'Test')
            p.write_text(json.dumps({'name':'Bad','instructions':'x','tools':['arbitrary_python']}))
            with self.assertRaises(ToolError): load_skill(p)

if __name__=='__main__': unittest.main()
