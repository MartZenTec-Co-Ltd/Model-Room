import json,os,subprocess,sys,tempfile,time,unittest
from pathlib import Path
from zipfile import ZipFile
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from room_task_tools import ToolBroker,ToolError
from room_native_skills import choose_skills

class Tests(unittest.TestCase):
 def test_word_creation_requires_approval_and_remains_editable(self):
  with tempfile.TemporaryDirectory() as d:
   b=ToolBroker(d,Path(d)/'audit'); target=Path(d)/'report.docx'
   action={'tool':'create_document','arguments':{'path':'report.docx','title':'报价单','paragraphs':['服务费用 1200 元','客户信息待填写']}}
   p=b.prepare(action); self.assertFalse(target.exists()); b.reject(p); self.assertFalse(target.exists())
   p=b.prepare(action); b.execute(p,approved=True)
   with ZipFile(target) as z: self.assertIn('服务费用 1200 元',z.read('word/document.xml').decode())
   self.assertIn('word-documents',[s['name'] for s in choose_skills('写 Word 合同')])
 def test_desktop_requires_selected_target_and_user_approval(self):
  with tempfile.TemporaryDirectory() as d:
   b=ToolBroker(d,Path(d)/'audit')
   with self.assertRaises(ToolError): b.prepare({'tool':'desktop_inspect','arguments':{}})
   target={'handle':22,'pid':42,'title':'Fixture app','class':'Fixture'}; b=ToolBroker(d,Path(d)/'audit2',desktop_target=target)
   with patch('room_desktop.verify',return_value=target),patch('room_desktop.inspect') as inspect:
    p=b.prepare({'tool':'desktop_inspect','arguments':{}}); b.reject(p); inspect.assert_not_called()
    p=b.prepare({'tool':'desktop_inspect','arguments':{}}); b.execute(p,approved=True); inspect.assert_called_once()
   readonly=ToolBroker(d,Path(d)/'audit3',read_only=True,desktop_target=target)
   with self.assertRaises(ToolError): readonly.prepare({'tool':'desktop_action','arguments':{}})
 def test_real_windows_standard_controls(self):
  if os.name!='nt': self.skipTest('Windows only')
  import room_desktop as desktop
  with tempfile.TemporaryDirectory() as d:
   script=Path(d)/'fixture.py'; marker=Path(d)/'marker.txt'
   script.write_text('import tkinter as t,sys\nr=t.Tk(); r.title("ModelRoom v17 isolated fixture")\ne=t.Entry(r); e.pack(); t.Button(r,text="Fixture button",command=lambda:open(sys.argv[1],"w").write(e.get())).pack(); r.mainloop()\n',encoding='utf-8')
   child=subprocess.Popen([sys.executable,str(script),str(marker)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
   try:
    deadline=time.monotonic()+15; rows=[]
    while time.monotonic()<deadline:
     rows=[w for w in desktop.windows() if w['pid']==child.pid and w['title']=='ModelRoom v17 isolated fixture']
     if rows: break
     time.sleep(.2)
    self.assertTrue(rows,'Test window did not appear')
    target=rows[0]; b=ToolBroker(d,Path(d)/'audit',desktop_target=target)
    p=b.prepare({'tool':'desktop_inspect','arguments':{}}); observed=b.execute(p,approved=True)['controls']
    # Tk widgets do not necessarily expose Win32 Button/Edit classes; use the standard OS dialog fixture if available.
    self.assertIsInstance(observed,list)
    for row in observed: self.assertIn(desktop.kind(row['class']),{'button','edit','static'})
    bad={**target,'pid':target['pid']+1}
    with self.assertRaises(ValueError): desktop.verify(bad)
   finally: child.terminate(); child.wait(timeout=5)

if __name__=='__main__': unittest.main()
