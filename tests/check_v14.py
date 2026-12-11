import json,os,sys,tempfile,unittest,urllib.request,urllib.error
from pathlib import Path
from zipfile import ZipFile
from unittest.mock import patch
import xml.etree.ElementTree as ET
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from room_materials import snapshot,reference_text,images_for,Library,import_history
from room_presentation import create_pptx
from room_task_tools import ToolBroker,ToolError
from room_providers import Profile,ask_profile
from room_interop import Interop
from room_core import RoomStore
from PIL import Image

class IntegrationTests(unittest.TestCase):
 def test_ppt_is_real_editable_package_and_text_extracts(self):
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/'demo.pptx'; spec={'slides':[{'title':'项目计划','bullets':['目标与范围','核准后执行']},{'title':'Next steps','bullets':['Review','Test']}]}
        b=ToolBroker(d,Path(d)/'audit'); p=b.prepare({'tool':'create_presentation','arguments':{'path':path.name,**spec}})
        self.assertFalse(path.exists()); b.execute(p,approved=True)
        with ZipFile(path) as z:
            self.assertIn('ppt/slides/slide2.xml',z.namelist())
            for name in z.namelist(): ET.fromstring(z.read(name))
            self.assertIn('项目计划',z.read('ppt/slides/slide1.xml').decode())
        material=snapshot(path,Path(d)/'data'); self.assertIn('核准后执行',reference_text([material]))
        with patch('room_task_tools.os.startfile',create=True) as open_file:
            p=b.prepare({'tool':'open_file','arguments':{'path':path.name}})
            b.reject(p); open_file.assert_not_called()
 def test_attachments_and_library_are_local_until_selected(self):
    with tempfile.TemporaryDirectory() as d:
        root=Path(d); store=RoomStore(root/'data'); lib=Library(store)
        p=root/'notes.md'; p.write_text('Project apple review',encoding='utf-8')
        item=snapshot(p,root); p.write_text('changed')
        self.assertIn('apple',item['text']); lib.add([item]); self.assertEqual(len(lib.search('apple')),1)
        self.assertNotIn(str(p),reference_text([item])); self.assertEqual(reference_text([]),'')
        image=root/'photo.jpg'; Image.new('RGB',(32,32),'blue').save(image)
        picture=snapshot(image,root); self.assertEqual(images_for([picture])[0]['mime'],'image/png')
        invalid=root/'bad.json'; invalid.write_text('{"messages":[1]}')
        with self.assertRaises(ValueError): import_history(invalid,store)
        store.close()
 def test_vision_payloads_and_no_silent_cli_image_loss(self):
    image={'mime':'image/png','data':'fixture-base64'}
    p=Profile('test','Vision','https://example.invalid/v1','vision')
    result={'choices':[{'message':{'content':'ok'}}]}
    with patch('room_core.http_json',return_value=(result,200,None,0)) as http:
        ask_profile(p,'question','reference',key='fixture',images=[image])
        self.assertEqual(http.call_args.args[2]['messages'][-1]['content'][1]['type'],'image_url')
    p=Profile('test','Vision','https://example.invalid','vision',transport='anthropic')
    with patch('room_providers.http_json',return_value=({'content':[{'type':'text','text':'ok'}]},200,None,0)) as http:
        ask_profile(p,'q','c',key='fixture',images=[image]); self.assertEqual(http.call_args.args[2]['messages'][0]['content'][1]['source']['data'],'fixture-base64')
    with self.assertRaises(Exception): ask_profile(Profile('cli','CLI','','configured',transport='custom-cli'),'x','',images=[image])
 def test_private_interface_requires_token_and_never_executes(self):
    api=Interop(); api.start(); info=api.connection()
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with self.assertRaises(urllib.error.HTTPError): opener.open(info['base_url']+'/v1/status')
        req=urllib.request.Request(info['base_url']+'/v1/status',headers={'Authorization':'Bearer '+info['token']})
        self.assertFalse(json.load(opener.open(req))['can_approve'])
        req=urllib.request.Request(info['base_url']+'/v1/inbox',data=json.dumps({'message':'Create a PPT','kind':'task'}).encode(),headers={'Authorization':'Bearer '+info['token']})
        self.assertEqual(opener.open(req).status,202); self.assertEqual(api.inbox.get()['kind'],'task')
        req=urllib.request.Request(info['base_url']+'/v1/status',headers={'Authorization':'Bearer '+info['token'],'Origin':'https://example.invalid'})
        with self.assertRaises(urllib.error.HTTPError): opener.open(req)
        req=urllib.request.Request(info['base_url']+'/v1/approve',data=b'{}',headers={'Authorization':'Bearer '+info['token']})
        with self.assertRaises(urllib.error.HTTPError) as e: opener.open(req)
        self.assertEqual(e.exception.code,404)
    finally: api.close()

if __name__=='__main__': unittest.main()
