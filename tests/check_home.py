"""Offline checks for the three task routes and compact controls."""
import os,sys,tempfile,tkinter as tk
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from model_room import RoomWindow
from room_core import RoomStore
from room_locale import LANGUAGES,tr
from room_preferences import save_preferences

with tempfile.TemporaryDirectory() as d:
    os.environ['MODELROOM_DATA_DIR']=d
    store=RoomStore(Path(d))
    save_preferences(store,dict(auto_detect_agents=False))
    root=tk.Tk()
    root.attributes('-alpha',0)
    errors=[]
    root.report_callback_exception=lambda *args:errors.append(args)
    app=RoomWindow(root,store)
    try:
        assert app.shell.active=='home'
        assert app.shell.home.mode==3
        root.geometry('1050x740')
        app.shell.home.entry.insert('end','test draft')
        for lang in LANGUAGES:
            app.apply_preferences({**app.preferences,'language':lang})
            root.update()
            home=app.shell.home
            assert home.content()=='test draft'
            for index,c in enumerate(home.modes):
                c.invoke()
                root.update()
                assert home.mode==index
                controls=home.actions.winfo_children()+[home.send,home.pick]
                if index==4:
                    assert not home.folder.winfo_ismapped() and not home.plus.winfo_ismapped()
                else: controls.extend([home.folder,home.plus])
                for w in controls:
                    assert w.winfo_ismapped() and w.winfo_width()>=w.winfo_reqwidth(),(lang,index,w)
                    assert w.winfo_rooty()+w.winfo_height()<=root.winfo_rooty()+root.winfo_height()
        home.entry.delete('1.0','end')
        home.set_mode(2)
        home.sample(0)
        home.submit()
        root.update()
        assert app.shell.active=='chat' and app.composer.get('1.0','end-1c')==home.content()
        assert not app.web_toggle.winfo_ismapped() and not app.pause_button.winfo_ismapped()
        app.options_button.invoke()
        root.update()
        assert app.web_toggle.winfo_ismapped()
        app.shell.show('home')
        home.set_mode(1)
        home.sample(1)
        home.submit()
        root.update()
        panel=app.shell.flow_panel
        assert app.shell.active=='flow' and panel.scene.current()==1
        assert panel.goal.get('1.0','end-1c')==home.content() and not panel.running
        panel.toggle_limits()
        root.update()
        assert panel.limit_row.winfo_ismapped()
        app.shell.show('home')
        home.set_mode(0)
        home.sample(0)
        home.policy.set(tr('计划 / 只读'))
        home.submit()
        root.update()
        agent=app.agent_window
        assert app.shell.active=='agent' and agent.task.get('1.0','end-1c')==home.content()
        assert agent.permission.get()=='计划 / 只读' and not agent.running
        for expected in [True,False,True]:
            agent.toggle_tools()
            root.update()
            assert bool(agent.sidebar.winfo_ismapped())==expected
            assert agent.start_button.winfo_ismapped()
            agent.tabs.select(agent.approval_page)
            root.update()
            for w in (agent.start_button,agent.approve_button,agent.reject_button):
                assert w.winfo_ismapped() and w.winfo_height()>=w.winfo_reqheight(),str(w)
        assert not app.running and not errors,errors
    finally:
        app.close()
print('PASS: five languages, compact panels, three editable handoffs without dispatch')
