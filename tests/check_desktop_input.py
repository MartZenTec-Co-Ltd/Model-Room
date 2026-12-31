"""Offline desktop handoff and skill path regressions. Never send input to actual windows."""
import json,os,sys,threading,unittest,tempfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from room_input import normalize
from room_flow import Job,Flow,MODES
from room_flow_adapters import Adapters,Endpoint
from room_skill_catalog import directory,set_directory,library
from room_task_tools import ToolBroker,ToolError
from room_core import RoomStore

class DesktopTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.target=dict(handle=234,pid=98,title='Test window')
        self.broker=ToolBroker(self.root,self.root/'audit',desktop_target=self.target)
        self.action=dict(tool='desktop_action',arguments=dict(action='type_message',field='id1',text='Hello\nworld',submit='enter'))

    def test_text(self):
        self.assertEqual(normalize(' 你好\r\n\tテスト\nA'), '你好 テスト A')
        for s in ('',' \n','abc\x01','🙂'*8001):
            with self.assertRaises(ValueError): normalize(s)

    @patch('room_desktop.verify',side_effect=lambda t:t)
    @patch('room_input.fields',return_value=[dict(id='id1')])
    @patch('room_input.invoke',return_value={'verified':True})
    def test_one_shot(self,send,fields,verify):
        proposal=self.broker.prepare(self.action)
        self.assertIn('Hello world',proposal.preview)
        self.assertIn('Enter',proposal.preview)
        self.broker.reject(proposal)
        with self.assertRaises(ToolError): self.broker.execute(proposal,approved=True)
        send.assert_not_called()
        proposal=self.broker.prepare(self.action)
        self.action['arguments']['text']='changed'
        self.broker.execute(proposal,approved=True)
        send.assert_called_once_with(self.target,'enter','id1','Hello world',None)
        with self.assertRaises(ToolError): self.broker.execute(proposal,approved=True)
        self.action['arguments']['submit']='arbitrary'
        with self.assertRaises(ValueError): self.broker.prepare(self.action)
        self.action['arguments'].update(submit='fill',field='missing')
        with self.assertRaises(ValueError): self.broker.prepare(self.action)

    def test_disabled(self):
        for kwargs in ({'read_only':True,'desktop_target':self.target},{}):
            with self.assertRaises(ToolError):
                ToolBroker(self.root,self.root/'audit',**kwargs).prepare(self.action)

    def test_handoff(self):
        questions=[]
        adapter=Adapters({'desktop':Endpoint('desktop',path='fixture.exe')},None)
        def events(k,v):
            if k=='question':
                questions.append(v)
                if v.desktop is not None:
                    self.assertFalse(flow.decide(v.id,True,''))
                    flow.decide(v.id,True,'Reviewed answer')
                else: flow.decide(v.id,True)
        def reply(member,prompt,context):
            self.assertIn('Reviewed answer',context)
            return '{"approved":true,"summary":"OK","revise":{}}'
        flow=Flow(reply,adapter.delegate,events,self.root,self.root/'audit')
        self.assertEqual(flow.run('Test',[Job('1','Writer','desktop',MODES[5])],'','review','pass',False),'OK')
        self.assertEqual(questions[1].desktop,'fixture.exe')

    def test_location(self):
        store=RoomStore(self.root)
        self.addCleanup(store.close)
        selected=self.root/'chosen'
        selected.mkdir()
        (selected/'other.json').write_text('{"name":"unrelated","instructions":"test"}')
        set_directory(store,str(selected))
        self.assertEqual(directory(store),selected.resolve())
        broker=ToolBroker(self.root,self.root/'audit',skill_dir=directory(store))
        prop=broker.prepare(dict(tool='install_skill',arguments={'source':'https://example.com/a','content':'---\nname: qa-review\ndescription: Check QA\n---\nTest'}))
        self.assertIn(str(selected),prop.preview)
        broker.execute(prop,approved=True)
        self.assertEqual([s['name'] for s in library(store)],['qa-review'])
        set_directory(store,'')
        self.assertNotEqual(directory(store),selected)
        self.assertEqual(len(list(selected.glob('*.json'))),2)
        with self.assertRaises(ValueError): set_directory(store,'../other')

if __name__=='__main__': unittest.main()
