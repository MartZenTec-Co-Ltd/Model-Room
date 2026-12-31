import os,sys,tempfile,tkinter as tk,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from model_room import RoomWindow
from room_core import RoomStore
from room_preferences import save_preferences
from room_locale import LANGUAGES

class Layout(unittest.TestCase):
 def test_details_navigation_and_composer_at_window_minimum(self):
  with tempfile.TemporaryDirectory() as d:
   os.environ['MODELROOM_DATA_DIR']=d; store=RoomStore(Path(d)); save_preferences(store,{'auto_detect_agents':False})
   root=tk.Tk(); root.attributes('-alpha',0); errors=[]; root.report_callback_exception=lambda *args:errors.append(args)
   app=RoomWindow(root,store)
   try:
    for language in LANGUAGES:
     for theme in ('light','dark'):
      app.apply_preferences({**app.preferences,'language':language,'mode':theme})
      root.geometry('1050x740'); root.update()
      app.shell.show('chat'); root.update()
      self.assertFalse(app.detail_container.winfo_ismapped())
      app.toggle_details(); root.update(); self.assertTrue(app.detail_container.winfo_ismapped())
      for control in (app.composer,app.material_ui.plus,app.send_button,app.details_button,app.connections_button):
       self.assertTrue(control.winfo_ismapped(),str(control))
       self.assertLessEqual(control.winfo_rootx()+control.winfo_width(),root.winfo_rootx()+root.winfo_width()+2)
       self.assertLessEqual(control.winfo_rooty()+control.winfo_height(),root.winfo_rooty()+root.winfo_height()+2)
      self.assertEqual(set(app.shell.nav),{'home','skills','files','history'})
      self.assertEqual(set(app.shell.switches),{'auto','agent','flow','chat','talk'})
      for tab in app.shell.switches.values():
       self.assertTrue(tab.winfo_ismapped())
       self.assertGreaterEqual(tab.winfo_width(),tab.winfo_reqwidth(),(language,tab.title,tab.winfo_width(),tab.winfo_reqwidth()))
      app.shell.switch('talk'); root.update()
      for control in (app.talk.send_btn,app.talk.entry,app.talk.picker,app.talk.people,app.talk.invite):
       self.assertTrue(control.winfo_ismapped(),str(control))
      for nav in app.shell.nav.values(): self.assertTrue(nav.winfo_ismapped())
    self.assertFalse(errors,errors)
   finally: app.close()

if __name__=='__main__': unittest.main()
