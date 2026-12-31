import json,os,sys,tempfile,time,tkinter as tk,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from room_task_tools import ToolBroker,ToolError
from room_task_runner import run_task,TaskControl,load_skill,PROTOCOL
from room_native_skills import native_skills,choose_skills,parse_command
from room_group import Target,Member
from room_core import RoomStore
from room_preferences import save_preferences
from model_room import RoomWindow
from room_locale import LANGUAGES

class NativeTests(unittest.TestCase):
 def test_plan_policy_survives_malicious_model(self):
  with tempfile.TemporaryDirectory() as d:
   b=ToolBroker(d,Path(d)/'audit',read_only=True)
   for tool,args in [('write_file',{'path':'never.txt','content':'x'}),('run_command',{'argv':['anything']}),('create_folder',{'path':'out'}),('capture_screen',{'path':'screen.png'})]:
    with self.assertRaises(ToolError): b.prepare({'tool':tool,'arguments':args})
   target=Target(Member('a','A')); control=TaskControl(); actions=[]
   def call(t,p,c):
    return '{"tool":"write_file","arguments":{"path":"never.txt","content":"bad"}}' if p.startswith(PROTOCOL) else 'plan'
   run_task('x',[target],target,target,call,b,control,lambda k,v:actions.append(k),enabled_tools=('write_file','read_file'),plan_only=True,steps=2)
   self.assertNotIn('approval',actions); self.assertFalse((Path(d)/'never.txt').exists())
 def test_native_skills_and_plain_markdown_import(self):
  self.assertGreaterEqual(len(native_skills()),10)
  self.assertIn('presentations',[s['name'] for s in choose_skills('帮我做 PPT')])
  self.assertEqual(choose_skills('PPT',automatic=False),[])
  self.assertEqual(parse_command('/review inspect files'),('code-review','inspect files'))
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'SKILL.md'; p.write_text('---\nname: local-review\ndescription: Review carefully\nallowed-tools: shell\n---\nDo a review. !`touch never`',encoding='utf-8')
   skill=load_skill(p); self.assertEqual(skill['name'],'local-review'); self.assertEqual(skill['tools'],[])
   self.assertIn('!`touch never`',skill['instructions']); self.assertFalse((Path(d)/'never').exists())
 def test_embedded_navigation_slash_plan_and_theme_rebuild(self):
  with tempfile.TemporaryDirectory() as d:
   os.environ['MODELROOM_DATA_DIR']=str(Path(d)/'data'); store=RoomStore(Path(d)/'data'); save_preferences(store,{'auto_detect_agents':False})
   root=tk.Tk(); root.attributes('-alpha',0); errors=[]; root.report_callback_exception=lambda *args:errors.append(args)
   app=RoomWindow(root,store)
   try:
    for language in LANGUAGES:
     app.apply_preferences({**app.preferences,'language':language})
     root.geometry('1050x740'); root.update()
     self.assertLessEqual(app.connections_button.winfo_rooty()+app.connections_button.winfo_height(),root.winfo_rooty()+root.winfo_height())
     for page in ('chat','skills','files','history'): app.shell.show(page); root.update(); self.assertTrue(app.shell.pages[page].winfo_ismapped())
     shell=app.shell
     self.assertTrue(shell.api_button.winfo_ismapped())
     shell.api_button.invoke(); root.update()
     self.assertEqual(shell.active,'api')
     quick=shell.api_panel
     self.assertFalse(quick.api_switch.enabled)
     self.assertTrue(all(b.instate(['disabled']) for b in quick.copy_buttons))
     for b in (shell.api_button,quick.import_button,quick.options_button,quick.api_switch,*quick.copy_buttons):
      self.assertTrue(b.winfo_ismapped())
      self.assertGreaterEqual(b.winfo_width(),b.winfo_reqwidth()-2,language)
     shell.api_button.invoke(); root.update()
     self.assertEqual(shell.active,'history')
     app.composer.delete('1.0','end'); app.composer.insert('1.0','/plan Design a project'); app.send(); root.update()
     task=app.agent_window; self.assertTrue(task.embedded); self.assertEqual(task.window.winfo_class(),'TFrame')
     shell.api_button.invoke(); root.update()
     shell.api_button.invoke(); root.update()
     self.assertEqual(shell.active,'agent')
     self.assertIs(task,app.agent_window)
     self.assertEqual(task.permission.get(),'计划 / 只读'); self.assertTrue(task.auto_skills.get()); self.assertGreaterEqual(len(task.skills),8)
     self.assertFalse(task.running); self.assertEqual(app.shell.active,'agent'); task.close()
    self.assertFalse(errors,errors)
   finally: app.close()

if __name__=='__main__': unittest.main()
