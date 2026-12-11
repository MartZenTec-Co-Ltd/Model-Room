"""Real Tk workbench: no-model demo, approve/deny, two runs, shutdown and languages."""
import os,sys,tempfile,time,tkinter as tk
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from model_room import RoomWindow
from room_core import RoomStore
from room_preferences import save_preferences
from room_locale import LANGUAGES

with tempfile.TemporaryDirectory() as directory:
    directory=Path(directory); os.environ['MODELROOM_DATA_DIR']=str(directory/'data')
    project=directory/'project'; project.mkdir()
    store=RoomStore(directory/'data'); save_preferences(store,{'auto_detect_agents':False})
    root=tk.Tk(); root.attributes('-alpha',0); errors=[]; root.report_callback_exception=lambda *args:errors.append(args)
    app=RoomWindow(root,store)
    try:
        app.open_agent_workbench(); task=app.agent_window; task.workspace.set(str(project)); root.update()
        assert len(task.skills)>=2
        for approve in (False,True):
            task.start(demo=True); deadline=time.monotonic()+12; seen=[]
            while task.running and time.monotonic()<deadline:
                root.update()
                if task.pending and task.pending.id not in seen:
                    seen.append(task.pending.id)
                    assert not (project/'modelroom-agent-demo.txt').exists()
                    task.decide(approve)
                time.sleep(.01)
            assert not task.running and not app.running
            assert (project/'modelroom-agent-demo.txt').exists()==approve
            assert len(seen)==2
        task.close()
        for lang in LANGUAGES:
            app.apply_preferences({**app.preferences,'language':lang})
            app.open_agent_workbench(); task=app.agent_window
            task.window.winfo_toplevel().geometry('1120x780'); root.update()
            assert task.start_button.winfo_rootx()+task.start_button.winfo_width()<=task.window.winfo_rootx()+task.window.winfo_width()
            task.close()
        assert not errors,errors
    finally: app.close()
print('PASS: task workbench demo writes only after approval, reject preserves files, repeat runs, shutdown and five-language geometry.')
