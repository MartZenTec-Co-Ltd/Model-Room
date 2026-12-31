"""Offline routing and one-shot local approval."""
import json,os,sys,threading,tempfile,unittest
from pathlib import Path
from zipfile import ZipFile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from room_auto import dispatch,Review
from room_flow import FlowError
from room_task_tools import ToolError

def write(path,content='text'):
    return dict(tool='write_file',arguments=dict(path=path,content=content))


class AutoTest(unittest.TestCase):
    def setUp(self):
        self.stop=threading.Event()
        self.events=[]
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)/'test'
        self.root.mkdir()
        os.environ['MODELROOM_DATA_DIR']=self.tmp.name

    def dispatch(self,call,names=('A','B')):
        return dispatch('Create report',dict.fromkeys(names,'local'),call,lambda k,v:self.events.append(v),
                        self.stop,history=[dict(answer='SCOPE_ONLY')])

    def test_direct(self):
        calls=[]
        def call(n,p,c):
            calls.append(n)
            return '{"mode":"answer","answer":"ok"}'
        self.assertEqual(self.dispatch(call),('answer','ok',[]))
        self.assertEqual(calls,['A'])

    def test_split(self):
        gate=threading.Barrier(2,timeout=3)
        def call(n,p,c):
            obj=json.loads(c)
            if 'roster' in obj:
                return '{"mode":"team","jobs":[{"member":0,"task":"write"},{"member":0,"task":"test"}]}'
            if 'assignment' in obj:
                if n=='B': self.assertNotIn('SCOPE_ONLY',c)
                gate.wait()
                return n+' draft'
            self.assertEqual(obj['contributions'],{'A':'A draft','B':'B draft'})
            return '{"answer":"checked","actions":[]}'
        self.assertEqual(self.dispatch(call),('team','checked',[]))

    def test_downgrade(self):
        def call(n,p,c):
            if 'roster' in json.loads(c):
                return '{"mode":"team","jobs":[{"member":0,"task":"design"},{"member":1,"task":"review"}]}'
            self.assertIn('review',c)
            return '{"answer":"ok","actions":[]}'
        self.assertEqual(self.dispatch(call,['A'])[0],'agent')

    def test_stop_and_invalid(self):
        with self.assertRaises(FlowError): self.dispatch(lambda *args:'invalid')
        with self.assertRaises(FlowError): self.dispatch(lambda *args:'{"mode":"other"}')
        def stop(*args):
            self.stop.set()
            return '{"mode":"answer","answer":"late"}'
        with self.assertRaises(FlowError): self.dispatch(stop)

    def test_review(self):
        docs=[write('plan.md'),dict(tool='create_document',arguments=dict(path='draft.docx',title='Title',paragraphs=['Text'])),
              dict(tool='create_presentation',arguments=dict(path='slides.pptx',slides=[{'title':'Slide','bullets':['Idea']}]))]
        r=Review.prepare(self.root,docs)
        self.assertFalse(list(self.root.iterdir()))
        r.decide(False)
        self.assertFalse(list(self.root.iterdir()))
        with self.assertRaises(ToolError): r.decide(True)
        r=Review.prepare(self.root,docs)
        docs[0]['arguments']['content']='tampered'
        self.assertEqual(len(r.decide(True)),3)
        self.assertEqual((self.root/'plan.md').read_text(),'text')
        for file in ['draft.docx','slides.pptx']:
            with ZipFile(self.root/file) as z: self.assertIsNone(z.testzip())
        with self.assertRaises(ToolError): r.decide(True)

    def test_collision(self):
        r=Review.prepare(self.root,[write('one.txt'),write('two.txt')])
        (self.root/'two.txt').write_text('mine')
        with self.assertRaises(ToolError): r.decide(True)
        self.assertFalse((self.root/'one.txt').exists())
        self.assertEqual((self.root/'two.txt').read_text(),'mine')
        for actions in [[write('../temp')],[write('two.txt')],[write('One'),write('one')],[write('x.docx')],[dict(tool='run_command')]]:
            with self.assertRaises(ToolError): Review.prepare(self.root,actions)


if __name__=='__main__': unittest.main()
